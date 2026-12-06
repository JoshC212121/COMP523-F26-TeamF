"""Batch scan: detect cards, identify them in one Gemini call, price with Scrydex."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone

import cv2
import httpx
import numpy as np
from dotenv import load_dotenv
from fastapi import HTTPException, status
from google import genai
from google.genai import errors, types

from ..models.card_model import CardIdentity
from ..models.scan_result_model import (
    BatchCardOptionModel,
    BatchDetectedCardModel,
    BatchScanResultModel,
)
from .card_detect_service import detect_cards
from .scrydex_service import ScrydexAuthError, ScrydexLookup, lookup_card

logger = logging.getLogger(__name__)

GEMINI_BATCH_MODELS = (
    "gemini-flash-lite-latest",
    "gemini-3.5-flash",
)
UNIDENTIFIED_NAMES = {"", "unknown", "unknown card"}


def _batch_config(use_thinking: bool) -> types.GenerateContentConfig:
    settings = {
        "response_mime_type": "application/json",
        "response_schema": list[CardIdentity],
        "temperature": 0.0,
    }
    if use_thinking:
        settings["thinking_config"] = {
            "thinking_budget": 0,
            "include_thoughts": False,
        }
    return types.GenerateContentConfig(**settings)


async def identify_cards_from_image(image_bytes: bytes) -> BatchScanResultModel:
    photo = detect_cards(image_bytes)
    identities = await identify_crops([crop.jpeg for crop in photo.cards])

    warnings: list[str] = []
    if photo.fallback:
        warnings.append("No separate cards were found, so the whole photo was used.")
    if photo.truncated:
        warnings.append("Only the first 12 cards were priced.")

    detected: list[BatchDetectedCardModel] = []
    auth_failed = False
    async with httpx.AsyncClient(timeout=20.0) as client:
        for index, (crop, identity) in enumerate(zip(photo.cards, identities, strict=True)):
            if _is_unidentified(identity):
                lookup = ScrydexLookup(warning="This crop could not be identified.")
            elif auth_failed:
                lookup = ScrydexLookup(warning="Scrydex rejected the API key or team id.")
            else:
                try:
                    lookup = await lookup_card(identity, crop.jpeg, client)
                except ScrydexAuthError:
                    auth_failed = True
                    lookup = ScrydexLookup(
                        warning="Scrydex rejected the API key or team id."
                    )
                except httpx.HTTPError:
                    logger.warning("Scrydex request failed for card %s", index)
                    lookup = ScrydexLookup(warning="Scrydex could not be reached.")

            detected.append(_to_detected_card(index, list(crop.box), identity, lookup))

    return BatchScanResultModel(
        processed_at=datetime.now(timezone.utc),
        image_width=photo.width,
        image_height=photo.height,
        cards=detected,
        warnings=warnings,
    )


async def identify_single_crop(image_bytes: bytes) -> BatchDetectedCardModel:
    """Identify one user-adjusted crop without running card detection again."""

    image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not read that image.")

    height, width = image.shape[:2]
    resized = cv2.resize(image, (630, 880), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", resized, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError("Could not read that image.")
    jpeg = encoded.tobytes()
    identity = (await identify_crops([jpeg]))[0]

    async with httpx.AsyncClient(timeout=20.0) as client:
        if _is_unidentified(identity):
            lookup = ScrydexLookup(warning="This crop could not be identified.")
        else:
            try:
                lookup = await lookup_card(identity, jpeg, client)
            except ScrydexAuthError:
                lookup = ScrydexLookup(warning="Scrydex rejected the API key or team id.")
            except httpx.HTTPError:
                logger.warning("Scrydex request failed for an adjusted crop")
                lookup = ScrydexLookup(warning="Scrydex could not be reached.")

    return _to_detected_card(0, [0, 0, float(width), float(height)], identity, lookup)


async def identify_crops(crops: list[bytes]) -> list[CardIdentity]:
    return await asyncio.to_thread(_identify_sync, crops)


def _identify_sync(crops: list[bytes]) -> list[CardIdentity]:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The scan service is not configured.",
        )

    client = genai.Client(api_key=api_key)
    parts = [types.Part.from_bytes(data=crop, mime_type="image/jpeg") for crop in crops]
    prompt = (
        f"These are {len(crops)} separate Pokemon card images, in order. "
        "Return a JSON array with exactly one object per image, in the same order, "
        "with: name (translated to English; no hyphen unless the name is Ho-Oh), "
        "card_number (the printed collector number before the slash), "
        "and language spelled out."
    )
    response = None
    last_error: Exception | None = None
    for model in GEMINI_BATCH_MODELS:
        use_thinking = model != "gemini-flash-lite-latest"
        try:
            response = client.models.generate_content(
                model=model,
                contents=[*parts, prompt],
                config=_batch_config(use_thinking),
            )
            break
        except errors.ClientError as exc:
            last_error = exc
            if use_thinking and exc.code == 400:
                try:
                    response = client.models.generate_content(
                        model=model,
                        contents=[*parts, prompt],
                        config=_batch_config(False),
                    )
                    break
                except (errors.ClientError, errors.ServerError, httpx.TransportError) as retry_exc:
                    last_error = retry_exc
            logger.warning("Gemini batch model %s rejected the scan: %s", model, exc)
        except (errors.ServerError, httpx.TransportError) as exc:
            last_error = exc
            logger.warning("Gemini batch model %s failed: %s", model, exc)
    if response is None:
        detail = (
            "The scan service could not be reached. Try again in a moment."
            if isinstance(last_error, httpx.TransportError)
            else "The scan service is temporarily down. Use search or try again later."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        ) from last_error

    if not response.text:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The scan service returned an empty result.",
        )

    identities = _parse_identities(response.text, len(crops))
    while len(identities) < len(crops):
        identities.append(CardIdentity(name="Unknown"))
    return identities[: len(crops)]


def _parse_identities(text: str, count: int) -> list[CardIdentity]:
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The scan service returned an unreadable result.",
        ) from exc

    if isinstance(raw, dict):
        for key in ("cards", "items", "identities"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break
        else:
            raw = [raw]
    if not isinstance(raw, list):
        raw = [raw]

    identities: list[CardIdentity] = []
    for item in raw[:count]:
        if not isinstance(item, dict):
            identities.append(CardIdentity(name="Unknown"))
            continue
        raw_number = item.get("card_number") or item.get("card number")
        parsed_number = str(raw_number).split("/")[0].strip() if raw_number else None
        name = str(item.get("name") or "Unknown").strip() or "Unknown"
        identities.append(
            CardIdentity(
                name=name,
                card_number=parsed_number or None,
                language=item.get("language"),
            )
        )
    return identities


def _is_unidentified(identity: CardIdentity) -> bool:
    return identity.name.strip().lower() in UNIDENTIFIED_NAMES


def _to_detected_card(
    index: int,
    box: list[float],
    identity: CardIdentity,
    lookup: ScrydexLookup,
) -> BatchDetectedCardModel:
    matches = None
    if lookup.matches and len(lookup.matches) > 1:
        matches = [BatchCardOptionModel(**match) for match in lookup.matches]

    return BatchDetectedCardModel(
        index=index,
        box=box,
        card=CardIdentity(
            name=lookup.name or identity.name,
            card_number=lookup.number or identity.card_number,
            language=lookup.language or identity.language,
        ),
        set_name=lookup.set_name,
        pricing=lookup.pricing,
        image_url=lookup.image_url,
        scrydex_id=lookup.scrydex_id,
        warning=lookup.warning,
        matches=matches,
    )
