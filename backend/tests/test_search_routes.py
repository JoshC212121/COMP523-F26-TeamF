from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from backend.auth.dependencies import get_current_user
from backend.auth.jwt_service import AuthTokenPayload
from backend.db.models import PricingCatalogTable
from backend.main import app


@pytest.fixture
def search_routes_sessionlocal(monkeypatch: pytest.MonkeyPatch, db_session_factory):
    monkeypatch.setattr("backend.api.search_routes.SessionLocal", db_session_factory)
    return db_session_factory


@asynccontextmanager
async def _client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


async def _seed_charizard(session_factory) -> None:
    async with session_factory() as session:
        session.add(
            PricingCatalogTable(
                id="base1-4",
                console_name="Pokemon Base Set",
                product_name="Charizard #4",
                loose_price=249.99,
                tcg_id="base1-4",
                image_url="https://example.com/cards/charizard.jpg",
            )
        )
        await session.commit()


@pytest.mark.asyncio(loop_scope="session")
async def test_search_cards_valid_query_returns_pricing_results(search_routes_sessionlocal) -> None:
    await _seed_charizard(search_routes_sessionlocal)

    async with _client() as client:
        response = await client.get("/api/search/cards", params={"query": "Charizard"})

    assert response.status_code == 200
    body = response.json()
    assert "results" in body
    assert len(body["results"]) == 1

    first_result = body["results"][0]
    assert isinstance(first_result["loose_price"], float)
    assert first_result["id"] == "base1-4"
    assert first_result["product_name"] == "Charizard #4"
    assert first_result["image_url"] == "https://example.com/cards/charizard.jpg"


@pytest.mark.asyncio(loop_scope="session")
async def test_search_cards_query_is_case_insensitive(search_routes_sessionlocal) -> None:
    await _seed_charizard(search_routes_sessionlocal)

    async with _client() as client:
        response = await client.get("/api/search/cards", params={"query": "chariz"})

    assert response.status_code == 200
    assert len(response.json()["results"]) == 1


@pytest.mark.asyncio(loop_scope="session")
async def test_search_cards_no_match_returns_empty_results(search_routes_sessionlocal) -> None:
    _ = search_routes_sessionlocal

    async with _client() as client:
        response = await client.get("/api/search/cards", params={"query": "MissingNo999"})

    assert response.status_code == 200
    assert response.json() == {"results": []}


@pytest.mark.asyncio
async def test_search_cards_missing_query_returns_422(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/search/cards")

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_search_cards_short_query_returns_422(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/search/cards", params={"query": "C"})

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_search_scrydex_returns_named_matches(async_client: AsyncClient) -> None:
    matches = [
        {
            "id": "sv3-16",
            "name": "Pidgey",
            "number": "16",
            "set_name": "Paldea Evolved",
            "pricing": 0.2,
            "image_url": "https://images.example/pidgey.jpg",
            "language": "English",
        }
    ]
    with patch("backend.api.search_routes.search_named_cards", new=AsyncMock(return_value=matches)):
        response = await async_client.get("/api/search/scrydex", params={"query": "Pidgey"})

    assert response.status_code == 200
    assert response.json()["results"][0]["name"] == "Pidgey"


@pytest.mark.asyncio
async def test_search_scrydex_rejects_non_collector(async_client: AsyncClient) -> None:
    app.dependency_overrides[get_current_user] = lambda: AuthTokenPayload(
        sub="test-user",
        email="tester@example.com",
        display_name="Test User",
        role="na",
        exp=4_102_444_800,
    )

    response = await async_client.get("/api/search/scrydex", params={"query": "Pidgey"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient role for this action."


@pytest.mark.asyncio(loop_scope="session")
async def test_search_card_info_valid_payload_returns_pricing_results(search_routes_sessionlocal) -> None:
    await _seed_charizard(search_routes_sessionlocal)

    payload = {
        "name": "Charizard",
        "card_number": "4",
        "language": "English",
    }

    async with _client() as client:
        response = await client.post("/api/search/card-info", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert "results" in body
    assert len(body["results"]) == 1
    assert isinstance(body["results"][0]["loose_price"], float)
    assert body["results"][0]["product_name"] == "Charizard #4"


@pytest.mark.asyncio
async def test_search_card_info_missing_required_body_field_returns_422(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post("/api/search/card-info", json={"card_number": "4"})

    assert response.status_code == 422