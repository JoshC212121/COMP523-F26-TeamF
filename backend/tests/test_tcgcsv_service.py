from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from backend.db.models import PricingCatalogTable
from backend.models.card_model import CardIdentity
from backend.services.tcgcsv_service import (
    generate_catalog_records,
    get_all_card_info,
    get_card_info,
)


@pytest.fixture
def tcgcsv_test_sessionlocal(monkeypatch: pytest.MonkeyPatch, db_session_factory):
    monkeypatch.setattr("backend.services.tcgcsv_service.SessionLocal", db_session_factory)
    return db_session_factory


async def _seed_rows(session_factory, rows: list[PricingCatalogTable]) -> None:
    async with session_factory() as session:
        for row in rows:
            session.add(row)
        await session.commit()


@pytest.mark.asyncio(loop_scope="session")
async def test_get_card_info_returns_placeholder_when_no_match(tcgcsv_test_sessionlocal) -> None:
    _ = tcgcsv_test_sessionlocal

    price, set_name, image_url = await get_card_info(CardIdentity(name="Missingno"))

    assert price == 0.0
    assert set_name == "Unknown Set"
    assert image_url == "https://placehold.co/600x840?text=Card+Not+Found"


@pytest.mark.asyncio(loop_scope="session")
async def test_get_card_info_matches_by_name_substring(tcgcsv_test_sessionlocal) -> None:
    await _seed_rows(
        tcgcsv_test_sessionlocal,
        [
            PricingCatalogTable(
                id="100001",
                console_name="Base Set",
                product_name="Charizard",
                loose_price=249.99,
                tcg_id="100001",
                image_url="https://example.com/charizard.jpg",
            )
        ],
    )

    price, set_name, image_url = await get_card_info(CardIdentity(name="charizard"))

    assert price == 249.99
    assert set_name == "Base Set"
    assert image_url == "https://example.com/charizard.jpg"


@pytest.mark.asyncio(loop_scope="session")
async def test_get_card_info_prefers_row_whose_id_contains_card_number(
    tcgcsv_test_sessionlocal,
) -> None:
    await _seed_rows(
        tcgcsv_test_sessionlocal,
        [
            PricingCatalogTable(
                id="200001",
                console_name="Jungle",
                product_name="Pikachu",
                loose_price=5.0,
                tcg_id="200001",
                image_url="https://example.com/jungle-pikachu.jpg",
            ),
            PricingCatalogTable(
                id="300025",
                console_name="Base Set",
                product_name="Pikachu",
                loose_price=12.5,
                tcg_id="300025",
                image_url="https://example.com/base-pikachu.jpg",
            ),
        ],
    )

    price, set_name, _ = await get_card_info(CardIdentity(name="Pikachu", card_number="25"))

    assert price == 12.5
    assert set_name == "Base Set"


@pytest.mark.asyncio(loop_scope="session")
async def test_get_all_card_info_returns_matching_models(tcgcsv_test_sessionlocal) -> None:
    await _seed_rows(
        tcgcsv_test_sessionlocal,
        [
            PricingCatalogTable(
                id="400001",
                console_name="Evolutions",
                product_name="Mewtwo",
                loose_price=3.25,
                tcg_id="400001",
                image_url="https://example.com/mewtwo.jpg",
            ),
            PricingCatalogTable(
                id="400002",
                console_name="Fossil",
                product_name="Mew",
                loose_price=8.0,
                tcg_id="400002",
                image_url="",
            ),
        ],
    )

    results = await get_all_card_info(CardIdentity(name="Mew"))

    names = {result.product_name for result in results}
    assert names == {"Mew", "Mewtwo"}
    for result in results:
        assert result.loose_price in (3.25, 8.0)
        assert isinstance(result.image_url, str)


@pytest.mark.asyncio(loop_scope="session")
async def test_get_all_card_info_limits_results_to_ten(tcgcsv_test_sessionlocal) -> None:
    await _seed_rows(
        tcgcsv_test_sessionlocal,
        [
            PricingCatalogTable(
                id=f"50000{index}",
                console_name="Bulk Set",
                product_name=f"Eevee {index}",
                loose_price=1.0,
                tcg_id=f"50000{index}",
                image_url="",
            )
            for index in range(12)
        ],
    )

    results = await get_all_card_info(CardIdentity(name="Eevee"))

    assert len(results) == 10


def _mock_response(status_code: int = 200, payload: dict | None = None) -> MagicMock:
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = payload or {}
    if status_code >= 400:
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "error", request=MagicMock(), response=response
        )
    else:
        response.raise_for_status.return_value = None
    return response


def _patch_async_client(url_to_response) -> tuple[patch, AsyncMock]:
    client = MagicMock()
    client.get = AsyncMock(side_effect=url_to_response)

    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=client)
    context.__aexit__ = AsyncMock(return_value=False)

    patcher = patch(
        "backend.services.tcgcsv_service.httpx.AsyncClient", return_value=context
    )
    return patcher, client.get


@pytest.mark.asyncio(loop_scope="session")
async def test_generate_catalog_records_maps_products_and_prices() -> None:
    async def _respond(url: str, timeout: float = 0.0):
        _ = timeout
        if url.endswith("/groups"):
            return _mock_response(payload={"results": [{"groupId": 1, "name": "Base Set"}]})
        if url.endswith("/1/products"):
            return _mock_response(
                payload={
                    "results": [
                        {"productId": 11, "cleanName": "Charizard", "imageUrl": "https://img/11.jpg"},
                        {"productId": 12, "name": "Blastoise"},
                    ]
                }
            )
        if url.endswith("/1/prices"):
            return _mock_response(
                payload={
                    "results": [
                        {"productId": 11, "marketPrice": 200.0},
                        {"productId": 12, "marketPrice": None, "midPrice": 90.0},
                    ]
                }
            )
        raise AssertionError(f"unexpected url {url}")

    patcher, _ = _patch_async_client(_respond)
    with patcher, patch("backend.services.tcgcsv_service.asyncio.sleep", new=AsyncMock()):
        records = await generate_catalog_records()

    assert records == [
        {
            "id": "11",
            "console_name": "Base Set",
            "product_name": "Charizard",
            "loose_price": 200.0,
            "tcg_id": "11",
            "image_url": "https://img/11.jpg",
        },
        {
            "id": "12",
            "console_name": "Base Set",
            "product_name": "Blastoise",
            "loose_price": 90.0,
            "tcg_id": "12",
            "image_url": "",
        },
    ]


@pytest.mark.asyncio(loop_scope="session")
async def test_generate_catalog_records_keeps_highest_price_across_subtypes() -> None:
    async def _respond(url: str, timeout: float = 0.0):
        _ = timeout
        if url.endswith("/groups"):
            return _mock_response(payload={"results": [{"groupId": 2, "name": "Jungle"}]})
        if url.endswith("/2/products"):
            return _mock_response(payload={"results": [{"productId": 21, "cleanName": "Snorlax"}]})
        if url.endswith("/2/prices"):
            return _mock_response(
                payload={
                    "results": [
                        {"productId": 21, "marketPrice": 4.0},
                        {"productId": 21, "marketPrice": 15.0},
                        {"productId": 21, "marketPrice": 9.0},
                    ]
                }
            )
        raise AssertionError(f"unexpected url {url}")

    patcher, _ = _patch_async_client(_respond)
    with patcher, patch("backend.services.tcgcsv_service.asyncio.sleep", new=AsyncMock()):
        records = await generate_catalog_records()

    assert len(records) == 1
    assert records[0]["loose_price"] == 15.0


@pytest.mark.asyncio(loop_scope="session")
async def test_generate_catalog_records_skips_group_when_products_unavailable() -> None:
    async def _respond(url: str, timeout: float = 0.0):
        _ = timeout
        if url.endswith("/groups"):
            return _mock_response(
                payload={
                    "results": [
                        {"groupId": 3, "name": "Missing Group"},
                        {"groupId": 4, "name": "Fossil"},
                    ]
                }
            )
        if url.endswith("/3/products"):
            return _mock_response(status_code=404)
        if url.endswith("/4/products"):
            return _mock_response(payload={"results": [{"productId": 41, "cleanName": "Aerodactyl"}]})
        if url.endswith("/4/prices"):
            return _mock_response(payload={"results": [{"productId": 41, "marketPrice": 6.5}]})
        raise AssertionError(f"unexpected url {url}")

    patcher, mock_get = _patch_async_client(_respond)
    with patcher, patch("backend.services.tcgcsv_service.asyncio.sleep", new=AsyncMock()):
        records = await generate_catalog_records()

    assert [record["console_name"] for record in records] == ["Fossil"]
    requested_urls = [call.args[0] for call in mock_get.call_args_list]
    assert not any(url.endswith("/3/prices") for url in requested_urls)


@pytest.mark.asyncio(loop_scope="session")
async def test_generate_catalog_records_defaults_price_when_prices_fail() -> None:
    async def _respond(url: str, timeout: float = 0.0):
        _ = timeout
        if url.endswith("/groups"):
            return _mock_response(payload={"results": [{"groupId": 5, "name": "Team Rocket"}]})
        if url.endswith("/5/products"):
            return _mock_response(payload={"results": [{"productId": 51, "cleanName": "Dark Charizard"}]})
        if url.endswith("/5/prices"):
            raise httpx.ConnectError("boom")
        raise AssertionError(f"unexpected url {url}")

    patcher, _ = _patch_async_client(_respond)
    with patcher, patch("backend.services.tcgcsv_service.asyncio.sleep", new=AsyncMock()):
        records = await generate_catalog_records()

    assert len(records) == 1
    assert records[0]["loose_price"] == 0.0