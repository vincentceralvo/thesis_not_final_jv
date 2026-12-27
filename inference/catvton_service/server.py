"""HTTP API. Only the Django backend calls it, with a shared token."""
import hmac
import io
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from PIL import Image

from .config import Config
from .engine import CLOTH_TYPES
from .jobs import QueueFull

PUBLIC = ("id", "status", "stage", "progress", "error", "width", "height", "model_version", "inference_ms")
MAX_BYTES = 12 * 1024 * 1024


def create_app(jobs, config: Config):
    if len(config.token) < 32:
        raise RuntimeError("Set INFERENCE_TOKEN to a random value of at least 32 characters")
    app = FastAPI(title="CatVTON inference", docs_url=None, redoc_url=None, openapi_url=None)

    def authorize(authorization: str = Header(default="")):
        if not hmac.compare_digest(authorization.encode(), f"Bearer {config.token}".encode()):
            raise HTTPException(401, "Invalid token")

    async def photo(upload, name):
        data = await upload.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, f"{name} is larger than 12 MB")
        try:
            Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")).verify()
        except Exception:
            raise HTTPException(422, f"{name} is not a readable JPEG, PNG or WebP image") from None
        return data

    def find(job_id):
        row = jobs.get(job_id)
        if not row:
            raise HTTPException(404, "No such job")
        return row

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/v1/jobs", status_code=202, dependencies=[Depends(authorize)])
    async def submit(person: Annotated[UploadFile, File()], garment: Annotated[UploadFile, File()], cloth_type: Annotated[str, Form()],
                     seed: int = Form(42, ge=0, le=2**31 - 1), steps: int = Form(50, ge=10, le=100), guidance: float = Form(2.5, ge=0, le=7.5)):
        if cloth_type not in CLOTH_TYPES:
            raise HTTPException(422, f"cloth_type must be one of {', '.join(CLOTH_TYPES)}")
        payload = {"person": await photo(person, "person"), "garment": await photo(garment, "garment"), "cloth_type": cloth_type, "seed": seed,
                   "steps": steps, "guidance": guidance}
        try:
            job = jobs.submit(payload)
        except QueueFull:
            raise HTTPException(503, "Too many jobs are waiting", headers={"Retry-After": "60"}) from None
        return {k: job[k] for k in PUBLIC if k in job}

    @app.get("/v1/jobs/{job_id}", dependencies=[Depends(authorize)])
    def status(job_id: str):
        row = find(job_id)
        return {k: row[k] for k in PUBLIC if k in row}

    @app.get("/v1/jobs/{job_id}/result", dependencies=[Depends(authorize)])
    def result(job_id: str):
        row = find(job_id)
        if row["status"] != "completed":
            raise HTTPException(409, "The job is not completed")
        return Response(row["result"], media_type="image/png")

    @app.delete("/v1/jobs/{job_id}", status_code=204, dependencies=[Depends(authorize)])
    def delete(job_id: str):
        jobs.delete(job_id)

    return app
