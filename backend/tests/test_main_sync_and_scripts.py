from __future__ import annotations

import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from backend.main import app, lifespan, verify_database_connection
from backend.repositories.pricing_catalog_repository import PricingCatalogRecord
from backend.scripts.create_database import (
    _create_database_if_missing,
    _normalized_postgres_url,
    _run_migrations,
)
from backend.scripts.reset_database import _reset_schema
from backend.scripts.seed_data import _parse_price, seed_dev_data
from backend.services.pricing_catalog_sync_service import (
    PricingCatalogSyncResult,
    get_pricing_catalog_sync_settings,
    refresh_pricing_catalog,
)


class _SessionContext:
    def __init__(self, session):
        self._session = session

    async def __aenter__(self):
        return self._session

    async def __aexit__(self, exc_type, exc, tb):
        _ = exc_type
        _ = exc
        _ = tb
        return False


class _FirstResult:
    def __init__(self, value):
        self._value = value

    def first(self):
        return self._value


class _SeedSession:
    def __init__(self, responses: list[object]):
        self.responses = list(responses)
        self.added: list[object] = []
        self.commits = 0

    async def exec(self, statement):
        _ = statement
        return _FirstResult(self.responses.pop(0))

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.commits += 1


@pytest.mark.asyncio
async def test_lifespan_runs_startup_hook() -> None:
    with patch("backend.main.verify_database_connection", new=AsyncMock()) as mock_startup:
        async with lifespan(app):
            pass

    mock_startup.assert_awaited_once()


@pytest.mark.asyncio
async def test_verify_database_connection_returns_early_for_non_postgres() -> None:
    with patch(
        "backend.main.get_database_settings",
        return_value=SimpleNamespace(data_provider="mock"),
    ), patch("backend.main.SessionLocal") as mock_session_local:
        await verify_database_connection()

    mock_session_local.assert_not_called()


@pytest.mark.asyncio
async def test_verify_database_connection_checks_postgres() -> None:
    session = MagicMock(name="session")
    session.exec = AsyncMock()

    with patch(
        "backend.main.get_database_settings",
        return_value=SimpleNamespace(data_provider="postgres"),
    ), patch("backend.main.SessionLocal", return_value=_SessionContext(session)):
        await verify_database_connection()

    session.exec.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_patch_user_role_success(async_client) -> None:
    async def _mock_update_user_role(*, user_id, role, repository):
        _ = repository
        return {
            "id": user_id,
            "display_name": "Ash",
            "email": "ash@example.com",
            "role": role.value,
        }

    with patch("backend.api.admin_routes.update_user_role", new=MagicMock(side_effect=_mock_update_user_role)):
        response = await async_client.patch("/api/admin/users/user-1/role", json={"role": "collector"})

    assert response.status_code == 200
    assert response.json()["role"] == "collector"


def test_pricing_catalog_sync_settings_defaults() -> None:
    settings = get_pricing_catalog_sync_settings()

    assert settings.enabled is True
    assert settings.interval_seconds == 86400
    assert settings.run_on_startup is False


@pytest.mark.asyncio
async def test_refresh_pricing_catalog_maps_records_and_uses_repository() -> None:
    repository = MagicMock(name="repository")
    repository.replace_all_rows = AsyncMock(return_value=2)

    raw_records = [
        {
            "id": "11",
            "console_name": "Base Set",
            "product_name": "Charizard",
            "loose_price": 249.99,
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

    with patch(
        "backend.services.pricing_catalog_sync_service.generate_catalog_records",
        new=AsyncMock(return_value=raw_records),
    ) as mock_generate:
        result = await refresh_pricing_catalog(repository)

    mock_generate.assert_awaited_once()
    repository.replace_all_rows.assert_awaited_once()
    stored_records = repository.replace_all_rows.await_args.args[0]
    assert stored_records == [
        PricingCatalogRecord(
            id="11",
            console_name="Base Set",
            product_name="Charizard",
            loose_price=249.99,
            tcg_id="11",
            image_url="https://img/11.jpg",
        ),
        PricingCatalogRecord(
            id="12",
            console_name="Base Set",
            product_name="Blastoise",
            loose_price=90.0,
            tcg_id="12",
            image_url="",
        ),
    ]
    assert result == PricingCatalogSyncResult(rows_loaded=2)


def test_create_database_helpers_and_migration_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _normalized_postgres_url("postgresql+asyncpg://user:pass@host/db") == "postgresql://user:pass@host/db"

    with patch("backend.scripts.create_database.subprocess.run") as mock_run:
        _run_migrations()

    assert mock_run.call_args.args[0][2:] == ["alembic", "upgrade", "head"]


@pytest.mark.asyncio
async def test_create_database_if_missing_covers_error_existing_and_create_paths() -> None:
    connection = MagicMock(name="connection")
    connection.fetchval = AsyncMock(return_value=True)
    connection.execute = AsyncMock()
    connection.close = AsyncMock()

    with patch(
        "backend.scripts.create_database.get_database_settings",
        return_value=SimpleNamespace(database_url="postgresql+asyncpg://user:pass@host:5432/"),
    ):
        with pytest.raises(RuntimeError, match="DATABASE_URL must include a database name."):
            await _create_database_if_missing()

    with patch(
        "backend.scripts.create_database.get_database_settings",
        return_value=SimpleNamespace(database_url="postgresql+asyncpg://user:pass@host:5432/pokemon"),
    ), patch("backend.scripts.create_database.asyncpg.connect", AsyncMock(return_value=connection)):
        await _create_database_if_missing()

    connection.execute.assert_not_awaited()

    create_connection = MagicMock(name="create_connection")
    create_connection.fetchval = AsyncMock(return_value=False)
    create_connection.execute = AsyncMock()
    create_connection.close = AsyncMock()

    with patch(
        "backend.scripts.create_database.get_database_settings",
        return_value=SimpleNamespace(database_url="postgresql+asyncpg://user:pass@host:5432/pokemon"),
    ), patch("backend.scripts.create_database.asyncpg.connect", AsyncMock(return_value=create_connection)):
        await _create_database_if_missing()

    create_connection.execute.assert_awaited_once_with('CREATE DATABASE "pokemon"')


@pytest.mark.asyncio
async def test_reset_schema_executes_drop_and_create() -> None:
    connection = MagicMock(name="connection")
    connection.execute = AsyncMock()
    connection.close = AsyncMock()

    with patch(
        "backend.scripts.reset_database.get_database_settings",
        return_value=SimpleNamespace(database_url="postgresql+asyncpg://user:pass@host:5432/pokemon"),
    ), patch("backend.scripts.reset_database.asyncpg.connect", AsyncMock(return_value=connection)):
        await _reset_schema()

    assert connection.execute.await_args_list[0].args[0] == "DROP SCHEMA IF EXISTS public CASCADE"
    assert connection.execute.await_args_list[1].args[0] == "CREATE SCHEMA public"


@pytest.mark.asyncio
async def test_seed_dev_data_covers_existing_items_and_csv_seed(tmp_path: Path) -> None:
    existing_items_session = _SeedSession([None, object()])
    await seed_dev_data(existing_items_session)
    assert existing_items_session.commits == 1

    csv_path = tmp_path / "pokemon_cards.csv"
    rows = ["id,product-name,console-name,new-price"]
    rows.extend(f"pc-{index},Card {index},Set {index},{index}" for index in range(1, 15))
    rows[2] = "pc-2,Pikachu,Pokemon Jungle,not-a-price"
    csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    session = _SeedSession([None, None])

    with patch("backend.scripts.seed_data.CSV_PATH", csv_path):
        await seed_dev_data(session)

    assert _parse_price(None) == 0.0
    assert _parse_price("oops") == 0.0
    assert _parse_price("-5") == 0.0
    assert len(session.added) == 13
    assert session.added[0].id == "demo-user"
    assert session.added[1].card_id == "pc-1"
    assert session.added[2].price == 0.0
    assert session.commits == 1


@pytest.mark.asyncio
async def test_script_main_functions_and_entrypoints() -> None:
    with patch("backend.scripts.create_database.SessionLocal", return_value=_SessionContext(MagicMock())), patch(
        "backend.scripts.create_database.seed_dev_data",
        new=AsyncMock(),
    ) as mock_seed_dev_data:
        from backend.scripts.create_database import _seed

        await _seed()

    mock_seed_dev_data.assert_awaited_once()

    with patch("backend.scripts.create_database._create_database_if_missing", new=AsyncMock()), patch(
        "backend.scripts.create_database._run_migrations"
    ) as mock_run_migrations, patch(
        "backend.scripts.create_database._seed",
        new=AsyncMock(),
    ):
        from backend.scripts.create_database import _main as create_main

        await create_main()

    mock_run_migrations.assert_called_once()

    with patch("backend.scripts.reset_database._create_database_if_missing", new=AsyncMock()), patch(
        "backend.scripts.reset_database._reset_schema",
        new=AsyncMock(),
    ), patch("backend.scripts.reset_database._run_migrations") as mock_reset_run_migrations, patch(
        "backend.scripts.reset_database.SessionLocal",
        return_value=_SessionContext(MagicMock()),
    ), patch("backend.scripts.reset_database.seed_dev_data", new=AsyncMock()):
        from backend.scripts.reset_database import _main as reset_main

        await reset_main()

    mock_reset_run_migrations.assert_called_once()

    def _close_coro(coro):
        coro.close()

    create_database_module = sys.modules.pop("backend.scripts.create_database", None)
    try:
        with patch("asyncio.run", side_effect=_close_coro) as mock_asyncio_run:
            runpy.run_module("backend.scripts.create_database", run_name="__main__")
    finally:
        if create_database_module is not None:
            sys.modules["backend.scripts.create_database"] = create_database_module
    assert mock_asyncio_run.called

    reset_database_module = sys.modules.pop("backend.scripts.reset_database", None)
    try:
        with patch("asyncio.run", side_effect=_close_coro) as mock_asyncio_run:
            runpy.run_module("backend.scripts.reset_database", run_name="__main__")
    finally:
        if reset_database_module is not None:
            sys.modules["backend.scripts.reset_database"] = reset_database_module
    assert mock_asyncio_run.called


@pytest.mark.asyncio
async def test_health_check_returns_200(async_client: AsyncClient) -> None:
    response = await async_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}