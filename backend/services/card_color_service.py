"""Sample a frame color from a card image hosted on a known catalog CDN."""

from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlsplit

import cv2
import httpx
import numpy as np

logger = logging.getLogger(__name__)

ALLOWED_HOST_SUFFIXES = (
    "tcgplayer.com",
    "pokemontcg.io",
    "scrydex.com",
    "placehold.co",
)
MAX_IMAGES = 40
MAX_BYTES = 6_000_000
_cache: dict[str, str | None] = {}


def allowed_image_url(url: str) -> bool:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or parsed.username or parsed.password or not host:
        return False
    return any(host == suffix or host.endswith(f".{suffix}") for suffix in ALLOWED_HOST_SUFFIXES)


def accent_hex(image: np.ndarray) -> str | None:
    """Average the saturated border of a BGR image and return a hex color."""

    if image.ndim != 3 or image.shape[0] < 2 or image.shape[1] < 2:
        return None
    small = cv2.resize(image, (24, 32), interpolation=cv2.INTER_AREA)
    height, width = small.shape[:2]
    edge = 0.14
    border: list[tuple[float, float, float]] = []
    vivid: list[tuple[float, float, float]] = []
    for y in range(height):
        for x in range(width):
            on_edge = (
                x < width * edge
                or x >= width * (1 - edge)
                or y < height * edge
                or y >= height * (1 - edge)
            )
            if not on_edge:
                continue
            blue, green, red = (float(channel) for channel in small[y, x][:3])
            pixel = (red, green, blue)
            border.append(pixel)
            if _is_vivid(red, green, blue):
                vivid.append(pixel)
    chosen = vivid if len(vivid) >= 8 else border
    if not chosen:
        return None
    red, green, blue = _lift(
        round(sum(pixel[0] for pixel in chosen) / len(chosen)),
        round(sum(pixel[1] for pixel in chosen) / len(chosen)),
        round(sum(pixel[2] for pixel in chosen) / len(chosen)),
    )
    return f"#{red:02x}{green:02x}{blue:02x}"


async def accents_for_images(urls: list[str]) -> dict[str, str | None]:
    unique = list(dict.fromkeys(url for url in urls if url))[:MAX_IMAGES]
    colors: dict[str, str | None] = {}
    pending: list[str] = []
    for url in unique:
        if url in _cache:
            colors[url] = _cache[url]
            continue
        if not allowed_image_url(url):
            colors[url] = None
            continue
        pending.append(url)
    if not pending:
        return colors

    semaphore = asyncio.Semaphore(6)
    async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
        fetched = await asyncio.gather(*(_limited(semaphore, client, url) for url in pending))
    for url, color in zip(pending, fetched, strict=True):
        colors[url] = color
    return colors


async def _limited(semaphore: asyncio.Semaphore, client: httpx.AsyncClient, url: str) -> str | None:
    async with semaphore:
        return await _accent_for_url(client, url)


async def _accent_for_url(client: httpx.AsyncClient, url: str) -> str | None:
    if url in _cache:
        return _cache[url]
    color: str | None = None
    try:
        response = await client.get(url)
        response.raise_for_status()
        if len(response.content) > MAX_BYTES:
            color = None
        else:
            decoded = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
            color = None if decoded is None else accent_hex(decoded)
    except Exception:
        logger.warning("Could not sample a color for a collection card image")
        color = None
    _cache[url] = color
    return color


def _is_vivid(red: float, green: float, blue: float) -> bool:
    peak = max(red, green, blue) / 255
    floor = min(red, green, blue) / 255
    lightness = (peak + floor) / 2
    saturation = 0 if peak == floor else (peak - floor) / (1 - abs(2 * lightness - 1))
    return saturation >= 0.28 and 0.12 < lightness < 0.9


def _lift(red: int, green: int, blue: int) -> tuple[int, int, int]:
    if _relative_luminance(red, green, blue) >= 0.08:
        return red, green, blue
    mix = 0.45
    return (
        round(red + (255 - red) * mix),
        round(green + (255 - green) * mix),
        round(blue + (255 - blue) * mix),
    )


def _channel(value: int) -> float:
    scaled = value / 255
    if scaled <= 0.04045:
        return scaled / 12.92
    return ((scaled + 0.055) / 1.055) ** 2.4


def _relative_luminance(red: int, green: int, blue: int) -> float:
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)
