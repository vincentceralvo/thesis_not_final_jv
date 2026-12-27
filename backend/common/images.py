"""Checks on uploaded images. Every accepted image is re-encoded, which drops GPS and other metadata."""
import io
import warnings
from dataclasses import dataclass

from django.conf import settings
from PIL import Image, ImageCms, ImageOps
from rest_framework.exceptions import ValidationError

FORMATS = ("JPEG", "PNG", "WEBP")
MAX_PIXELS = 50_000_000


@dataclass
class CleanImage:
    image: Image.Image
    content: bytes

    @property
    def width(self):
        return self.image.width

    @property
    def height(self):
        return self.image.height


def _to_srgb(image):
    profile = image.info.get("icc_profile")
    if profile and image.mode in ("RGB", "RGBA"):
        try:
            return ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                             ImageCms.createProfile("sRGB"), outputMode=image.mode)
        except ImageCms.PyCMSError:
            pass  # unreadable profile: treat the pixels as sRGB
    return image


def clean_image(upload, *, min_side=200, max_side=2048, field="image"):
    """Validate an uploaded file and return it upright, in sRGB, without metadata, as a JPEG."""
    if upload is None:
        raise ValidationError({field: ["Choose an image to upload."]})
    if upload.size > settings.MAX_IMAGE_BYTES:
        raise ValidationError({field: ["The image is larger than 10 MB."]})
    raw = upload.read()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(raw), formats=FORMATS)
            if image.width * image.height > MAX_PIXELS:
                raise ValidationError({field: ["The image has too many pixels. Use one under 50 megapixels."]})
            image.load()
    except ValidationError:
        raise
    except Exception as exc:  # Pillow raises many types for damaged files
        raise ValidationError({field: ["This file is not a readable JPEG, PNG or WebP image."]}) from exc
    image = _to_srgb(ImageOps.exif_transpose(image))
    if min(image.size) < min_side:
        raise ValidationError({field: [f"The image is too small. Each side must be at least {min_side} pixels."]})
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        white = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(white, image)
    image = image.convert("RGB")
    image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=92)
    return CleanImage(image, buffer.getvalue())
