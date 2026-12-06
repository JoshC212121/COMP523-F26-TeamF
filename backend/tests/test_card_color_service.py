from __future__ import annotations

import cv2
import numpy as np
import pytest

from backend.services import card_color_service
from backend.services.card_color_service import accent_hex, accents_for_images, allowed_image_url


def setup_function() -> None:
    card_color_service._cache.clear()


def test_allowed_image_url_accepts_catalog_hosts_only() -> None:
    assert allowed_image_url("https://tcgplayer-cdn.tcgplayer.com/product/1.jpg")
    assert allowed_image_url("https://images.pokemontcg.io/base1/4.png")
    assert not allowed_image_url("http://tcgplayer-cdn.tcgplayer.com/product/1.jpg")
    assert not allowed_image_url("https://127.0.0.1/secret")
    assert not allowed_image_url("https://evil.tcgplayer.com.attacker.test/1.jpg")
    assert not allowed_image_url("https://user:pass@images.pokemontcg.io/base1/4.png")


def test_accent_hex_uses_the_saturated_border() -> None:
    image = np.full((32, 24, 3), (255, 255, 255), dtype=np.uint8)
    image[:5, :] = (40, 30, 220)
    image[-5:, :] = (40, 30, 220)
    image[:, :4] = (40, 30, 220)
    image[:, -4:] = (40, 30, 220)

    assert accent_hex(image) == "#dc1e28"


def test_accent_hex_lifts_a_near_black_border() -> None:
    image = np.full((32, 24, 3), (12, 8, 8), dtype=np.uint8)

    assert accent_hex(image) == "#777779"


@pytest.mark.asyncio
async def test_accents_for_images_skips_urls_outside_the_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_client(*args, **kwargs):
        raise AssertionError("disallowed image URLs must not be fetched")

    monkeypatch.setattr(card_color_service.httpx, "AsyncClient", fail_client)

    colors = await accents_for_images(["http://127.0.0.1/secret", ""])

    assert colors == {"http://127.0.0.1/secret": None}


@pytest.mark.asyncio
async def test_accents_for_images_samples_and_caches_an_allowed_image(monkeypatch: pytest.MonkeyPatch) -> None:
    image = np.full((32, 24, 3), (40, 30, 220), dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    calls = {"count": 0}

    class FakeResponse:
        content = encoded.tobytes()

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url: str):
            calls["count"] += 1
            assert url == "https://images.pokemontcg.io/base1/4.png"
            return FakeResponse()

    monkeypatch.setattr(card_color_service.httpx, "AsyncClient", lambda **kwargs: FakeClient())

    url = "https://images.pokemontcg.io/base1/4.png"
    first = await accents_for_images([url, url])
    second = await accents_for_images([url])

    assert first == {url: "#dc1e28"}
    assert second == {url: "#dc1e28"}
    assert calls["count"] == 1
