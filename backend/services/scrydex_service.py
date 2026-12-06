"""Scrydex search for a card's set, Near Mint price, and official image."""

from __future__ import annotations

import logging
import os
from dataclasses import asdict, dataclass

import httpx
from dotenv import load_dotenv

from ..db.session import SessionLocal
from ..models.card_model import CardIdentity
from ..repositories.scrydex_cache_repository import PostgresScrydexCacheRepository

logger = logging.getLogger(__name__)

SCRYDEX_API = "https://api.scrydex.com"
LANGUAGE_CODES = {
    "english": "EN",
    "japanese": "JA",
    "chinese": "ZH",
    "korean": "KO",
    "german": "DE",
    "french": "FR",
    "italian": "IT",
    "spanish": "ES",
    "portuguese": "PT",
}


class ScrydexAuthError(Exception):
    """The Scrydex key or team id was rejected."""


@dataclass
class ScrydexLookup:
    set_name: str | None = None
    pricing: float = 0.0
    image_url: str | None = None
    scrydex_id: str | None = None
    name: str | None = None
    number: str | None = None
    language: str | None = None
    warning: str | None = None
    matches: list[dict] | None = None

    def to_payload(self) -> dict:
        return asdict(self)

    @classmethod
    def from_payload(cls, payload: dict) -> ScrydexLookup:
        return cls(**payload)


def scrydex_headers() -> dict[str, str] | None:
    load_dotenv()
    api_key = (os.getenv("SCRYDEX_API_KEY") or "").strip()
    team_id = (os.getenv("SCRYDEX_TEAM_ID") or "").strip()
    if not api_key or not team_id:
        return None
    return {"X-Api-Key": api_key, "X-Team-ID": team_id}


def _same_collector_number(requested: str | None, found: str | None) -> bool:
    wanted = collector_number(requested)
    if not wanted:
        return True
    return collector_number(found) == wanted


def collector_number(card_number: str | None) -> str | None:
    if not card_number:
        return None
    token = str(card_number).split("/")[0].strip()
    if not token:
        return None
    if token.isdigit():
        return token.lstrip("0") or "0"
    return token


def language_code(language: str | None) -> str | None:
    if not language:
        return None
    return LANGUAGE_CODES.get(language.strip().lower())


def build_card_query(
    name: str,
    number: str | None,
    language: str | None,
    *,
    include_number: bool,
) -> str:
    safe_name = name.replace('"', "").strip() or "Unknown"
    parts = [f'name:"{safe_name}"']
    if include_number and number:
        parts.append(f'number:"{number}"')
    code = language_code(language)
    if code:
        parts.append(f"language_code:{code}")
    return " ".join(parts)


def near_mint_market_usd(card: dict) -> float:
    """Raw Near Mint market price in USD. Falls back to any raw USD market."""

    fallback: float | None = None
    for variant in card.get("variants") or []:
        for price in variant.get("prices") or []:
            if price.get("currency") != "USD" or price.get("type") != "raw":
                continue
            market = price.get("market")
            if market is None:
                continue
            if price.get("condition") == "NM":
                return max(float(market), 0.0)
            if fallback is None:
                fallback = float(market)
    return max(fallback or 0.0, 0.0)


def front_image_url(card: dict) -> str:
    chosen = ""
    for image in card.get("images") or []:
        if image.get("type") not in (None, "front"):
            continue
        url = image.get("medium") or image.get("large") or image.get("small") or ""
        if not url:
            continue
        chosen = url
        if image.get("type") == "front":
            return url
    return chosen


def expansion_name(card: dict) -> str:
    expansion = card.get("expansion") or {}
    return expansion.get("name") or "Unknown Set"


def cards_from_search(payload: dict) -> list[dict]:
    data = payload.get("data")
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def cards_from_vision(payload: dict) -> list[dict]:
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    matches = data.get("matches") if isinstance(data, dict) else None
    if not isinstance(matches, list):
        return []
    ranked = sorted(matches, key=lambda match: match.get("score") or 0, reverse=True)
    return [match["card"] for match in ranked if isinstance(match.get("card"), dict)]


def lookup_from_cards(
    cards: list[dict],
    identity: CardIdentity,
    *,
    prefer_order: bool = False,
) -> ScrydexLookup:
    if prefer_order:
        chosen = cards[0]
        options = cards
    else:
        chosen, options = _choose_by_number(cards, collector_number(identity.card_number))

    matches = [_match_dict(card) for card in options] if len(options) > 1 else None
    return _lookup_from_card(chosen, identity, matches)


def cache_key(identity: CardIdentity) -> str:
    name = (identity.name or "").strip().lower()
    number = collector_number(identity.card_number) or ""
    language = (identity.language or "").strip().lower()
    return f"{name}|{number}|{language}"


async def search_named_cards(query: str) -> list[dict]:
    """Search Scrydex by card name and return match dicts for the app to show."""

    headers = scrydex_headers()
    if headers is None:
        raise RuntimeError(
            "Scrydex is not configured. Add SCRYDEX_API_KEY and SCRYDEX_TEAM_ID to the server environment."
        )

    safe = query.replace('"', "").strip()
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{SCRYDEX_API}/pokemon/v1/cards",
            headers=headers,
            params={"q": f'name:"{safe}"', "page_size": 12, "include": "prices"},
        )
    if response.status_code in {401, 403}:
        raise ScrydexAuthError(response.text)
    if response.status_code >= 400:
        raise RuntimeError(f"Scrydex search failed ({response.status_code}).")
    return [_match_dict(card) for card in cards_from_search(response.json()) if card.get("id")]


async def search_printings(name: str, client: httpx.AsyncClient) -> list[dict]:
    """Name search without a language filter, so other printings stay available."""

    headers = scrydex_headers()
    safe = name.replace('"', "").strip()
    if headers is None or not safe:
        return []

    response = await client.get(
        f"{SCRYDEX_API}/pokemon/v1/cards",
        headers=headers,
        params={"q": f'name:"{safe}"', "page_size": 24, "include": "prices"},
    )
    if response.status_code in {401, 403}:
        raise ScrydexAuthError(response.text)
    if response.status_code >= 400:
        raise httpx.HTTPStatusError(
            f"Scrydex search failed ({response.status_code}).",
            request=response.request,
            response=response,
        )
    return [_match_dict(card) for card in cards_from_search(response.json()) if card.get("id")]


async def lookup_card(
    identity: CardIdentity,
    crop_jpeg: bytes,
    client: httpx.AsyncClient,
) -> ScrydexLookup:
    headers = scrydex_headers()
    if headers is None:
        return ScrydexLookup(
            warning=(
                "Scrydex is not configured. Add SCRYDEX_API_KEY and "
                "SCRYDEX_TEAM_ID to the server environment."
            )
        )

    key = cache_key(identity)
    cached = await _read_cached(key)
    if cached is not None:
        cached_lookup = ScrydexLookup.from_payload(cached)
        if cached_lookup.scrydex_id and _same_collector_number(
            identity.card_number, cached_lookup.number
        ):
            return cached_lookup

    number = collector_number(identity.card_number)
    queries = [build_card_query(identity.name, number, identity.language, include_number=True)]
    if number:
        broader = build_card_query(
            identity.name, number, identity.language, include_number=False
        )
        if broader not in queries:
            queries.append(broader)

    last_warning = "No Scrydex card matched this crop."
    fallback_cards: list[dict] | None = None
    for query in queries:
        response = await client.get(
            f"{SCRYDEX_API}/pokemon/v1/cards",
            headers=headers,
            params={"q": query, "page_size": 10, "include": "prices"},
        )
        if response.status_code in {401, 403}:
            raise ScrydexAuthError(response.text)
        if response.status_code >= 400:
            last_warning = f"Scrydex search failed ({response.status_code})."
            continue
        cards = cards_from_search(response.json())
        if not cards:
            continue
        lookup = lookup_from_cards(cards, identity)
        if number and not _same_collector_number(identity.card_number, lookup.number):
            fallback_cards = cards
            continue
        if not number and lookup.matches:
            return ScrydexLookup(
                name=identity.name,
                language=identity.language,
                matches=lookup.matches,
                warning="Several printings matched this name.",
            )
        if lookup.scrydex_id:
            await _write_cached(key, lookup)
            return lookup
        fallback_cards = cards

    if fallback_cards:
        return ScrydexLookup(
            name=identity.name,
            number=identity.card_number,
            language=identity.language,
            matches=[_match_dict(card) for card in fallback_cards],
            warning="None of the name matches had the collector number read from the card.",
        )

    vision = await _identify_with_vision(client, headers, crop_jpeg, identity)
    if vision is not None:
        await _write_cached(key, vision)
        return vision

    return ScrydexLookup(warning=last_warning)


async def identify_photo(image_bytes: bytes) -> ScrydexLookup | None:
    """Identify a card from the photo when the Gemini read is unavailable."""

    headers = scrydex_headers()
    if headers is None:
        return None
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            return await _identify_with_vision(
                client,
                headers,
                image_bytes,
                CardIdentity(name="Unknown"),
            )
    except httpx.HTTPError:
        logger.warning("Scrydex Vision could not be reached")
        return None


async def _identify_with_vision(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    crop_jpeg: bytes,
    identity: CardIdentity,
) -> ScrydexLookup | None:
    response = await client.post(
        f"{SCRYDEX_API}/vision/v1/cards/identify",
        headers=headers,
        files={"image": ("card.jpg", crop_jpeg, "image/jpeg")},
        data={"games": "pokemon"},
    )
    if response.status_code in {401, 403}:
        raise ScrydexAuthError(response.text)
    if response.status_code >= 400:
        logger.warning("Scrydex Vision failed with status %s", response.status_code)
        return None

    cards = cards_from_vision(response.json())
    if not cards:
        return None
    return lookup_from_cards(cards, identity, prefer_order=True)


def _choose_by_number(cards: list[dict], number: str | None) -> tuple[dict, list[dict]]:
    if number:
        exact = [card for card in cards if _card_number(card) == number]
        if exact:
            return exact[0], exact if len(exact) > 1 else [exact[0]]
    return cards[0], cards


def _card_number(card: dict) -> str:
    printed = card.get("printed_number") or card.get("number") or ""
    return collector_number(str(printed)) or ""


def _lookup_from_card(
    card: dict,
    identity: CardIdentity,
    matches: list[dict] | None,
) -> ScrydexLookup:
    number = card.get("printed_number") or card.get("number") or identity.card_number
    return ScrydexLookup(
        set_name=expansion_name(card),
        pricing=near_mint_market_usd(card),
        image_url=front_image_url(card) or None,
        scrydex_id=card.get("id"),
        name=card.get("name") or identity.name,
        number=str(number) if number else identity.card_number,
        language=card.get("language") or identity.language,
        matches=matches,
    )


def _match_dict(card: dict) -> dict:
    number = card.get("printed_number") or card.get("number")
    return {
        "id": card.get("id") or "",
        "name": card.get("name") or "",
        "number": str(number) if number else None,
        "set_name": expansion_name(card),
        "pricing": near_mint_market_usd(card),
        "image_url": front_image_url(card),
        "language": card.get("language"),
    }


async def _read_cached(cache_key: str) -> dict | None:
    try:
        async with SessionLocal() as session:
            return await PostgresScrydexCacheRepository(session).get_fresh(cache_key)
    except Exception as exc:
        logger.warning("Scrydex cache read skipped: %s", exc.__class__.__name__)
        return None


async def _write_cached(cache_key: str, lookup: ScrydexLookup) -> None:
    if not lookup.scrydex_id:
        return
    try:
        async with SessionLocal() as session:
            await PostgresScrydexCacheRepository(session).upsert(
                cache_key, lookup.to_payload()
            )
    except Exception as exc:
        logger.warning("Scrydex cache write skipped: %s", exc.__class__.__name__)
