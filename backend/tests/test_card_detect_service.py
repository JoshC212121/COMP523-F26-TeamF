from __future__ import annotations

import cv2
import numpy as np
import pytest

from backend.services.card_detect_service import _flatten, detect_cards


def _jpeg(image: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


def test_detect_cards_finds_a_card_shaped_rectangle() -> None:
    image = np.zeros((800, 1000, 3), dtype=np.uint8)
    image[120:472, 150:402] = 255

    photo = detect_cards(_jpeg(image))

    assert photo.fallback is False
    assert len(photo.cards) == 1
    x1, y1, x2, y2 = photo.cards[0].box
    assert x2 - x1 < photo.width
    assert y2 - y1 < photo.height
    assert photo.cards[0].jpeg.startswith(b"\xff\xd8")


def test_detect_cards_finds_two_cards_separated_by_a_small_gap() -> None:
    image = np.zeros((400, 700, 3), dtype=np.uint8)
    image[40:216, 30:156] = 255
    image[40:216, 164:290] = 255

    photo = detect_cards(_jpeg(image))

    assert photo.fallback is False
    assert len(photo.cards) == 2
    centers = sorted((card.box[0] + card.box[2]) / 2 for card in photo.cards)
    assert centers[1] - centers[0] > 80


def test_detect_cards_uses_the_whole_photo_when_nothing_matches() -> None:
    image = np.full((200, 300, 3), 40, dtype=np.uint8)

    photo = detect_cards(_jpeg(image))

    assert photo.fallback is True
    assert photo.cards[0].box == (0, 0, 300, 200)


def test_flatten_keeps_a_colored_ring_outside_the_detected_quad() -> None:
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    image[90:310, 140:260] = (0, 0, 255)
    image[100:300, 150:250] = 255
    points = np.array(
        [[150, 100], [250, 100], [250, 300], [150, 300]],
        dtype="float32",
    )

    crop = cv2.imdecode(np.frombuffer(_flatten(image, points), np.uint8), cv2.IMREAD_COLOR)

    assert crop is not None
    red = (crop[:, :, 2] > 200) & (crop[:, :, 1] < 40) & (crop[:, :, 0] < 40)
    assert int(red.sum()) > 50


def test_detect_cards_rejects_undecodable_bytes() -> None:
    with pytest.raises(ValueError, match="Could not read"):
        detect_cards(b"not-an-image")
