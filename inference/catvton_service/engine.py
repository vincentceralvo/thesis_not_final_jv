"""The official CatVTON pipeline, called the way its authors' demo (app.py) calls it.

    person photo -> resize_and_crop -> AutoMasker (DensePose + SCHP parsing) -> mask -> blur --+
    garment photo -> resize_and_padding -------------------------------------------------------+-> CatVTONPipeline -> image

Nothing here draws or pastes a garment. If the model does not run, there is no image.
"""
import logging
import os
import sys
import time

import numpy as np
from PIL import ImageOps

from .config import Config

logger = logging.getLogger(__name__)
CLOTH_TYPES = ("upper", "lower", "overall")
MIN_MASK, MAX_MASK = 0.02, 0.95  # share of the photo that the clothing mask may cover


class TryOnError(Exception):
    """A problem the customer can act on. `code` is part of the API."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def check_image(image, name, min_side=256):
    image = ImageOps.exif_transpose(image).convert("RGB")
    if min(image.size) < min_side:
        raise TryOnError("image_too_small", f"The {name} photo is too small. Each side needs at least {min_side} pixels.")
    ratio = image.width / image.height
    if not 1 / 3 <= ratio <= 3:
        raise TryOnError("bad_shape", f"The {name} photo is too narrow or too wide.")
    return image


def check_output(image, size):
    """A model that failed quietly gives a flat or wrongly sized image."""
    if image.size != size:
        raise TryOnError("bad_output", "The model returned an image of the wrong size.")
    if float(np.asarray(image.convert("L"), dtype=np.float32).std()) < 3:
        raise TryOnError("bad_output", "The model returned an empty image.")
    return image


class CatVTONEngine:
    def __init__(self, config: Config):
        self.config = config
        self.ready = False

    def load(self):
        """Load every model once. Takes about a minute after the weights are downloaded."""
        started = time.monotonic()
        c = self.config
        if c.code_dir not in sys.path:
            sys.path.insert(0, c.code_dir)
        import torch
        from diffusers.image_processor import VaeImageProcessor
        from huggingface_hub import snapshot_download
        from model.cloth_masker import AutoMasker  # official code
        from model.pipeline import CatVTONPipeline  # official code
        from utils import init_weight_dtype, resize_and_crop, resize_and_padding  # official code

        if c.device.startswith("cuda") and not torch.cuda.is_available():
            raise RuntimeError("CATVTON_DEVICE is cuda, but no NVIDIA GPU is available")
        repo = c.weights if os.path.isdir(c.weights) else snapshot_download(repo_id=c.weights)
        self.pipeline = CatVTONPipeline(
            base_ckpt=c.base_model, attn_ckpt=repo, attn_ckpt_version="mix", weight_dtype=init_weight_dtype(c.precision),
            use_tf32=c.device.startswith("cuda"), device=c.device)
        self.masker = AutoMasker(densepose_ckpt=os.path.join(repo, "DensePose"), schp_ckpt=os.path.join(repo, "SCHP"), device=c.device)
        self.mask_processor = VaeImageProcessor(vae_scale_factor=8, do_normalize=False, do_binarize=True, do_convert_grayscale=True)
        self.torch, self.crop, self.pad = torch, resize_and_crop, resize_and_padding
        self.version = f"CatVTON mix ({os.path.basename(repo.rstrip('/'))[:12]})"
        self.ready = True
        logger.info("CatVTON loaded on %s in %.0fs", c.device, time.monotonic() - started)

    def mask(self, person, cloth_type):
        """Parse the body and mark the region the garment will replace."""
        try:
            mask = self.masker(person, cloth_type)["mask"]
        except Exception as exc:
            logger.exception("Automatic masking failed")
            raise TryOnError("no_person", "No person was found in the photo. Use a clear, front-facing photo.") from exc
        covered = float((np.asarray(mask.convert("L")) > 127).mean())
        if covered < MIN_MASK:
            raise TryOnError("no_clothing_region", "The clothing area could not be found. Make sure that part of your body is visible.")
        if covered > MAX_MASK:
            raise TryOnError("no_clothing_region", "The photo is too close. Step back so more of you is visible.")
        return self.mask_processor.blur(mask, blur_factor=9)

    def run(self, person, garment, cloth_type, seed=42, steps=50, guidance=2.5, report=lambda stage, percent: None):
        if cloth_type not in CLOTH_TYPES:
            raise TryOnError("bad_request", f"cloth_type must be one of {', '.join(CLOTH_TYPES)}.")
        size = (self.config.width, self.config.height)
        report("preparing", 5)
        person = self.crop(check_image(person, "person"), size)
        garment = self.pad(check_image(garment, "garment"), size)
        report("finding_clothing", 10)
        mask = self.mask(person, cloth_type)
        report("generating", 20)

        flagged, done = [], [0]
        original_check = getattr(self.pipeline, "run_safety_checker", None)

        def check(*args, **kwargs):
            image, flags = original_check(*args, **kwargs)
            flagged.extend(flags or [])
            return image, flags

        def count(*_):
            done[0] += 1
            report("generating", 20 + min(75, round(75 * done[0] / steps)))

        hook = self.pipeline.unet.register_forward_hook(count)  # one UNet call per step
        if original_check:
            self.pipeline.run_safety_checker = check
        try:
            generator = self.torch.Generator(device=self.config.device).manual_seed(seed)
            with self.torch.inference_mode():
                result = self.pipeline(image=person, condition_image=garment, mask=mask, num_inference_steps=steps,
                                       guidance_scale=guidance, generator=generator)[0]
        except self.torch.cuda.OutOfMemoryError as exc:
            self.torch.cuda.empty_cache()
            raise TryOnError("out_of_memory", "The image service ran out of memory. Please try again.") from exc
        finally:
            hook.remove()
            if original_check:
                self.pipeline.run_safety_checker = original_check
        if any(flagged):
            raise TryOnError("unsafe_output", "This photo can't be processed. Use one where you are fully clothed.")
        report("checking", 97)
        return check_output(result, size)
