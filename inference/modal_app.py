"""Run on Modal, which starts a GPU only while an image is being generated.

    pip install modal && modal setup
    modal secret create catvton INFERENCE_TOKEN=$(openssl rand -hex 32)
    modal run modal_app.py::download_weights
    modal run modal_app.py --person me.jpg --garment shirt.jpg     # check the real model
    modal deploy modal_app.py
"""
import modal

CODE_REVISION = "24a6952918a8c6168b89ae32ad61e7e447e3987b"  # official demo code, huggingface.co/spaces/zhengchong/CatVTON
REMOTE = "/opt/service"
LOCAL = "http://127.0.0.1:8080"

app = modal.App("catvton-tryon")
weights = modal.Volume.from_name("catvton-weights", create_if_missing=True)
records = modal.Dict.from_name("catvton-jobs", create_if_missing=True)
photos = modal.Dict.from_name("catvton-photos", create_if_missing=True)  # only until the GPU picks them up
secret = modal.Secret.from_name("catvton")

gpu_image = (
    modal.Image.from_dockerfile("Dockerfile", context_dir=".", build_args={"CATVTON_CODE_REVISION": CODE_REVISION})
    .env({"PYTHONPATH": REMOTE})
    .add_local_dir("catvton_service", f"{REMOTE}/catvton_service")
    .add_local_file("gpu_server.py", f"{REMOTE}/gpu_server.py")
)
web_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("fastapi>=0.115", "python-multipart>=0.0.20", "pillow>=11", "numpy>=2")
    .env({"PYTHONPATH": REMOTE})
    .add_local_dir("catvton_service", f"{REMOTE}/catvton_service")
)


def python39(*args):
    """Command and settings for the model's own Python. Modal's packages must not leak into it."""
    import os
    settings = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    return {"args": ["/opt/py39/bin/python", "-m", *args], "cwd": REMOTE, "env": settings}


def save(job_id, **fields):
    row = records.get(job_id)
    if row:  # a deleted job stays deleted
        records[job_id] = {**row, **fields}


@app.function(image=gpu_image, volumes={"/weights": weights}, timeout=3600)
def download_weights():
    import subprocess
    subprocess.run(**python39("catvton_service.download"), check=True)
    weights.commit()


@app.cls(image=gpu_image, gpu=["T4", "L4", "A10"], volumes={"/weights": weights}, secrets=[secret], timeout=600, scaledown_window=120,
         max_containers=1, memory=8192, env={"CATVTON_PRECISION": "fp16"})
class Generator:
    @modal.enter()
    def start(self):
        import subprocess

        from catvton_service.relay import wait_until_up
        self.server = subprocess.Popen(**python39("uvicorn", "gpu_server:app", "--host", "127.0.0.1", "--port", "8080"))
        wait_until_up(LOCAL)

    @modal.method()
    def generate(self, job_id):
        import os

        from catvton_service.relay import relay
        payload = photos.pop(job_id, None)
        if payload and records.get(job_id):
            relay(LOCAL, os.environ["INFERENCE_TOKEN"], payload, lambda **fields: save(job_id, **fields))

    @modal.exit()
    def stop(self):
        self.server.terminate()


class ModalJobs:
    def submit(self, payload):
        from catvton_service.jobs import new_job
        job = new_job()
        records[job["id"]] = job
        photos[job["id"]] = payload  # not a call argument: Modal keeps those after the call
        Generator().generate.spawn(job["id"])
        return job

    def get(self, job_id):
        return records.get(job_id)

    def delete(self, job_id):
        records.pop(job_id, None)
        photos.pop(job_id, None)


@app.function(image=web_image, secrets=[secret], scaledown_window=300)
@modal.concurrent(max_inputs=50)
@modal.asgi_app()
def api():
    from catvton_service.config import Config
    from catvton_service.server import create_app
    return create_app(ModalJobs(), Config())


@app.function(image=web_image, schedule=modal.Period(hours=1))
def clean_up():
    """Photos and results must not stay here. The backend deletes each job after it stores the result; this catches the rest."""
    import time
    for key, row in list(records.items()):
        if row["created"] < time.time() - 3600:
            records.pop(key, None)
            photos.pop(key, None)


@app.local_entrypoint()
def check(person: str, garment: str, cloth_type: str = "upper", out: str = "result.png", steps: int = 50):
    """Run the real model on two photos: modal run modal_app.py --person me.jpg --garment shirt.jpg"""
    import time
    import uuid
    from pathlib import Path
    job_id = uuid.uuid4().hex
    records[job_id] = {"id": job_id, "status": "queued", "stage": "queued", "progress": 0, "created": time.time()}
    photos[job_id] = {"person": Path(person).read_bytes(), "garment": Path(garment).read_bytes(), "cloth_type": cloth_type,
                      "seed": 42, "steps": steps, "guidance": 2.5}
    Generator().generate.remote(job_id)
    row = records.pop(job_id)
    if row["status"] != "completed":
        raise SystemExit(f"Failed: {row.get('error', row['status'])}")
    Path(out).write_bytes(row["result"])
    print(f"{row['model_version']}: {row['inference_ms'] / 1000:.1f}s, {row['width']}x{row['height']}, saved {out}")
