"""Scan orchestration for the first appraisal vertical slice."""

from datetime import datetime, timezone
import asyncio
import logging
import os
from google import genai
from google.genai import types
from google.genai import errors
import httpx
import json
from fastapi import HTTPException, status
from dotenv import load_dotenv

from ..models.card_model import CardIdentity
from ..models.card_search_model import CardPricingMatchModel
from ..models.scan_result_model import ScanResultModel
from .scrydex_service import (
    ScrydexAuthError,
    ScrydexLookup,
    collector_number,
    identify_photo,
    lookup_card,
)
from .tcgcsv_service import get_all_card_info, get_card_info

logger = logging.getLogger(__name__)
GEMINI_SCAN_ATTEMPTS = 1
GEMINI_SCAN_MODELS = (
    "gemini-flash-lite-latest",
    "gemini-3.5-flash",
)
CATALOG_PLACEHOLDER = "https://placehold.co/600x840?text=Card+Not+Found"


def _scan_config(use_thinking: bool) -> types.GenerateContentConfig:
    settings = {
        "response_mime_type": "application/json",
        "response_schema": CardIdentity,
        "temperature": 0.0,
    }
    if use_thinking:
        settings["thinking_config"] = {
            "thinking_budget": 0,
            "include_thoughts": False,
        }
    return types.GenerateContentConfig(**settings)


async def identify_card_from_image(image_bytes: bytes) -> ScanResultModel:
    """Analyze an uploaded image and return an appraisal payload."""

    load_dotenv()

    api_key = os.getenv("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key)

    response = None
    last_error: Exception | None = None
    for model in GEMINI_SCAN_MODELS:
        use_thinking = model != "gemini-flash-lite-latest"
        attempt = 0
        while attempt < GEMINI_SCAN_ATTEMPTS:
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=[
                        types.Part.from_bytes(
                            data=image_bytes,
                            mime_type="image/jpeg"
                        ),
                        "Identify the card in this image and return a json object with the following fields: name of the cardtranslated into English, card number, and language fully spelled out (ex: English, Japanese, etc). The name should not have a hyphen unless it is a ho-oh. The json object should be the only content in your response."],
                    config=_scan_config(use_thinking),
                )
                break
            except errors.ServerError as exc:
                last_error = exc
                logger.warning(
                    "Gemini scan failed on %s (attempt %s/%s): %s",
                    model,
                    attempt + 1,
                    GEMINI_SCAN_ATTEMPTS,
                    exc,
                )
                attempt += 1
                if attempt < GEMINI_SCAN_ATTEMPTS:
                    await asyncio.sleep(0.4)
            except errors.ClientError as exc:
                last_error = exc
                if use_thinking and exc.code == 400:
                    logger.warning(
                        "Gemini model %s rejected the thinking settings; retrying without them",
                        model,
                    )
                    use_thinking = False
                    continue
                logger.warning("Gemini model %s rejected the scan: %s", model, exc)
                break
        if response is not None:
            break
    if response is None:
        identified = await _identify_without_gemini(image_bytes)
        if identified is not None:
            return identified
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The scan service is temporarily down. Use search or try again later.",
        ) from last_error

    data = json.loads(response.text)
    raw_card_number = data.get("card_number") or data.get("card number")
    parsed_card_number = raw_card_number.split(
        "/")[0].strip() if raw_card_number else None

    card = CardIdentity(
        name=data.get("name", "Unknown Card"),
        card_number=parsed_card_number,
        language=data.get("language"),
    )
    pricing, console_name, image_url = await get_card_info(card)
    scrydex_options: list[dict] = []
    if _catalog_missed(pricing, console_name, image_url):
        scrydex = await _price_with_scrydex(card, image_bytes)
        if scrydex is not None and (scrydex.scrydex_id or scrydex.image_url) and _same_number(
            card.card_number, scrydex.number
        ):
            card = CardIdentity(
                name=scrydex.name or card.name,
                card_number=scrydex.number or card.card_number,
                language=scrydex.language or card.language,
            )
            pricing = scrydex.pricing
            console_name = scrydex.set_name or console_name
            image_url = scrydex.image_url or image_url
        if scrydex is not None and scrydex.matches:
            scrydex_options = scrydex.matches
    matches = await get_all_card_info(card)

    matched_cards = None
    if len(matches) > 1:
        matched_cards = [
            CardPricingMatchModel(
                id=match.id,
                console_name=match.console_name,
                product_name=match.product_name,
                loose_price=match.loose_price,
                tcg_id=match.tcg_id,
                image_url=match.image_url or "",
                refreshed_at=match.refreshed_at,
            )
            for match in matches
        ]
    elif len(scrydex_options) > 1:
        matched_cards = _pricing_matches(scrydex_options)

    return ScanResultModel(
        processed_at=datetime.now(timezone.utc),
        card=card,
        pricing=pricing,
        image_url=image_url,
        set_name=console_name or data.get("set") or data.get("set_name"),
        matches=matched_cards,
    )


def _same_number(requested: str | None, found: str | None) -> bool:
    wanted = collector_number(requested)
    if not wanted:
        return True
    return collector_number(found) == wanted


def _pricing_matches(options: list[dict]) -> list[CardPricingMatchModel]:
    refreshed_at = datetime.now(timezone.utc)
    priced = []
    for option in options:
        name = option.get("name") or "Card"
        number = option.get("number")
        product_name = f"{name} #{number}" if number else name
        priced.append(
            CardPricingMatchModel(
                id=str(option.get("id") or product_name),
                console_name=option.get("set_name") or "Unknown Set",
                product_name=product_name,
                loose_price=float(option.get("pricing") or 0),
                tcg_id=None,
                image_url=option.get("image_url") or "",
                refreshed_at=refreshed_at,
            )
        )
    return priced


def _catalog_missed(pricing: float, console_name: str | None, image_url: str | None) -> bool:
    return image_url == CATALOG_PLACEHOLDER or (
        pricing == 0 and not image_url and console_name in {None, "", "Unknown Set"}
    )


async def _identify_without_gemini(image_bytes: bytes) -> ScanResultModel | None:
    try:
        lookup = await identify_photo(image_bytes)
    except ScrydexAuthError:
        logger.warning("Scrydex rejected the API key or team id during a single-card scan")
        return None
    if lookup is None or not (lookup.scrydex_id or lookup.image_url):
        return None
    return ScanResultModel(
        processed_at=datetime.now(timezone.utc),
        card=CardIdentity(
            name=lookup.name or "Unknown Card",
            card_number=lookup.number,
            language=lookup.language,
        ),
        pricing=lookup.pricing,
        image_url=lookup.image_url,
        set_name=lookup.set_name,
    )


async def _price_with_scrydex(card: CardIdentity, image_bytes: bytes) -> ScrydexLookup | None:
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            return await lookup_card(card, image_bytes, client)
    except ScrydexAuthError:
        logger.warning("Scrydex rejected the API key or team id during a single-card scan")
    except httpx.HTTPError:
        logger.warning("Scrydex could not be reached during a single-card scan")
    return None