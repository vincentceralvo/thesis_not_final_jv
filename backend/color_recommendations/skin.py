"""Skin-tone analysis: a fixed sequence of measurements, with no learned classifier for the result.

1. Find the face with MediaPipe Face Landmarker (478 points). Exactly one face, large enough and facing the camera.
2. Take three areas that are usually bare skin: both cheeks and the center of the forehead. Background, hair,
   eyes and lips are never sampled, because the areas are cut out along the landmarks.
3. Keep skin-colored pixels only: 133 <= Cr <= 173 and 77 <= Cb <= 127 in YCrCb (Chai and Ngan, 1999).
4. Drop shadow and shine: clipped pixels, then the darkest 20% and brightest 20% of each area.
5. Take the median CIELAB color of each area, then the median over the areas, so one badly lit side counts less.
6. Depth from the individual typology angle, ITA = atan((L* - 50) / b*) (Chardon et al., 1991; Del Bino and Bernerd, 2013).
7. Undertone from the hue angle h = atan2(b*, a*): a more yellow skin color is called warm, a more red one cool.
8. Refuse photos whose light makes the measurement meaningless, and lower the confidence for uneven light.

The undertone limits in step 7 are a working rule for ordinary phone photos, not a medical or colorimetric standard.
They are the constants below, and the customer can always correct the result.
"""
import atexit
import math
import threading
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .colorspace import lab_to_rgb, rgb_to_hex, rgb_to_lab

VERSION = "skin-1.0"
MODEL = Path(__file__).parent / "assets" / "face_landmarker.task"
COOL_BELOW, WARM_ABOVE = 52.0, 60.0  # hue angle in degrees; neutral lies between
PLAUSIBLE_HUE = (20.0, 85.0)
DEPTHS = ((55, "very light"), (41, "light"), (28, "intermediate"), (10, "tan"), (-30, "brown"))  # ITA above ...; else deep
# Landmark numbers of MediaPipe's face mesh
REGIONS = {
    "right_cheek": (117, 118, 101, 36, 205, 187, 123),
    "left_cheek": (346, 347, 330, 266, 425, 411, 352),
    "forehead": (67, 109, 10, 338, 297, 299, 9, 69),
}
MIN_PIXELS = 150


class PhotoProblem(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


@dataclass
class SkinTone:
    lab_l: float
    lab_a: float
    lab_b: float
    skin_hex: str
    hue_angle: float
    ita: float
    depth: str
    undertone: str
    confidence: float
    metrics: dict

    def as_dict(self):
        return asdict(self)


@lru_cache(maxsize=1)
def _landmarker():
    from mediapipe.tasks.python import BaseOptions, vision  # heavy, so only loaded when first needed
    landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_buffer=MODEL.read_bytes()), num_faces=2))
    atexit.register(landmarker.close)
    return landmarker


_lock = threading.Lock()  # one landmarker, one photo at a time


def find_landmarks(rgb):
    """Pixel positions of the face's landmarks, shape (478, 2)."""
    import mediapipe as mp
    with _lock:
        faces = _landmarker().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))).face_landmarks
    if not faces:
        raise PhotoProblem("no_face", "No face was found. Use a clear photo of your face, looking at the camera.")
    if len(faces) > 1:
        raise PhotoProblem("several_faces", "More than one face was found. Use a photo of you alone.")
    height, width = rgb.shape[:2]
    points = np.array([(p.x * width, p.y * height) for p in faces[0]])
    face_width = np.ptp(points[:, 0])
    if face_width < 140:
        raise PhotoProblem("face_too_small", "Your face is too small in this photo. Move closer to the camera.")
    # 1 is the nose tip, 234 and 454 are the edges of the face beside the ears
    left, right = abs(points[1, 0] - points[234, 0]), abs(points[454, 0] - points[1, 0])
    if min(left, right) / max(left, right, 1) < 0.45:
        raise PhotoProblem("not_frontal", "Your face is turned to the side. Look straight at the camera.")
    return points


def region_pixels(rgb, points, numbers):
    """Pixels inside the polygon that the landmarks span."""
    shape = Image.new("1", (rgb.shape[1], rgb.shape[0]))
    ImageDraw.Draw(shape).polygon([tuple(points[n]) for n in numbers], fill=1)
    return rgb[np.asarray(shape)]


def skin_pixels(pixels):
    """Steps 3 and 4. Returns the kept pixels, the share that was skin-colored and the share that was clipped."""
    r, g, b = pixels.astype(np.float64).T
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cr, cb = 128 + 0.713 * (r - y), 128 + 0.564 * (b - y)
    clipped = (pixels.max(axis=1) >= 252) | (y <= 18)
    skin = (cr >= 133) & (cr <= 173) & (cb >= 77) & (cb <= 127)
    keep = skin & ~clipped
    if keep.sum() >= MIN_PIXELS:
        low, high = np.percentile(y[keep], (20, 80))
        keep &= (y >= low) & (y <= high)
    return pixels[keep], float(skin.mean()), float(clipped.mean())


def undertone_of(hue):
    return "cool" if hue < COOL_BELOW else "warm" if hue > WARM_ABOVE else "neutral"


def depth_of(ita):
    return next((name for limit, name in DEPTHS if ita > limit), "deep")


def measure(rgb, points):
    """Steps 2 to 8, on an image array and landmark positions. Uses no model, so it can be tested on synthetic images."""
    medians, coverage, clipping = {}, [], []
    for name, numbers in REGIONS.items():
        pixels = region_pixels(rgb, points, numbers)
        if len(pixels) < MIN_PIXELS:
            continue
        kept, share, clipped = skin_pixels(pixels)
        coverage.append(share)
        clipping.append(clipped)
        if len(kept) >= MIN_PIXELS and share >= 0.4:
            medians[name] = np.median(rgb_to_lab(kept), axis=0)
    if clipping and np.mean(clipping) > 0.35:
        raise PhotoProblem("bad_light", "Your face is too bright or too dark in this photo. Try soft daylight, without flash.")
    if len(medians) < 2:
        raise PhotoProblem("skin_not_visible", "Not enough bare skin could be measured. Remove glasses or a mask, move hair away from your "
                                               "face, and avoid colored light.")
    lab = np.median(np.array(list(medians.values())), axis=0)
    lightness, a, b = (float(v) for v in lab)
    hue = math.degrees(math.atan2(b, a))
    if not PLAUSIBLE_HUE[0] <= hue <= PLAUSIBLE_HUE[1]:
        raise PhotoProblem("colored_light", "The light in this photo has a strong color. Try again in daylight.")
    ita = math.degrees(math.atan2(lightness - 50, b))
    undertone = undertone_of(hue)

    values = np.array(list(medians.values()))
    hues = np.degrees(np.arctan2(values[:, 2], values[:, 1]))
    light_gap, hue_gap = float(np.ptp(values[:, 0])), float(np.ptp(hues))
    margin = {"cool": COOL_BELOW - hue, "warm": hue - WARM_ABOVE, "neutral": min(hue - COOL_BELOW, WARM_ABOVE - hue)}[undertone]
    # Certain when far from a limit; less certain when the areas disagree, or few pixels were usable
    confidence = (0.5 + 0.5 * min(margin / 4, 1)) * (1 - min(light_gap / 60, 0.3)) * (1 - min(hue_gap / 60, 0.3)) \
        * (0.7 + 0.3 * float(np.mean(coverage))) * (1 - 0.5 * float(np.mean(clipping)))
    warnings = []
    if light_gap > 14:
        warnings.append("One side of your face is much brighter than the other. Even light gives a better result.")
    if hue_gap > 14:
        warnings.append("The color differs between parts of your face, maybe from makeup or mixed light.")
    return SkinTone(
        round(lightness, 2), round(a, 2), round(b, 2), rgb_to_hex(lab_to_rgb(lab)), round(hue, 2), round(ita, 2), depth_of(ita), undertone,
        round(max(0.0, min(1.0, confidence)), 2),
        {"regions": {k: [round(float(x), 2) for x in v] for k, v in medians.items()}, "light_gap": round(light_gap, 2),
         "hue_gap": round(hue_gap, 2), "skin_share": round(float(np.mean(coverage)), 3), "clipped_share": round(float(np.mean(clipping)), 3),
         "limits": {"cool_below": COOL_BELOW, "warm_above": WARM_ABOVE}, "warnings": warnings})


def analyze(image):
    """Analyze an upright sRGB photo. The same photo always gives the same numbers."""
    rgb = np.asarray(image.convert("RGB"))
    return measure(rgb, find_landmarks(rgb))
