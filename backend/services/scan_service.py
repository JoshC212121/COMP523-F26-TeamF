"""Scan orchestration for the first appraisal vertical slice."""

from datetime import datetime, timezone
import asyncio
import logging
import os
from google import genai
from google.genai import types
from google.genai import errors
import json
from fastapi import HTTPException, status
from dotenv import load_dotenv

from ..models.card_model import CardIdentity
from ..models.card_search_model import CardPricingMatchModel
from ..models.scan_result_model import ScanResultModel
from .tcgcsv_service import get_all_card_info, get_card_info

logger = logging.getLogger(__name__)
GEMINI_SCAN_ATTEMPTS = 3


async def identify_card_from_image(image_bytes: bytes) -> ScanResultModel:
    """Analyze an uploaded image and return an appraisal payload."""

    load_dotenv()

    api_key = os.getenv("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key)

    response = None
    last_server_error: errors.ServerError | None = None
    for attempt in range(GEMINI_SCAN_ATTEMPTS):
        try:
            response = client.models.generate_content(
                model="gemini-3.1-flash-lite-preview",
                contents=[
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type="image/jpeg"
                    ),
                    "Identify the card in this image and return a json object with the following fields: name of the cardtranslated into English, card number, and language fully spelled out (ex: English, Japanese, etc). The name should not have a hyphen unless it is a ho-oh. The json object should be the only content in your response."],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=CardIdentity,
                    temperature=0.0,
                    thinking_config={
                        "thinking_budget": 0,
                        "include_thoughts": False
                    }
                )
            )
            break
        except errors.ServerError as exc:
            last_server_error = exc
            logger.warning(
                "Gemini scan failed (attempt %s/%s): %s",
                attempt + 1,
                GEMINI_SCAN_ATTEMPTS,
                exc,
            )
            if attempt + 1 < GEMINI_SCAN_ATTEMPTS:
                await asyncio.sleep(0.4)
    if response is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The scan service is temporarily down. Use search or try again later.",
        ) from last_server_error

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

    return ScanResultModel(
        processed_at=datetime.now(timezone.utc),
        card=card,
        pricing=pricing,
        image_url=image_url,
        set_name=console_name or data.get("set") or data.get("set_name"),
        matches=matched_cards,
    )