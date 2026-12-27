import os
from dataclasses import dataclass, field


def _env(name, default):
    return field(default_factory=lambda: type(default)(os.environ.get(name, default)))


@dataclass(frozen=True)
class Config:
    # Folder with the official CatVTON code (model/, densepose/, detectron2/, utils.py)
    code_dir: str = _env("CATVTON_CODE_DIR", "/opt/catvton")
    # Official weights: attention modules, DensePose and SCHP checkpoints
    weights: str = _env("CATVTON_WEIGHTS", "zhengchong/CatVTON")
    base_model: str = _env("CATVTON_BASE_MODEL", "booksforcharlie/stable-diffusion-inpainting")
    device: str = _env("CATVTON_DEVICE", "cuda")
    precision: str = _env("CATVTON_PRECISION", "bf16")  # bf16 | fp16 | no
    width: int = _env("CATVTON_WIDTH", 768)
    height: int = _env("CATVTON_HEIGHT", 1024)
    token: str = _env("INFERENCE_TOKEN", "")
    keep_seconds: int = _env("RESULT_TTL_SECONDS", 3600)
    max_queue: int = _env("MAX_QUEUE", 20)
