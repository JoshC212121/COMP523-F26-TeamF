"""Postgres cache for Scrydex card lookups."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlmodel.ext.asyncio.session import AsyncSession

from ..db.models import ScrydexLookupCacheTable

CACHE_TTL = timedelta(hours=24)


class PostgresScrydexCacheRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_fresh(self, cache_key: str) -> dict | None:
        row = await self._session.get(ScrydexLookupCacheTable, cache_key)
        if row is None:
            return None

        fetched_at = row.fetched_at
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - fetched_at > CACHE_TTL:
            return None
        return row.payload

    async def upsert(self, cache_key: str, payload: dict) -> None:
        row = await self._session.get(ScrydexLookupCacheTable, cache_key)
        fetched_at = datetime.now(timezone.utc)
        if row is None:
            self._session.add(
                ScrydexLookupCacheTable(
                    cache_key=cache_key,
                    payload=payload,
                    fetched_at=fetched_at,
                )
            )
        else:
            row.payload = payload
            row.fetched_at = fetched_at
        await self._session.commit()
