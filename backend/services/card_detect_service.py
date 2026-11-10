"""Find card rectangles in one photo and flatten each into a portrait crop."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

CARD_RATIO = 63 / 88
RATIO_TOLERANCE = 0.12
MIN_AREA_FRAC = 0.01
MAX_AREA_FRAC = 0.50
MIN_FILL = 0.80
MAX_SIDE = 1000
OUT_W, OUT_H = 630, 880
MAX_CARDS = 12


@dataclass
class DetectedCrop:
    box: tuple[float, float, float, float]
    fit: float
    jpeg: bytes


@dataclass
class DetectedPhoto:
    width: int
    height: int
    cards: list[DetectedCrop]
    fallback: bool = False
    truncated: bool = False


def detect_cards(image_bytes: bytes) -> DetectedPhoto:
    """Return card crops in reading order.

    A photo with no card-shaped rectangle falls back to the whole frame so a
    tight picture of one card still continues through identification.
    """

    image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not read that image.")

    height, width = image.shape[:2]
    scale = min(1.0, MAX_SIDE / max(height, width))
    small = cv2.resize(image, None, fx=scale, fy=scale) if scale < 1 else image

    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    edges = cv2.Canny(gray, 50, 150)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    edges = cv2.morphologyEx(
        edges, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8), iterations=2
    )
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    total = small.shape[0] * small.shape[1]
    found: list[DetectedCrop] = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if not (MIN_AREA_FRAC * total <= area <= MAX_AREA_FRAC * total):
            continue

        rect = cv2.minAreaRect(contour)
        (_, _), (rect_width, rect_height), _ = rect
        if min(rect_width, rect_height) == 0:
            continue
        ratio = min(rect_width, rect_height) / max(rect_width, rect_height)
        if abs(ratio - CARD_RATIO) > RATIO_TOLERANCE:
            continue

        fit = area / (rect_width * rect_height)
        if fit < MIN_FILL:
            continue

        points = np.array(cv2.boxPoints(rect), dtype="float32") / scale
        x, y, box_width, box_height = cv2.boundingRect(points.astype(np.int32))
        box = (
            float(max(x, 0)),
            float(max(y, 0)),
            float(min(x + box_width, width)),
            float(min(y + box_height, height)),
        )
        found.append(DetectedCrop(box=box, fit=float(fit), jpeg=_flatten(image, points)))

    if not found:
        return DetectedPhoto(
            width=width,
            height=height,
            cards=[DetectedCrop(box=(0, 0, width, height), fit=1.0, jpeg=_encode(image))],
            fallback=True,
        )

    row_height = height * 0.15
    found.sort(
        key=lambda crop: (
            round(((crop.box[1] + crop.box[3]) / 2) / row_height),
            crop.box[0],
        )
    )
    truncated = len(found) > MAX_CARDS
    return DetectedPhoto(
        width=width,
        height=height,
        cards=found[:MAX_CARDS],
        truncated=truncated,
    )


def _encode(image: np.ndarray) -> bytes:
    _, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return buffer.tobytes()


def _flatten(image: np.ndarray, points: np.ndarray) -> bytes:
    top_left, top_right, bottom_right, bottom_left = _order_points(points)
    ordered = np.array(
        [top_left, top_right, bottom_right, bottom_left], dtype="float32"
    )
    if np.linalg.norm(top_right - top_left) > np.linalg.norm(bottom_right - top_right):
        ordered = np.roll(ordered, -1, axis=0)

    destination = np.array(
        [[0, 0], [OUT_W - 1, 0], [OUT_W - 1, OUT_H - 1], [0, OUT_H - 1]],
        dtype="float32",
    )
    matrix = cv2.getPerspectiveTransform(ordered, destination)
    warped = cv2.warpPerspective(image, matrix, (OUT_W, OUT_H))
    return _encode(warped)


def _order_points(points: np.ndarray) -> np.ndarray:
    sums = points.sum(axis=1)
    difference = np.diff(points, axis=1).ravel()
    return np.array(
        [
            points[np.argmin(sums)],
            points[np.argmin(difference)],
            points[np.argmax(sums)],
            points[np.argmax(difference)],
        ],
        dtype="float32",
    )
