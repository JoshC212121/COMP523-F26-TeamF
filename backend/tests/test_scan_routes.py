from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient
from fastapi import HTTPException


@pytest.mark.asyncio
async def test_scan_route_rejects_unsupported_media_type(async_client: AsyncClient) -> None:
    response = await async_client.post(
        "/api/scan/scan",
        files={"image": ("card.txt", b"raw-bytes", "text/plain")},
    )

    assert response.status_code == 415
    assert response.json()[
        "detail"] == "Only JPEG, PNG, WebP, or HEIC images are supported."


@pytest.mark.asyncio
async def test_scan_route_rejects_empty_image(async_client: AsyncClient) -> None:
    response = await async_client.post(
        "/api/scan/scan",
        files={"image": ("card.png", b"", "image/png")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Uploaded image is empty."


@pytest.mark.asyncio
async def test_scan_route_success_returns_scan_result(async_client: AsyncClient) -> None:
    async def _mock_identify_card_from_image(image_bytes: bytes):
        _ = image_bytes
        return {
            "processed_at": datetime(2026, 4, 25, 0, 0, 0, tzinfo=UTC),
            "card": {
                "name": "Charizard",
                "card_number": "4",
                "language": "English",
            },
            "pricing": 249.99,
            "image_url": "https://example.com/cards/charizard.jpg",
            "set_name": "Base Set",
        }

    mock_identify_card_from_image = MagicMock(
        side_effect=_mock_identify_card_from_image)

    with patch(
        "backend.api.scan_routes.identify_card_from_image",
        new=mock_identify_card_from_image,
    ):
        response = await async_client.post(
            "/api/scan/scan",
            files={"image": ("card.png", b"image-bytes", "image/png")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["card"]["name"] == "Charizard"
    assert isinstance(body["pricing"], float)
    mock_identify_card_from_image.assert_called_once_with(b"image-bytes")


@pytest.mark.asyncio
async def test_scan_route_returns_service_unavailable_message(async_client: AsyncClient) -> None:
    with patch(
        "backend.api.scan_routes.identify_card_from_image",
        side_effect=HTTPException(
            status_code=503,
            detail="The scan service is temporarily down. Use search or try again later.",
        ),
    ):
        response = await async_client.post(
            "/api/scan/scan",
            files={"image": ("card.png", b"image-bytes", "image/png")},
        )

    assert response.status_code == 503
    assert response.json()[
        "detail"] == "The scan service is temporarily down. Use search or try again later."


@pytest.mark.asyncio
async def test_batch_route_rejects_oversized_image(async_client: AsyncClient) -> None:
    with patch("backend.api.scan_routes.MAX_BATCH_IMAGE_BYTES", 4):
        response = await async_client.post(
            "/api/scan/batch",
            files={"image": ("cards.jpg", b"12345", "image/jpeg")},
        )

    assert response.status_code == 413
    assert response.json()["detail"] == "That photo is too large. Use one under 12 MB."


@pytest.mark.asyncio
async def test_batch_route_returns_detected_cards(async_client: AsyncClient) -> None:
    async def _mock_identify(image_bytes: bytes):
        _ = image_bytes
        return {
            "processed_at": datetime(2026, 11, 6, 0, 0, 0, tzinfo=UTC),
            "image_width": 1000,
            "image_height": 800,
            "cards": [
                {
                    "index": 0,
                    "box": [10, 20, 110, 180],
                    "card": {"name": "Pikachu", "card_number": "58", "language": "English"},
                    "set_name": "Base Set",
                    "pricing": 3.25,
                    "image_url": "https://images.example/pikachu.jpg",
                    "scrydex_id": "base1-58",
                }
            ],
            "warnings": [],
        }

    with patch(
        "backend.api.scan_routes.identify_cards_from_image",
        new=MagicMock(side_effect=_mock_identify),
    ):
        response = await async_client.post(
            "/api/scan/batch",
            files={"image": ("cards.png", b"image-bytes", "image/png")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["cards"][0]["card"]["name"] == "Pikachu"
    assert body["cards"][0]["set_name"] == "Base Set"
    assert body["image_width"] == 1000


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("filename", "content", "content_type", "status_code", "detail"),
    [
        ("cards.gif", b"gif-bytes", "image/gif", 415, "Only JPEG, PNG, WebP, or HEIC images are supported."),
        ("cards.jpg", b"", "image/jpeg", 400, "Uploaded image is empty."),
    ],
    ids=["unsupported-type", "empty-file"],
)
async def test_batch_route_rejects_invalid_uploads(
    async_client: AsyncClient,
    filename: str,
    content: bytes,
    content_type: str,
    status_code: int,
    detail: str,
) -> None:
    with patch("backend.api.scan_routes.identify_cards_from_image") as identify:
        response = await async_client.post(
            "/api/scan/batch",
            files={"image": (filename, content, content_type)},
        )

    assert response.status_code == status_code
    assert response.json()["detail"] == detail
    identify.assert_not_called()


@pytest.mark.asyncio
async def test_batch_route_turns_an_unreadable_photo_into_bad_request(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/api/scan/batch",
        files={"image": ("cards.jpg", b"definitely-not-a-jpeg", "image/jpeg")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Could not read that image."


@pytest.mark.asyncio
async def test_batch_route_passes_scan_service_errors_through(async_client: AsyncClient) -> None:
    with patch(
        "backend.api.scan_routes.identify_cards_from_image",
        new=MagicMock(
            side_effect=HTTPException(status_code=503, detail="The scan service is not configured.")
        ),
    ):
        response = await async_client.post(
            "/api/scan/batch",
            files={"image": ("cards.jpg", b"image-bytes", "image/jpeg")},
        )

    assert response.status_code == 503
    assert response.json()["detail"] == "The scan service is not configured."