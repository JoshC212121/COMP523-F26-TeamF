from __future__ import annotations

import cv2
import numpy as np
import pytest

from backend.services.card_detect_service import CROP_MARGIN, _flatten, detect_cards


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


def _photo(height: int, width: int) -> np.ndarray:
    return np.zeros((height, width, 3), dtype=np.uint8)


def _add_card(image: np.ndarray, x: int, y: int, width: int = 126, height: int = 176) -> None:
    image[y : y + height, x : x + width] = 255


def _top_left_corners(photo) -> list[tuple[int, int]]:
    return [(round(card.box[0] / 100), round(card.box[1] / 100)) for card in photo.cards]


def test_detect_cards_numbers_cards_left_to_right_then_top_to_bottom() -> None:
    image = _photo(900, 1000)
    for y in (500, 100):
        for x in (700, 100, 400):
            _add_card(image, x, y)

    photo = detect_cards(_jpeg(image))

    assert photo.fallback is False
    assert _top_left_corners(photo) == [(1, 1), (4, 1), (7, 1), (1, 5), (4, 5), (7, 5)]


def test_detect_cards_keeps_only_the_first_twelve_cards() -> None:
    image = _photo(1000, 1400)
    for y in (30, 350, 670):
        for x in (30, 300, 570, 840, 1110):
            _add_card(image, x, y, width=140, height=196)

    photo = detect_cards(_jpeg(image))

    assert photo.truncated is True
    assert len(photo.cards) == 12
    assert photo.cards[-1].box[1] > 600


def test_detect_cards_ignores_shapes_that_are_not_card_proportions() -> None:
    image = _photo(800, 1000)
    image[200:400, 200:400] = 255

    photo = detect_cards(_jpeg(image))

    assert photo.fallback is True


@pytest.mark.parametrize(
    ("height", "width", "card_width", "card_height"),
    [
        (2000, 2000, 36, 50),
        (1000, 760, 680, 950),
    ],
    ids=["too-small-to-be-a-card", "too-large-probably-the-table"],
)
def test_detect_cards_ignores_shapes_outside_the_size_limits(
    height: int, width: int, card_width: int, card_height: int
) -> None:
    image = _photo(height, width)
    _add_card(image, 20, 20, width=card_width, height=card_height)

    photo = detect_cards(_jpeg(image))

    assert photo.fallback is True


def test_detect_cards_rotates_a_sideways_card_instead_of_squashing_it() -> None:
    image = _photo(800, 1000)
    _add_card(image, 200, 200, width=352, height=252)
    image[210:250, 210:542] = 80

    photo = detect_cards(_jpeg(image))
    crop = cv2.cvtColor(
        cv2.imdecode(np.frombuffer(photo.cards[0].jpeg, np.uint8), cv2.IMREAD_COLOR),
        cv2.COLOR_BGR2GRAY,
    )
    stripe_on_a_long_side = min(crop[:, 20:80].mean(), crop[:, -80:-20].mean())

    assert photo.fallback is False
    assert crop.shape == (880, 630)
    assert stripe_on_a_long_side < 150
    assert crop[20:80, 200:430].mean() > 200


def test_detect_cards_reports_boxes_in_the_original_photo_size() -> None:
    image = _photo(3000, 4000)
    _add_card(image, 1000, 800, width=630, height=880)

    photo = detect_cards(_jpeg(image))
    x1, y1, x2, y2 = photo.cards[0].box

    margin_x = 630 * CROP_MARGIN / 2
    margin_y = 880 * CROP_MARGIN / 2
    assert (photo.width, photo.height) == (4000, 3000)
    assert x1 == pytest.approx(1000 - margin_x, abs=15)
    assert y1 == pytest.approx(800 - margin_y, abs=15)
    assert x2 == pytest.approx(1630 + margin_x, abs=15)
    assert y2 == pytest.approx(1680 + margin_y, abs=15)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Rows are fixed 15%-of-height bands, so two cards in the same row whose "
        "centers fall on either side of a band edge are split into different rows."
    ),
)
def test_detect_cards_keeps_slightly_offset_cards_in_the_same_row() -> None:
    image = _photo(1000, 1200)
    _add_card(image, 100, 150)
    _add_card(image, 700, 130)

    photo = detect_cards(_jpeg(image))

    assert [card.box[0] < 600 for card in photo.cards] == [True, False]


def test_detect_cards_ignores_card_proportioned_blobs_that_are_not_rectangles() -> None:
    image = _photo(800, 1000)
    cv2.ellipse(image, (500, 400), (126, 176), 0, 0, 360, (255, 255, 255), -1)

    photo = detect_cards(_jpeg(image))

    assert photo.fallback is True