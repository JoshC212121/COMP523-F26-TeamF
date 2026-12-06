from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from backend.models.card_model import CardIdentity
from backend.services.scrydex_service import (
    ScrydexAuthError,
    build_card_query,
    collector_number,
    lookup_card,
    near_mint_market_usd,
    search_named_cards,
)


def _priced_card(card_id: str, name: str, number: str, market: float, condition: str = "NM") -> dict:
    return {
        "id": card_id,
        "name": name,
        "number": number,
        "printed_number": number,
        "language": "English",
        "expansion": {"name": "Base Set"},
        "images": [{"type": "front", "medium": f"https://images.example/{card_id}.jpg"}],
        "variants": [
            {
                "prices": [
                    {"type": "raw", "condition": "LP", "currency": "USD", "market": 1.0},
                    {"type": "raw", "condition": condition, "currency": "USD", "market": market},
                ]
            }
        ],
    }


def test_near_mint_market_usd_prefers_near_mint_over_other_raw_prices() -> None:
    price = near_mint_market_usd(_priced_card("base1-4", "Charizard", "4", 249.5))

    assert price == 249.5


def test_collector_number_strips_leading_zeros() -> None:
    assert collector_number("004/102") == "4"
    assert collector_number("SWSH001") == "SWSH001"


def test_build_card_query_includes_name_number_and_language() -> None:
    query = build_card_query("Pikachu", "25", "English", include_number=True)

    assert query == 'name:"Pikachu" number:"25" language_code:EN'


@pytest.mark.asyncio
async def test_lookup_card_uses_search_and_skips_vision_on_a_hit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/pokemon/v1/cards"
        assert request.headers["X-Api-Key"] == "test-key"
        assert request.headers["X-Team-ID"] == "team-1"
        return httpx.Response(
            200,
            json={"data": [_priced_card("base1-58", "Pikachu", "58", 3.25)]},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch.dict("os.environ", {"SCRYDEX_API_KEY": "test-key", "SCRYDEX_TEAM_ID": "team-1"}), patch(
        "backend.services.scrydex_service._read_cached", new=AsyncMock(return_value=None)
    ), patch(
        "backend.services.scrydex_service._write_cached", new=AsyncMock()
    ) as write_cached:
        lookup = await lookup_card(
            CardIdentity(name="Pikachu", card_number="058", language="English"),
            b"crop",
            client,
        )

    assert lookup.scrydex_id == "base1-58"
    assert lookup.set_name == "Base Set"
    assert lookup.pricing == 3.25
    assert lookup.image_url == "https://images.example/base1-58.jpg"
    assert lookup.matches is None
    write_cached.assert_awaited()
    await client.aclose()


@pytest.mark.asyncio
async def test_lookup_card_returns_several_printings() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/pokemon/v1/cards"
        assert "/vision/" not in str(request.url)
        return httpx.Response(
            200,
            json={
                "data": [
                    _priced_card("base1-25", "Pikachu", "25", 3.0),
                    _priced_card("sv03-25", "Pikachu", "25", 8.0),
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch.dict("os.environ", {"SCRYDEX_API_KEY": "test-key", "SCRYDEX_TEAM_ID": "team-1"}), patch(
        "backend.services.scrydex_service._read_cached", new=AsyncMock(return_value=None)
    ), patch("backend.services.scrydex_service._write_cached", new=AsyncMock()):
        lookup = await lookup_card(
            CardIdentity(name="Pikachu", card_number="25", language="English"),
            b"crop",
            client,
        )

    assert lookup.matches is not None
    assert [match["id"] for match in lookup.matches] == ["base1-25", "sv03-25"]
    assert lookup.scrydex_id == "base1-25"
    await client.aclose()


@pytest.mark.asyncio
async def test_lookup_card_does_not_keep_a_printing_with_the_wrong_number() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "/vision/" not in str(request.url)
        return httpx.Response(
            200,
            json={
                "data": [
                    _priced_card("wrong-1", "Charizard", "4", 100.0),
                    _priced_card("wrong-2", "Charizard", "6", 20.0),
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch.dict("os.environ", {"SCRYDEX_API_KEY": "test-key", "SCRYDEX_TEAM_ID": "team-1"}), patch(
        "backend.services.scrydex_service._read_cached", new=AsyncMock(return_value=None)
    ), patch("backend.services.scrydex_service._write_cached", new=AsyncMock()) as write_cached:
        lookup = await lookup_card(
            CardIdentity(name="Charizard", card_number="168", language="English"),
            b"crop",
            client,
        )

    assert lookup.scrydex_id is None
    assert lookup.image_url is None
    assert lookup.matches is not None
    assert [match["id"] for match in lookup.matches] == ["wrong-1", "wrong-2"]
    write_cached.assert_not_awaited()
    await client.aclose()


@pytest.mark.asyncio
async def test_lookup_card_uses_vision_only_after_search_misses() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/cards"):
            return httpx.Response(200, json={"data": []})
        assert request.url.path == "/vision/v1/cards/identify"
        return httpx.Response(
            200,
            json={
                "data": {
                    "matches": [
                        {"score": 0.2, "card": _priced_card("low", "Other", "1", 1)},
                        {"score": 0.9, "card": _priced_card("high", "Pikachu", "58", 4)},
                    ]
                }
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch.dict("os.environ", {"SCRYDEX_API_KEY": "test-key", "SCRYDEX_TEAM_ID": "team-1"}), patch(
        "backend.services.scrydex_service._read_cached", new=AsyncMock(return_value=None)
    ), patch("backend.services.scrydex_service._write_cached", new=AsyncMock()):
        lookup = await lookup_card(
            CardIdentity(name="Pikachu", card_number=None, language="English"),
            b"crop",
            client,
        )

    assert calls == ["/pokemon/v1/cards", "/vision/v1/cards/identify"]
    assert lookup.scrydex_id == "high"
    await client.aclose()


@pytest.mark.asyncio
async def test_lookup_card_stops_on_rejected_credentials() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "nope"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch.dict("os.environ", {"SCRYDEX_API_KEY": "bad", "SCRYDEX_TEAM_ID": "team"}), patch(
        "backend.services.scrydex_service._read_cached", new=AsyncMock(return_value=None)
    ):
        with pytest.raises(ScrydexAuthError):
            await lookup_card(
                CardIdentity(name="Pikachu", card_number="58", language="English"),
                b"crop",
                client,
            )
    await client.aclose()


@pytest.mark.asyncio
async def test_search_named_cards_returns_scrydex_matches() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["q"] == 'name:"Pidgey"'
        return httpx.Response(
            200,
            json={"data": [_priced_card("sv3-16", "Pidgey", "16", 0.2)]},
        )

    real_client = httpx.AsyncClient
    with patch.dict("os.environ", {"SCRYDEX_API_KEY": "test-key", "SCRYDEX_TEAM_ID": "team"}), patch(
        "backend.services.scrydex_service.httpx.AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    ):
        matches = await search_named_cards("Pidgey")

    assert matches[0]["name"] == "Pidgey"
    assert matches[0]["set_name"] == "Base Set"
    assert matches[0]["pricing"] == 0.2
