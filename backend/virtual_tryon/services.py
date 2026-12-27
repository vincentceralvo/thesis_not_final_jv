"""Try-on sessions, from the uploaded photo to the stored result.

    start() -> photo in private storage -> job on the CatVTON service -> sync() until it ends -> result in private storage

sync() is called by the page that is waiting, by a background thread and by `manage.py sync_tryons`. A short lease
on the row (locked_until) makes sure only one of them stores the result.
"""
import io
import logging
import secrets
import threading
import time
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.models import F, Q
from django.utils import timezone
from PIL import Image, ImageStat
from rest_framework.exceptions import ValidationError

from common import storage
from common.api import DomainError
from common.images import clean_image
from common.models import SystemSetting
from customers.models import ConsentRecord, Customer
from products.models import Product

from . import inference
from .models import TryOnImage, TryOnResult, TryOnSession, TryOnUsage

logger = logging.getLogger(__name__)
LEASE = timedelta(seconds=90)
# Failures that are ours, not the photo's: they do not use up the daily limit
OUR_FAULT = {"service_unavailable", "job_lost", "timeout", "out_of_memory", "inference_failed", "bad_output"}
UNAVAILABLE = "The try-on service is not available right now. Please try again later."


def limits(customer_id):
    limit = int(SystemSetting.get("tryon_daily_limit"))
    used = TryOnUsage.objects.filter(customer_id=customer_id, day=timezone.localdate()).values_list("count", flat=True).first() or 0
    return {"available": inference.configured(), "daily_limit": limit, "remaining": max(0, limit - used)}


def check_photo(upload):
    """Checks that need no model. The service itself checks that a person is visible."""
    photo = clean_image(upload, min_side=400, max_side=1600, field="photo")
    if photo.width > photo.height * 1.05:
        raise ValidationError({"photo": ["Use an upright photo, taller than it is wide."]})
    light = ImageStat.Stat(photo.image.convert("L"))
    if light.mean[0] < 35:
        raise ValidationError({"photo": ["The photo is too dark. Try again in even light."]})
    if light.stddev[0] < 8:
        raise ValidationError({"photo": ["Nothing can be made out in this photo. Try another one."]})
    return photo


def garment_for(product, color_id=None):
    """The clean garment photo to use: the chosen color's if there is one."""
    images = [i for i in product.images.all() if i.is_garment]
    if not product.tryon_type or not images:
        raise DomainError("This product can't be tried on yet.", "tryon_not_supported")
    return next((i for i in images if color_id and i.color_id == color_id), images[0])


def _use_one(customer_id):
    """Take one generation from today's limit. Call inside a transaction."""
    usage, _ = TryOnUsage.objects.select_for_update().get_or_create(customer_id=customer_id, day=timezone.localdate())
    limit = int(SystemSetting.get("tryon_daily_limit"))
    if usage.count >= limit:
        raise DomainError(f"You have used all {limit} try-ons for today. Come back tomorrow.", "daily_limit", 429)
    TryOnUsage.objects.filter(pk=usage.pk).update(count=F("count") + 1)


def _one_at_a_time(customer_id):
    Customer.objects.select_for_update().get(pk=customer_id)
    if TryOnSession.objects.filter(customer_id=customer_id, status__in=TryOnSession.ACTIVE).exists():
        raise DomainError("Your last try-on is still being made. Wait for it to finish.", "already_running")


def start(customer_id, product_id, color_id=None, upload=None, previous_id=None):
    if not inference.configured():
        raise DomainError(UNAVAILABLE, "service_unavailable", 503)
    consent = ConsentRecord.require(customer_id, "virtual_tryon")
    product = Product.objects.published().prefetch_related("images").get(pk=product_id)
    garment = garment_for(product, color_id)
    if previous_id:  # generate again with the same photo
        person = TryOnImage.objects.get(session_id=previous_id, session__customer_id=customer_id, kind="person")
        content, size = storage.download(person.bucket, person.storage_path), (person.width, person.height)
    else:
        photo = check_photo(upload)
        content, size = photo.content, (photo.width, photo.height)

    path = f"{customer_id}/{uuid.uuid4()}.jpg"
    storage.upload(storage.CUSTOMER_UPLOADS, path, content)
    try:
        with transaction.atomic():
            _one_at_a_time(customer_id)
            _use_one(customer_id)
            session = TryOnSession.objects.create(
                customer_id=customer_id, product=product, product_name=product.name, consent=consent, cloth_type=product.tryon_type,
                seed=secrets.randbelow(2**31), expires_at=timezone.now() + timedelta(days=int(SystemSetting.get("tryon_retention_days"))))
            TryOnImage.objects.create(session=session, kind="person", bucket=storage.CUSTOMER_UPLOADS, storage_path=path, width=size[0],
                                      height=size[1])
            TryOnImage.objects.create(session=session, kind="garment", bucket=storage.PRODUCT_IMAGES, storage_path=garment.storage_path,
                                      width=garment.width, height=garment.height)
    except Exception:
        storage.delete(storage.CUSTOMER_UPLOADS, [path])
        raise
    return submit(session, content)


def submit(session, person=None):
    """Send the session's photos to the CatVTON service. If that fails, the session ends as failed and can be retried."""
    images = {i.kind: i for i in session.images.all()}
    try:
        person = person or storage.download(images["person"].bucket, images["person"].storage_path)
        garment = storage.download(images["garment"].bucket, images["garment"].storage_path)
        job_id = inference.submit(person, garment, session.cloth_type, session.seed)
    except (inference.InferenceError, DomainError) as exc:
        logger.error("Try-on %s could not be submitted: %s", session.id, exc)
        fail(session, "service_unavailable", UNAVAILABLE)
        return session
    _set(session, inference_job_id=job_id, started_at=timezone.now(), attempts=session.attempts + 1)
    if settings.TRYON_BACKGROUND:
        threading.Thread(target=follow, args=(session.id,), daemon=True, name="tryon").start()
    return session


def retry(customer_id, session_id):
    ConsentRecord.require(customer_id, "virtual_tryon")
    with transaction.atomic():
        _one_at_a_time(customer_id)
        session = TryOnSession.objects.select_for_update().get(pk=session_id, customer_id=customer_id)
        if session.status != TryOnSession.FAILED:
            raise DomainError("Only a failed try-on can be retried.", "not_failed")
        _use_one(customer_id)
        _set(session, status=TryOnSession.QUEUED, stage="queued", progress=0, error_code=None, error_message=None, inference_job_id=None,
             locked_until=None, started_at=timezone.now(), completed_at=None)
    return submit(session)


def _set(session, **fields):
    for name, value in fields.items():
        setattr(session, name, value)
    session.save(update_fields=list(fields))


def fail(session, code, message):
    with transaction.atomic():
        changed = TryOnSession.objects.filter(pk=session.pk, status__in=TryOnSession.ACTIVE).update(
            status=TryOnSession.FAILED, stage="failed", error_code=code, error_message=message, completed_at=timezone.now(), locked_until=None)
        if changed and code in OUR_FAULT:
            TryOnUsage.objects.filter(customer_id=session.customer_id, day=timezone.localdate(), count__gt=0).update(count=F("count") - 1)
    session.refresh_from_db()


def sync(session):
    """Bring one session up to date with the CatVTON service."""
    if session.status not in TryOnSession.ACTIVE:
        return session
    now = timezone.now()
    mine = TryOnSession.objects.filter(Q(locked_until=None) | Q(locked_until__lt=now), pk=session.pk, status__in=TryOnSession.ACTIVE).update(
        locked_until=now + LEASE)
    if not mine:
        return session
    try:
        _sync(session, now)
    finally:
        TryOnSession.objects.filter(pk=session.pk).update(locked_until=None)
    session.refresh_from_db()
    return session


def _sync(session, now):
    too_old = now - (session.started_at or session.created_at) > timedelta(seconds=settings.TRYON_TIMEOUT_SECONDS)
    if not session.inference_job_id:
        if too_old:  # the API stopped between saving the session and sending it
            fail(session, "service_unavailable", UNAVAILABLE)
        return
    try:
        job = inference.status(session.inference_job_id)
        if job["status"] == "completed":
            _store(session, job, inference.result(session.inference_job_id))
        elif job["status"] == "failed":
            error = job.get("error") or {}
            fail(session, error.get("code", "inference_failed"), error.get("message", "The image could not be generated."))
        elif too_old:
            fail(session, "timeout", "This took too long, so it was stopped. Please try again.")
        else:
            TryOnSession.objects.filter(pk=session.pk).update(status=job["status"], stage=job["stage"], progress=job["progress"])
            return
    except inference.JobNotFound:
        fail(session, "job_lost", "The try-on service restarted before your image was ready. Please try again.")
        return
    except (inference.InferenceError, DomainError) as exc:  # try again at the next call, until the time limit
        logger.warning("Try-on %s could not be checked: %s", session.id, exc)
        if not too_old:
            return
        fail(session, "timeout", "The try-on service stopped answering. Please try again.")
    inference.delete(session.inference_job_id)


def _store(session, job, content):
    try:
        image = Image.open(io.BytesIO(content), formats=("PNG", "JPEG")).convert("RGB")
    except Exception:
        logger.exception("Try-on %s returned an unreadable image", session.id)
        fail(session, "bad_output", "The image could not be read. Please try again.")
        return
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=95)
    path = f"{session.customer_id}/{uuid.uuid4()}.jpg"
    storage.upload(storage.TRYON_RESULTS, path, buffer.getvalue())
    try:
        with transaction.atomic():
            TryOnResult.objects.create(
                session_id=session.id, storage_path=path, width=image.width, height=image.height, model_version=job["model_version"],
                parameters={"steps": settings.TRYON_STEPS, "guidance": settings.TRYON_GUIDANCE, "seed": session.seed})
            TryOnSession.objects.filter(pk=session.pk).update(
                status=TryOnSession.COMPLETED, stage="completed", progress=100, inference_ms=job.get("inference_ms"),
                completed_at=timezone.now())
    except IntegrityError:  # deleted by the customer in the meantime, or already stored
        storage.delete(storage.TRYON_RESULTS, [path])


def delete(sessions):
    """Delete sessions with their photos and results. Garment photos belong to the catalog and stay."""
    sessions = list(sessions.prefetch_related("images").select_related("result"))
    uploads = [i.storage_path for s in sessions for i in s.images.all() if i.kind == "person"]
    results = [s.result.storage_path for s in sessions if hasattr(s, "result")]
    storage.delete(storage.CUSTOMER_UPLOADS, uploads)  # files first: if this fails, the record is still there to try again
    storage.delete(storage.TRYON_RESULTS, results)
    TryOnSession.objects.filter(pk__in=[s.pk for s in sessions]).delete()
    for session in sessions:
        if session.status in TryOnSession.ACTIVE:
            inference.delete(session.inference_job_id)
    return len(sessions)


def delete_expired(batch=100):
    old = TryOnSession.objects.filter(is_saved=False, expires_at__lt=timezone.now()).exclude(status__in=TryOnSession.ACTIVE)
    return delete(TryOnSession.objects.filter(pk__in=list(old.values_list("pk", flat=True)[:batch])))


def follow(session_id):
    """Background thread: finish one session even when nobody is watching, then clear out expired photos."""
    try:
        end = time.monotonic() + settings.TRYON_TIMEOUT_SECONDS + 60
        while time.monotonic() < end:
            time.sleep(5)
            session = TryOnSession.objects.filter(pk=session_id).first()
            if not session or sync(session).status not in TryOnSession.ACTIVE:
                break
            connection.close()  # do not hold a database connection between checks
        delete_expired()
    except Exception:
        logger.exception("Following try-on %s stopped", session_id)
    finally:
        connection.close()
