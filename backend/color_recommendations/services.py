import logging

from django.db import transaction
from django.db.models import Q

from common.api import DomainError
from common.images import clean_image
from customers.models import ConsentRecord, CustomerPreference
from products.models import Color, Product, Variant

from . import palette, skin
from .models import ColorRecommendation, SkinToneAnalysis

logger = logging.getLogger(__name__)


def _write_colors(analysis):
    rows = palette.recommend((analysis.lab_l, analysis.lab_a, analysis.lab_b), analysis.undertone)
    analysis.colors.all().delete()
    ColorRecommendation.objects.bulk_create(ColorRecommendation(analysis=analysis, **row) for row in rows)


def analyze(customer_id, upload):
    consent = ConsentRecord.require(customer_id, "skin_tone_analysis")
    photo = clean_image(upload, min_side=300, max_side=1280, field="photo")
    try:
        tone = skin.analyze(photo.image)
    except skin.PhotoProblem as exc:
        raise DomainError(exc.message, exc.code, 422) from exc
    known = CustomerPreference.objects.filter(customer_id=customer_id).values_list("undertone_override", flat=True).first()
    with transaction.atomic():
        analysis = SkinToneAnalysis.objects.create(
            customer_id=customer_id, consent=consent, lab_l=tone.lab_l, lab_a=tone.lab_a, lab_b=tone.lab_b, skin_hex=tone.skin_hex,
            hue_angle=tone.hue_angle, ita=tone.ita, depth=tone.depth, estimated_undertone=tone.undertone, undertone_override=known,
            confidence=tone.confidence, metrics=tone.metrics, algorithm_version=f"{skin.VERSION}/{palette.VERSION}")
        _write_colors(analysis)
    return analysis


@transaction.atomic
def set_undertone(analysis, undertone):
    """The customer knows better: use their undertone here and in later analyses. None goes back to the measurement."""
    analysis.undertone_override = undertone
    analysis.styling_advice = None  # it was written for the old colors
    analysis.save(update_fields=["undertone_override", "styling_advice"])
    CustomerPreference.objects.update_or_create(customer_id=analysis.customer_id, defaults={"undertone_override": undertone})
    _write_colors(analysis)


def color_matches(analysis):
    """Catalog colors close to the analysis's recommended colors: {color id: (recommendation dict, difference)}."""
    recommended = [{"name": c.name, "hex": c.hex, "explanation": c.explanation, "rank": c.rank} for c in analysis.colors.all()
                   if c.kind == "recommended"]
    return palette.match(Color.objects.values_list("id", "hex"), recommended)


def matching_products(matches):
    """Published products that can be ordered now in one of the matching colors."""
    variants = Variant.objects.filter(is_active=True, color__in=list(matches)).filter(
        Q(product__product_type=Product.MADE_TO_ORDER) | Q(stock__quantity__gt=0))
    return Product.objects.available().filter(pk__in=variants.values("product_id"))
