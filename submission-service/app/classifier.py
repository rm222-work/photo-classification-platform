"""
Safe image classification module.

SAFETY POLICY:
- This classifier ONLY infers technical image properties.
- It does NOT infer race, ethnicity, age, identity, attractiveness,
  or any sensitive biometric attribute.
- Face detection (contains_person) uses OpenCV haarcascade and returns
  only a binary presence flag — no face encoding, no identification.
"""
from io import BytesIO

import cv2
import numpy as np
import structlog
from PIL import Image, ImageStat

logger = structlog.get_logger(__name__)

_QUALITY_HIGH_PX = 2_000_000   # 2MP+
_QUALITY_MED_PX = 500_000      # 0.5MP+


def classify_image(file_bytes: bytes) -> dict:
    """
    Classify an image and return safe technical properties only.
    This is CPU-bound — call via asyncio.to_thread() from async handlers.
    """
    try:
        # verify() checks file integrity but closes the stream — must re-open after
        buf = BytesIO(file_bytes)
        img = Image.open(buf)
        img.verify()
    except Exception as exc:
        logger.warning("image_verification_failed", error=str(exc))
        return _invalid_result()

    try:
        img = Image.open(BytesIO(file_bytes))
        width, height = img.size

        quality = _classify_quality(width, height)
        category = _classify_category(img, width, height)
        dominant_colors = _extract_dominant_colors(img)
        contains_person = _detect_face_presence(file_bytes)

        return {
            "photo_valid": True,
            "contains_person": contains_person,
            "image_quality": quality,
            "dominant_colors": dominant_colors,
            "category": category,
        }
    except Exception as exc:
        logger.error("image_classification_error", error=str(exc))
        return _invalid_result()


def _invalid_result() -> dict:
    return {
        "photo_valid": False,
        "contains_person": False,
        "image_quality": "low",
        "dominant_colors": [],
        "category": "other",
    }


def _classify_quality(width: int, height: int) -> str:
    px = width * height
    if px >= _QUALITY_HIGH_PX:
        return "high"
    if px >= _QUALITY_MED_PX:
        return "medium"
    return "low"


def _classify_category(img: Image.Image, width: int, height: int) -> str:
    aspect = width / height
    stat = ImageStat.Stat(img.convert("L"))
    mean_brightness = stat.mean[0]
    std_brightness = stat.stddev[0]

    if aspect > 1.5:
        return "landscape"
    if aspect < 0.75:
        return "portrait"
    # High contrast + low brightness suggests a scanned document
    if mean_brightness < 60 and std_brightness > 60:
        return "document"
    return "other"


def _extract_dominant_colors(img: Image.Image) -> list[str]:
    try:
        small = img.convert("RGB").resize((100, 100), Image.LANCZOS)
        quantized = small.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
        palette = quantized.getpalette()
        if palette is None:
            return []
        colors = [
            "#{:02X}{:02X}{:02X}".format(palette[i], palette[i + 1], palette[i + 2])
            for i in range(0, 15, 3)
        ]
        return colors[:3]
    except Exception:
        return []


def _detect_face_presence(file_bytes: bytes) -> bool:
    """
    Returns True if at least one face-like region is detected.
    Uses OpenCV's haarcascade — a classical CV algorithm, NOT a neural network.
    No face encoding, no biometric identification, no demographic inference.
    """
    try:
        nparr = np.frombuffer(file_bytes, np.uint8)
        img_cv = cv2.imdecode(nparr, cv2.IMREAD_GRAYSCALE)
        if img_cv is None:
            return False
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        faces = cascade.detectMultiScale(
            img_cv,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(30, 30),
        )
        return len(faces) > 0
    except Exception as exc:
        logger.warning("face_detection_failed", error=str(exc))
        return False
