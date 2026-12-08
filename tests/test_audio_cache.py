"""K39: talaffuz fayllari keshi — versiyali manzil uzoq keshlanadi, versiyasiz har safar tekshiriladi.

Ilgari /audio/ javobida Cache-Control yo'q edi: telefon qayta yaratilgan «fataha» o'rniga eski «fatah» ni chalardi.
"""

import httpx
import pytest


@pytest.mark.asyncio
async def test_audio_cache_headers():
    from main import WEBAPP_DIST, app

    if not (WEBAPP_DIST / "audio" / "a0" / "fataha.mp3").exists():
        pytest.skip("webapp/dist yo'q")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/audio/a0/fataha.mp3?v=abc123")
        assert r.status_code == 200 and "max-age=2592000" in r.headers["cache-control"]
        r = await c.get("/audio/a0/fataha.mp3")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
        r = await c.get("/")
        assert "no-cache" in r.headers["cache-control"], "index.html hech qachon keshlanmaydi"
