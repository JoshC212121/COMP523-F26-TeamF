from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import cv2
import httpx
import numpy as np
import pytest
from fastapi import HTTPException

from backend.models.card_model import CardIdentity
from backend.services.batch_scan_service import (
    identify_cards_from_image,
    identify_crops,
    identify_single_crop,
)
from backend.services.card_detect_service import DetectedCrop, DetectedPhoto
from backend.services.scrydex_service import ScrydexAuthError, ScrydexLookup


@pytest.mark.asyncio
async def test_identify_crops_parses_numbers_and_pads_missing_cards() -> None:
    response = MagicMock()
    response.text = '[{"name": "Pikachu", "card_number": "025/165", "language": "English"}]'
    client = MagicMock()
    client.models.generate_content.return_value = response

    with patch("backend.services.batch_scan_service.load_dotenv"), patch.dict(
        "os.environ", {"GEMINI_API_KEY": "test-key"}
    ), patch(
        "backend.services.batch_scan_service.genai.Client", return_value=client
    ), patch(
        "backend.services.batch_scan_service.types.Part.from_bytes", return_value="part"
    ):
        identities = await identify_crops([b"one", b"two"])

    assert identities[0].name == "Pikachu"
    assert identities[0].card_number == "025"
    assert identities[1].name == "Unknown"


@pytest.mark.asyncio
async def test_identify_cards_prices_each_crop_and_stops_after_auth_failure() -> None:
    photo = DetectedPhoto(
        width=1000,
        height=800,
        cards=[
            DetectedCrop(box=(1, 2, 3, 4), fit=0.9, jpeg=b"a"),
            DetectedCrop(box=(5, 6, 7, 8), fit=0.9, jpeg=b"b"),
        ],
    )

    async def _lookup(identity: CardIdentity, crop: bytes, client) -> ScrydexLookup:
        _ = crop, client
        if identity.name == "Pikachu":
            raise ScrydexAuthError("rejected")
        return ScrydexLookup(name=identity.name, set_name="Jungle", pricing=2, scrydex_id="jungle-1")

    with patch(
        "backend.services.batch_scan_service.detect_cards", return_value=photo
    ), patch(
        "backend.services.batch_scan_service.identify_crops",
        new=AsyncMock(
            return_value=[
                CardIdentity(name="Pikachu", card_number="58", language="English"),
                CardIdentity(name="Jigglypuff", card_number="54", language="English"),
            ]
        ),
    ), patch(
        "backend.services.batch_scan_service.lookup_card", new=AsyncMock(side_effect=_lookup)
    ) as lookup:
        result = await identify_cards_from_image(b"photo")

    assert lookup.await_count == 1
    assert result.cards[0].warning == "Scrydex rejected the API key or team id."
    assert result.cards[1].warning == "Scrydex rejected the API key or team id."
    assert result.cards[1].card.name == "Jigglypuff"
    assert result.image_width == 1000


@pytest.mark.asyncio
async def test_identify_cards_skips_scrydex_for_unknown_crops() -> None:
    photo = DetectedPhoto(
        width=10,
        height=10,
        cards=[DetectedCrop(box=(0, 0, 10, 10), fit=1, jpeg=b"a")],
        fallback=True,
    )
    with patch(
        "backend.services.batch_scan_service.detect_cards", return_value=photo
    ), patch(
        "backend.services.batch_scan_service.identify_crops",
        new=AsyncMock(return_value=[CardIdentity(name="Unknown")]),
    ), patch(
        "backend.services.batch_scan_service.lookup_card", new=AsyncMock()
    ) as lookup:
        result = await identify_cards_from_image(b"photo")

    lookup.assert_not_awaited()
    assert result.warnings == ["No separate cards were found, so the whole photo was used."]
    assert result.cards[0].warning == "This crop could not be identified."


@pytest.mark.asyncio
async def test_identify_crops_maps_server_error_to_unavailable() -> None:
    from google.genai import errors

    client = MagicMock()
    client.models.generate_content.side_effect = errors.ServerError(
        503,
        {"error": {"message": "temporarily unavailable"}},
    )

    with patch("backend.services.batch_scan_service.load_dotenv"), patch.dict(
        "os.environ", {"GEMINI_API_KEY": "test-key"}
    ), patch(
        "backend.services.batch_scan_service.genai.Client", return_value=client
    ), patch(
        "backend.services.batch_scan_service.types.Part.from_bytes", return_value="part"
    ):
        with pytest.raises(HTTPException) as caught:
            await identify_crops([b"one"])

    assert caught.value.status_code == 503
    assert caught.value.detail == "The scan service is temporarily down. Use search or try again later."
    assert client.models.generate_content.call_count == 2


@pytest.mark.asyncio
async def test_identify_crops_retries_a_temporary_server_error() -> None:
    from google.genai import errors

    response = MagicMock()
    response.text = '[{"name": "Pikachu", "card_number": "58", "language": "English"}]'
    client = MagicMock()
    client.models.generate_content.side_effect = [
        errors.ServerError(503, {"error": {"message": "temporarily unavailable"}}),
        response,
    ]

    with patch("backend.services.batch_scan_service.load_dotenv"), patch.dict(
        "os.environ", {"GEMINI_API_KEY": "test-key"}
    ), patch(
        "backend.services.batch_scan_service.genai.Client", return_value=client
    ), patch(
        "backend.services.batch_scan_service.types.Part.from_bytes", return_value="part"
    ):
        identities = await identify_crops([b"one"])

    assert identities[0].name == "Pikachu"
    assert client.models.generate_content.call_count == 2


@pytest.mark.asyncio
async def test_identify_crops_retries_a_connection_error_once() -> None:
    response = MagicMock()
    response.text = '[{"name": "Pikachu", "card_number": "58", "language": "English"}]'
    client = MagicMock()
    client.models.generate_content.side_effect = [
        httpx.ConnectError("name lookup failed"),
        response,
    ]

    with patch("backend.services.batch_scan_service.load_dotenv"), patch.dict(
        "os.environ", {"GEMINI_API_KEY": "test-key"}
    ), patch(
        "backend.services.batch_scan_service.genai.Client", return_value=client
    ), patch(
        "backend.services.batch_scan_service.types.Part.from_bytes", return_value="part"
    ):
        identities = await identify_crops([b"one"])

    assert identities[0].name == "Pikachu"
    assert client.models.generate_content.call_count == 2


@pytest.mark.asyncio
async def test_identify_crops_reports_unreachable_after_connection_retries() -> None:
    client = MagicMock()
    client.models.generate_content.side_effect = httpx.ConnectError("name lookup failed")

    with patch("backend.services.batch_scan_service.load_dotenv"), patch.dict(
        "os.environ", {"GEMINI_API_KEY": "test-key"}
    ), patch(
        "backend.services.batch_scan_service.genai.Client", return_value=client
    ), patch(
        "backend.services.batch_scan_service.types.Part.from_bytes", return_value="part"
    ):
        with pytest.raises(HTTPException) as caught:
            await identify_crops([b"one"])

    assert caught.value.status_code == 503
    assert caught.value.detail == "The scan service could not be reached. Try again in a moment."
    assert client.models.generate_content.call_count == 2


@pytest.mark.asyncio
async def test_identify_crops_tries_the_next_model_when_gemini_rejects_the_request() -> None:
    from google.genai import errors

    response = MagicMock()
    response.text = '[{"name": "Pikachu", "card_number": "58", "language": "English"}]'
    client = MagicMock()
    client.models.generate_content.side_effect = [
        errors.ClientError(
            400,
            {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad argument"}},
        ),
        response,
    ]

    with patch("backend.services.batch_scan_service.load_dotenv"), patch.dict(
        "os.environ", {"GEMINI_API_KEY": "test-key"}
    ), patch(
        "backend.services.batch_scan_service.genai.Client", return_value=client
    ), patch(
        "backend.services.batch_scan_service.types.Part.from_bytes", return_value="part"
    ):
        identities = await identify_crops([b"one"])

    assert identities[0].name == "Pikachu"
    calls = client.models.generate_content.call_args_list
    assert calls[0].kwargs["model"] == "gemini-flash-lite-latest"
    assert calls[0].kwargs["config"].thinking_config is None
    assert calls[1].kwargs["model"] == "gemini-3.5-flash"


@pytest.mark.asyncio
async def test_identify_single_crop_prices_the_adjusted_image() -> None:
    image = np.full((40, 30, 3), 255, dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", image)
    assert ok

    async def fake_identify(crops: list[bytes]) -> list[CardIdentity]:
        assert len(crops) == 1
        return [CardIdentity(name="Pidgey", card_number="16", language="English")]

    async def fake_lookup(identity: CardIdentity, jpeg: bytes, client: object) -> ScrydexLookup:
        _ = identity, jpeg, client
        return ScrydexLookup(
            name="Pidgey",
            set_name="Paldea Evolved",
            pricing=0.2,
            image_url="https://images.example/pidgey.jpg",
            scrydex_id="sv3-16",
            number="16",
            language="English",
        )

    with patch(
        "backend.services.batch_scan_service.identify_crops", new=fake_identify
    ), patch(
        "backend.services.batch_scan_service.lookup_card", new=fake_lookup
    ):
        card = await identify_single_crop(encoded.tobytes())

    assert card.card.name == "Pidgey"
    assert card.set_name == "Paldea Evolved"
    assert card.pricing == 0.2
    assert card.scrydex_id == "sv3-16"
