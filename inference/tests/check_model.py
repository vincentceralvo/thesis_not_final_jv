"""Run the real CatVTON model on two photos and measure it.

    python tests/check_model.py person.jpg garment.jpg upper --steps 50 --out result.png
"""
import argparse
import sys
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from catvton_service.config import Config  # noqa: E402
from catvton_service.engine import CatVTONEngine  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("person")
parser.add_argument("garment")
parser.add_argument("cloth_type", choices=["upper", "lower", "overall"])
parser.add_argument("--steps", type=int, default=50)
parser.add_argument("--seed", type=int, default=42)
parser.add_argument("--out", default="result.png")
args = parser.parse_args()

engine = CatVTONEngine(Config())
start = time.monotonic()
engine.load()
loaded = time.monotonic()
image = engine.run(Image.open(args.person), Image.open(args.garment), args.cloth_type, args.seed, args.steps,
                   report=lambda stage, percent: print(f"\r{percent:3d}% {stage:20s}", end="", flush=True))
image.save(args.out)
print(f"\nmodel {engine.version}\nload {loaded - start:.1f}s\ninference {time.monotonic() - loaded:.1f}s\nsaved {args.out}")
if engine.torch.cuda.is_available():
    print(f"peak GPU memory {engine.torch.cuda.max_memory_allocated() / 2**30:.2f} GB")
