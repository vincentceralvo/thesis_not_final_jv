"""For automated browser tests only: the real HTTP service with the model replaced.

It returns a card that says it is a test image, so its output can't be mistaken for a try-on.
    INFERENCE_TOKEN=... uvicorn tests.stand_in_server:app --port 8099
"""
import time

from PIL import Image, ImageDraw

from catvton_service.config import Config
from catvton_service.jobs import LocalJobs
from catvton_service.server import create_app


class StandIn:
    ready, version = True, "test stand-in (no model)"

    def run(self, person, garment, cloth_type, seed, steps, guidance, report):
        for stage, percent in [("preparing", 5), ("finding_clothing", 10), ("generating", 40), ("generating", 80), ("checking", 97)]:
            report(stage, percent)
            time.sleep(0.8)
        image = Image.new("RGB", (768, 1024), "#D1C7BD")
        ImageDraw.Draw(image).text((90, 440), "TEST IMAGE\nThe CatVTON model was not used", fill="#2F2622", font_size=40)
        return image


config = Config()
app = create_app(LocalJobs(StandIn(), config), config)
