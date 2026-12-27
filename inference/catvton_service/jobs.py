"""Job records and the single worker that runs them. One GPU runs one image at a time; the rest wait."""
import io
import logging
import queue
import threading
import time
import uuid

from PIL import Image

from .engine import TryOnError

logger = logging.getLogger(__name__)


def execute(engine, payload, update):
    """Run one job and report through update(**fields). Used by the local worker and by Modal."""
    started = time.monotonic()
    update(status="processing", stage="loading", progress=2)
    try:
        if not engine.ready:
            engine.load()
        image = engine.run(Image.open(io.BytesIO(payload["person"])), Image.open(io.BytesIO(payload["garment"])), payload["cloth_type"],
                           payload["seed"], payload["steps"], payload["guidance"],
                           report=lambda stage, percent: update(stage=stage, progress=percent))
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        update(result=buffer.getvalue(), width=image.width, height=image.height, model_version=engine.version, status="completed",
               stage="completed", progress=100, inference_ms=round((time.monotonic() - started) * 1000))
    except TryOnError as exc:
        update(status="failed", stage="failed", error={"code": exc.code, "message": exc.message})
    except Exception:
        logger.exception("Inference failed")  # details stay in this service's log
        update(status="failed", stage="failed", error={"code": "inference_failed", "message": "The image could not be generated."})


def new_job():
    return {"id": uuid.uuid4().hex, "status": "queued", "stage": "queued", "progress": 0, "created": time.time()}


class QueueFull(Exception):
    pass


class LocalJobs:
    """In-memory jobs with one worker thread, for a GPU server or a workstation."""

    def __init__(self, engine, config):
        self.engine, self.config = engine, config
        self.rows, self.lock = {}, threading.Lock()
        self.queue = queue.Queue(maxsize=config.max_queue)
        threading.Thread(target=self._work, daemon=True, name="catvton").start()

    def submit(self, payload):
        self._expire()
        job = new_job()
        with self.lock:
            self.rows[job["id"]] = job
        try:
            self.queue.put_nowait((job["id"], payload))
        except queue.Full:
            self.delete(job["id"])
            raise QueueFull() from None
        return job

    def get(self, job_id):
        with self.lock:
            row = self.rows.get(job_id)
            return dict(row) if row else None

    def delete(self, job_id):
        with self.lock:
            self.rows.pop(job_id, None)

    def _update(self, job_id, **fields):
        with self.lock:
            if job_id in self.rows:
                self.rows[job_id].update(fields)

    def _expire(self):
        limit = time.time() - self.config.keep_seconds
        with self.lock:
            for key in [k for k, r in self.rows.items() if r["created"] < limit and r["status"] in ("completed", "failed")]:
                del self.rows[key]

    def _work(self):
        while True:
            job_id, payload = self.queue.get()
            if self.get(job_id):  # skip jobs deleted while waiting
                execute(self.engine, payload, lambda **fields: self._update(job_id, **fields))  # noqa: B023
