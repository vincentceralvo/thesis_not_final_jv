"""Run on Modal, which starts a GPU only while an image is being generated.

    pip install modal && modal setup
    modal secret create catvton INFERENCE_TOKEN=$(openssl rand -hex 32)
    modal run modal_app.py::download_weights
    modal deploy modal_app.py
"""
import modal

CODE_REVISION = "24a6952918a8c6168b89ae32ad61e7e447e3987b"  # official demo code, huggingface.co/spaces/zhengchong/CatVTON
REMOTE = "/opt/service"

app = modal.App("catvton-tryon")
weights = modal.Volume.from_name("catvton-weights", create_if_missing=True)
records = modal.Dict.from_name("catvton-jobs", create_if_missing=True)
secret = modal.Secret.from_name("catvton")

gpu_image = (
    modal.Image.from_dockerfile("Dockerfile", build_args={"CATVTON_CODE_REVISION": CODE_REVISION})
    .env({"HF_HOME": "/weights", "PYTHONPATH": REMOTE})
    .add_local_dir("catvton_service", f"{REMOTE}/catvton_service")
)
web_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("fastapi>=0.115", "python-multipart>=0.0.20", "pillow>=11", "numpy>=2")
    .env({"PYTHONPATH": REMOTE})
    .add_local_dir("catvton_service", f"{REMOTE}/catvton_service")
)


def save(job_id, **fields):
    row = records.get(job_id)
    if row:  # a deleted job stays deleted
        records[job_id] = {**row, **fields}


@app.function(image=gpu_image, volumes={"/weights": weights}, timeout=3600)
def download_weights():
    from catvton_service.config import Config
    from huggingface_hub import snapshot_download
    config = Config()
    snapshot_download(config.weights)
    snapshot_download(config.base_model)
    weights.commit()


@app.cls(image=gpu_image, gpu=["T4", "L4", "A10"], volumes={"/weights": weights}, secrets=[secret], timeout=600, scaledown_window=120,
         max_containers=1, env={"CATVTON_PRECISION": "fp16"})
class Generator:
    @modal.enter()
    def load(self):
        from catvton_service.config import Config
        from catvton_service.engine import CatVTONEngine
        self.engine = CatVTONEngine(Config())
        self.engine.load()

    @modal.method()
    def generate(self, job_id, payload):
        from catvton_service.jobs import execute
        if records.get(job_id):
            execute(self.engine, payload, lambda **fields: save(job_id, **fields))


class ModalJobs:
    def submit(self, payload):
        from catvton_service.jobs import new_job
        job = new_job()
        records[job["id"]] = job
        Generator().generate.spawn(job["id"], payload)
        return job

    def get(self, job_id):
        return records.get(job_id)

    def delete(self, job_id):
        records.pop(job_id, None)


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
