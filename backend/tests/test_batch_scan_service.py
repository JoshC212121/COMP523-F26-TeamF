from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import cv2
import httpx
import numpy as np
import pytest
from fastapi import HTTPException

from backend.models.card_model import CardIdentity
from backend.models.card_search_model import CardPricingMatchModel
from backend.services.batch_scan_service import (
    _parse_identities,
    identify_cards_from_image,
    identify_crops,
    identify_single_crop,
)
from backend.services.card_detect_service import DetectedCrop, DetectedPhoto
from backend.services.scrydex_service import ScrydexAuthError, ScrydexLookup


@pytest.fixture(autouse=True)
def _empty_printing_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "backend.services.batch_scan_service.get_all_card_info",
        AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(
        "backend.services.batch_scan_service.search_printings",
        AsyncMock(return_value=[]),
    )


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
        "backend.services.batch_scan_service.get_all_card_info", new=AsyncMock(return_value=[])
    ), patch(
        "backend.services.batch_scan_service.search_printings", new=AsyncMock(return_value=[])
    ), patch(
        "backend.services.batch_scan_service.lookup_card", new=fake_lookup
    ):
        card = await identify_single_crop(encoded.tobytes())

    assert card.card.name == "Pidgey"
    assert card.set_name == "Paldea Evolved"
    assert card.pricing == 0.2
    assert card.scrydex_id == "sv3-16"


def _gemini_client(text: str | None) -> MagicMock:
    response = MagicMock()
    response.text = text
    client = MagicMock()
    client.models.generate_content.return_value = response
    return client


async def _identify_with_gemini_text(text: str | None, crop_count: int = 1):
    with patch("backend.services.batch_scan_service.load_dotenv"), patch.dict(
        "os.environ", {"GEMINI_API_KEY": "test-key"}
    ), patch(
        "backend.services.batch_scan_service.genai.Client", return_value=_gemini_client(text)
    ), patch(
        "backend.services.batch_scan_service.types.Part.from_bytes", return_value="part"
    ):
        return await identify_crops([b"crop"] * crop_count)


def _photo_with_crops(count: int, *, truncated: bool = False) -> DetectedPhoto:
    return DetectedPhoto(
        width=1000,
        height=800,
        cards=[
            DetectedCrop(box=(index, index, index + 10, index + 10), fit=0.9, jpeg=bytes([index]))
            for index in range(count)
        ],
        truncated=truncated,
    )


@pytest.mark.asyncio
async def test_identify_crops_reports_missing_api_key_as_unavailable() -> None:
    with patch("backend.services.batch_scan_service.load_dotenv"), patch.dict(
        "os.environ", {"GEMINI_API_KEY": ""}
    ):
        with pytest.raises(HTTPException) as caught:
            await identify_crops([b"one"])

    assert caught.value.status_code == 503
    assert caught.value.detail == "The scan service is not configured."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("text", "detail"),
    [
        ("", "The scan service returned an empty result."),
        ("not json", "The scan service returned an unreadable result."),
    ],
    ids=["empty-response", "invalid-json"],
)
async def test_identify_crops_reports_bad_gemini_responses_as_bad_gateway(
    text: str, detail: str
) -> None:
    with pytest.raises(HTTPException) as caught:
        await _identify_with_gemini_text(text)

    assert caught.value.status_code == 502
    assert caught.value.detail == detail


@pytest.mark.asyncio
async def test_identify_crops_drops_extra_results_beyond_the_crop_count() -> None:
    identities = await _identify_with_gemini_text(
        '[{"name": "Pikachu"}, {"name": "Raichu"}, {"name": "Pichu"}]', crop_count=2
    )

    assert [identity.name for identity in identities] == ["Pikachu", "Raichu"]


@pytest.mark.parametrize(
    ("raw", "expected_names"),
    [
        ('{"cards": [{"name": "Pikachu"}, {"name": "Eevee"}]}', ["Pikachu", "Eevee"]),
        ('{"items": [{"name": "Pikachu"}]}', ["Pikachu"]),
        ('{"name": "Mew"}', ["Mew"]),
        ('["not an object", {"name": "Eevee"}]', ["Unknown", "Eevee"]),
        ('[{"name": "   "}, {"card_number": "4"}]', ["Unknown", "Unknown"]),
        ('"Pikachu"', ["Unknown"]),
    ],
    ids=[
        "wrapped-in-cards",
        "wrapped-in-items",
        "single-object",
        "non-object-item",
        "blank-names",
        "bare-value",
    ],
)
def test_parse_identities_accepts_the_shapes_gemini_returns(
    raw: str, expected_names: list[str]
) -> None:
    identities = _parse_identities(raw, count=5)

    assert [identity.name for identity in identities] == expected_names


@pytest.mark.parametrize(
    ("item", "expected_number"),
    [
        ('{"name": "Pikachu", "card_number": "025/165"}', "025"),
        ('{"name": "Pikachu", "card number": "58/102"}', "58"),
        ('{"name": "Pikachu", "card_number": 58}', "58"),
        ('{"name": "Pikachu", "card_number": ""}', None),
        ('{"name": "Pikachu"}', None),
    ],
    ids=["with-set-total", "spaced-key", "integer", "empty", "missing"],
)
def test_parse_identities_reads_the_collector_number(
    item: str, expected_number: str | None
) -> None:
    identities = _parse_identities(f"[{item}]", count=1)

    assert identities[0].card_number == expected_number


@pytest.mark.asyncio
async def test_identify_cards_warns_when_cards_were_dropped() -> None:
    with patch(
        "backend.services.batch_scan_service.detect_cards",
        return_value=_photo_with_crops(1, truncated=True),
    ), patch(
        "backend.services.batch_scan_service.identify_crops",
        new=AsyncMock(return_value=[CardIdentity(name="Unknown")]),
    ):
        result = await identify_cards_from_image(b"photo")

    assert result.warnings == ["Only the first 12 cards were priced."]


@pytest.mark.asyncio
async def test_identify_cards_keeps_pricing_other_cards_after_a_network_error() -> None:
    async def _lookup(identity: CardIdentity, crop: bytes, client) -> ScrydexLookup:
        _ = crop, client
        if identity.name == "Pikachu":
            raise httpx.ConnectError("timed out")
        return ScrydexLookup(name=identity.name, set_name="Jungle", pricing=2.5)

    with patch(
        "backend.services.batch_scan_service.detect_cards", return_value=_photo_with_crops(2)
    ), patch(
        "backend.services.batch_scan_service.identify_crops",
        new=AsyncMock(
            return_value=[CardIdentity(name="Pikachu"), CardIdentity(name="Jigglypuff")]
        ),
    ), patch(
        "backend.services.batch_scan_service.lookup_card", new=AsyncMock(side_effect=_lookup)
    ) as lookup:
        result = await identify_cards_from_image(b"photo")

    assert lookup.await_count == 2
    assert result.cards[0].warning == "Scrydex could not be reached."
    assert result.cards[0].pricing == 0.0
    assert result.cards[1].warning is None
    assert result.cards[1].pricing == 2.5


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["unknown card", "  UNKNOWN  ", ""])
async def test_identify_cards_skips_scrydex_for_every_unknown_spelling(name: str) -> None:
    with patch(
        "backend.services.batch_scan_service.detect_cards", return_value=_photo_with_crops(1)
    ), patch(
        "backend.services.batch_scan_service.identify_crops",
        new=AsyncMock(return_value=[CardIdentity(name=name)]),
    ), patch(
        "backend.services.batch_scan_service.lookup_card", new=AsyncMock()
    ) as lookup:
        result = await identify_cards_from_image(b"photo")

    lookup.assert_not_awaited()
    assert result.cards[0].warning == "This crop could not be identified."


@pytest.mark.asyncio
async def test_identify_cards_prefers_scrydex_details_and_lists_multiple_printings() -> None:
    printings = [
        {"id": "base1-58", "name": "Pikachu", "number": "58", "set_name": "Base Set", "pricing": 3.0},
        {"id": "base2-60", "name": "Pikachu", "number": "60", "set_name": "Jungle", "pricing": 1.5},
    ]
    lookups = [
        ScrydexLookup(name="Pikachu", number="58", set_name="Base Set", pricing=3.0, matches=printings),
        ScrydexLookup(name="Eevee", number="51", set_name="Jungle", pricing=1.0, matches=printings[:1]),
    ]

    with patch(
        "backend.services.batch_scan_service.detect_cards", return_value=_photo_with_crops(2)
    ), patch(
        "backend.services.batch_scan_service.identify_crops",
        new=AsyncMock(
            return_value=[
                CardIdentity(name="Pikachu Holo", card_number="58"),
                CardIdentity(name="Eevee", card_number="51", language="English"),
            ]
        ),
    ), patch(
        "backend.services.batch_scan_service.lookup_card", new=AsyncMock(side_effect=lookups)
    ):
        result = await identify_cards_from_image(b"photo")

    assert result.cards[0].card.name == "Pikachu"
    assert [match.id for match in result.cards[0].matches] == ["base1-58", "base2-60"]
    assert result.cards[1].matches is None
    assert result.cards[1].card.language == "English"
    assert [card.index for card in result.cards] == [0, 1]


@pytest.mark.asyncio
async def test_identify_cards_uses_catalog_printings_like_a_single_scan() -> None:
    refreshed = datetime.now(timezone.utc)
    catalog = [
        CardPricingMatchModel(
            id="jp-1",
            console_name="Japanese Base Set",
            product_name="Pikachu #58",
            loose_price=1.0,
            tcg_id=None,
            image_url="https://images.example/jp.jpg",
            refreshed_at=refreshed,
        ),
        CardPricingMatchModel(
            id="en-1",
            console_name="Base Set",
            product_name="Pikachu #58",
            loose_price=4.0,
            tcg_id=None,
            image_url="https://images.example/en.jpg",
            refreshed_at=refreshed,
        ),
    ]

    with patch(
        "backend.services.batch_scan_service.detect_cards", return_value=_photo_with_crops(1)
    ), patch(
        "backend.services.batch_scan_service.identify_crops",
        new=AsyncMock(
            return_value=[CardIdentity(name="Pikachu", card_number="58", language="English")]
        ),
    ), patch(
        "backend.services.batch_scan_service.get_all_card_info",
        new=AsyncMock(return_value=catalog),
    ), patch(
        "backend.services.batch_scan_service.lookup_card", new=AsyncMock()
    ) as lookup:
        result = await identify_cards_from_image(b"photo")

    lookup.assert_not_awaited()
    assert result.cards[0].scrydex_id == "en-1"
    assert result.cards[0].image_url == "https://images.example/en.jpg"
    assert [match.id for match in result.cards[0].matches or []] == ["en-1", "jp-1"]
    assert result.cards[0].matches[1].image_url == "https://images.example/jp.jpg"


@pytest.mark.asyncio
async def test_identify_cards_includes_english_printings_when_the_read_is_japanese() -> None:
    named = [
        {
            "id": "ja-1",
            "name": "Pikachu",
            "number": "25",
            "set_name": "Pokemon Card 151",
            "pricing": 1.0,
            "image_url": "https://images.example/ja.jpg",
            "language": "Japanese",
        },
        {
            "id": "en-1",
            "name": "Pikachu",
            "number": "25",
            "set_name": "Base Set",
            "pricing": 3.0,
            "image_url": "https://images.example/en.jpg",
            "language": "English",
        },
        {
            "id": "en-2",
            "name": "Pikachu",
            "number": "58",
            "set_name": "Jungle",
            "pricing": 2.0,
            "image_url": "https://images.example/jungle.jpg",
            "language": "English",
        },
    ]

    with patch(
        "backend.services.batch_scan_service.detect_cards", return_value=_photo_with_crops(1)
    ), patch(
        "backend.services.batch_scan_service.identify_crops",
        new=AsyncMock(
            return_value=[CardIdentity(name="Pikachu", card_number="25", language="Japanese")]
        ),
    ), patch(
        "backend.services.batch_scan_service.lookup_card",
        new=AsyncMock(
            return_value=ScrydexLookup(
                name="Pikachu",
                number="25",
                set_name="Pokemon Card 151",
                pricing=1.0,
                scrydex_id="ja-1",
                language="Japanese",
            )
        ),
    ), patch(
        "backend.services.batch_scan_service.search_printings",
        new=AsyncMock(return_value=named),
    ):
        result = await identify_cards_from_image(b"photo")

    assert [match.id for match in result.cards[0].matches or []] == ["ja-1", "en-1", "en-2"]
    assert result.cards[0].matches[1].image_url == "https://images.example/en.jpg"