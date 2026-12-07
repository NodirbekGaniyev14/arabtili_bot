"""K37 audit (2026-12-07): rasm «bombasi», TTS navbati/kesh, kunlik limitlar, sertifikat ID."""

import io
import os
import re
import struct
import time
import zlib
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import func, select


def _png_header_only(width: int, height: int) -> bytes:
    """Bir necha baytlik «bomba»: IHDR ulkan o'lcham aytadi, piksel ma'lumoti yo'q (Pillow sarlavhadan o'qiydi)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)  # 8 bit, kulrang
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"")) + chunk(b"IEND", b"")


def _jpeg(width: int, height: int) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("L", (width, height), 230).save(buf, format="JPEG", quality=70)
    return buf.getvalue()


# ── 1. Rasm bombasi ──


def test_pixel_bomb_rejected_before_decoding():
    """12000×12000 PNG ilgari to'liq ochilib 724 MB xotira yerdi — endi sarlavhadan rad etiladi."""
    from services import writing

    bomb = _png_header_only(12000, 12000)
    assert len(bomb) < 100
    t = time.monotonic()
    with pytest.raises(writing.ImageTooLarge):
        writing.prepare_image(bomb)
    assert time.monotonic() - t < 1
    assert issubclass(writing.ImageTooLarge, ValueError), "eski `except ValueError` lar ham ushlaydi"


def test_big_jpeg_opens_downscaled(monkeypatch):
    """JPEG dekoderda kichrayib ochiladi (draft) — piksel chegarasidan katta telefon surati ham o'tadi."""
    from services import writing

    monkeypatch.setattr(writing, "MAX_SOURCE_PIXELS", 3_000_000)
    data = _jpeg(4000, 3000)  # 12 MP > 3 MP chegara
    out, mime = writing.prepare_image(data)
    assert mime == "image/jpeg"
    from PIL import Image

    assert max(Image.open(io.BytesIO(out)).size) <= writing.MAX_IMAGE_SIDE
    # PNG da draft yo'q — o'sha o'lcham rad etiladi
    buf = io.BytesIO()
    Image.new("L", (4000, 3000), 255).save(buf, format="PNG")
    with pytest.raises(writing.ImageTooLarge):
        writing.prepare_image(buf.getvalue())


@pytest.mark.asyncio
async def test_prepare_image_async_runs_in_thread():
    from services import writing

    out, mime = await writing.prepare_image_async(_jpeg(800, 600))
    assert mime == "image/jpeg" and out[:2] == b"\xff\xd8"


@pytest.fixture
def client(session, monkeypatch):
    from api import routes, v2
    from db.session import get_session
    from main import app
    from services.telegram_auth import get_current_user

    for store in (v2._lesson_ai_used, v2._stt_used, v2._say_used, routes._client_errors, routes._onboarding_ai):
        store.clear()

    async def _session():
        yield session

    state = {"user": None}
    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_current_user] = lambda: state["user"]
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
    try:
        yield c, state
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_photo_endpoints_reject_bomb(client, make_user, monkeypatch):
    from api import v2
    from services import tutor

    c, state = client
    state["user"] = await make_user()
    called = []

    async def never(*a, **k):  # AI ga hech narsa ketmasligi kerak
        called.append(1)
        raise AssertionError("AI chaqirilmasligi kerak")

    monkeypatch.setattr(tutor, "_call", never)
    bomb = _png_header_only(12000, 12000)
    r = await c.post("/api/v2/eval/writing-photo", data={"lesson_id": "a0-04"}, files={"file": ("b.png", bomb, "image/png")})
    assert r.status_code == 413 and "juda katta" in r.json()["detail"]
    assert v2._lesson_ai_used[state["user"].id][1] == 1, "rad etilgan surat ham kunlik limitga kiradi"
    r = await c.post("/api/v2/tutor/writing/check", files={"file": ("b.png", bomb, "image/png")})
    assert r.status_code == 413
    assert not called


# ── 2. TTS: /tutor/say limiti, navbat, kesh tozalash ──


@pytest.mark.asyncio
async def test_tutor_say_daily_cap_and_backlog(client, make_user, monkeypatch, tmp_path):
    from api import v2
    from services import tts

    c, state = client
    state["user"] = await make_user()
    monkeypatch.setattr(tts, "cache_dir", lambda: tmp_path)
    monkeypatch.setattr(v2, "SAY_DAILY_CAP", 2)
    scheduled = []
    monkeypatch.setattr(tts, "schedule", lambda text, level: scheduled.append(text) or tts.key_for(text, level))

    r1 = await c.post("/api/v2/tutor/say", json={"text": "مرحبا ١"})
    assert r1.status_code == 200
    assert (await c.post("/api/v2/tutor/say", json={"text": "مرحبا ٢"})).status_code == 200
    r = await c.post("/api/v2/tutor/say", json={"text": "مرحبا ٣"})
    assert r.status_code == 429 and "limiti" in r.json()["detail"]
    # Keshdagi (avval yaratilgan) ovoz limitga kirmaydi
    key = r1.json()["audio_url"].rsplit("/", 1)[1].removesuffix(".mp3")
    (tmp_path / f"{key}.mp3").write_bytes(b"ID3")
    r = await c.post("/api/v2/tutor/say", json={"text": "مرحبا ١"})
    assert r.status_code == 200 and key in r.json()["audio_url"]
    # Navbat band — yangi matn kutadi (ustoz javoblari birinchi)
    v2._say_used.clear()
    monkeypatch.setattr(tts, "backlog", lambda: v2.SAY_BACKLOG)
    r = await c.post("/api/v2/tutor/say", json={"text": "مرحبا ٤"})
    assert r.status_code == 503


@pytest.mark.asyncio
async def test_tts_schedule_backlog_cap_and_touch(monkeypatch, tmp_path):
    from services import tts

    monkeypatch.setattr(tts, "cache_dir", lambda: tmp_path)
    # Keshdagi fayl — «ishlatildi» (mtime yangilanadi), sintez yo'q
    key = tts.key_for("سلام", "A1")
    f = tmp_path / f"{key}.mp3"
    f.write_bytes(b"ID3")
    old = time.time() - 40 * 86400
    os.utime(f, (old, old))
    assert tts.schedule("سلام", "A1") == key
    assert f.stat().st_mtime > time.time() - 60
    # Navbat to'la — yangi sintez boshlanmaydi
    monkeypatch.setattr(tts, "_PENDING", {str(i): None for i in range(tts.MAX_PENDING)})
    assert tts.schedule("جديد", "A1") == ""


def test_tts_prune_removes_only_stale_audio(monkeypatch, tmp_path):
    from services import tts

    monkeypatch.setattr(tts, "cache_dir", lambda: tmp_path)
    now = time.time()
    files = {"old.mp3": 40, "fresh.mp3": 2, "stale.part": 2, "new.part": 0, "notes.txt": 400}
    for name, days in files.items():
        p = tmp_path / name
        p.write_bytes(b"x" * 10)
        t = now - days * 86400 - 60
        os.utime(p, (t, t))
    removed, freed = tts.prune(keep_days=30, now=now)
    assert removed == 2 and freed == 20
    assert sorted(p.name for p in tmp_path.iterdir()) == ["fresh.mp3", "new.part", "notes.txt"]


@pytest.mark.asyncio
async def test_backup_runs_daily_cleanup(session, tmp_path, monkeypatch):
    from datetime import datetime

    from services import backup

    calls = []

    async def fake_cleanup():
        calls.append(1)

    async def fake_run(session, bot, now):
        return None

    monkeypatch.setattr(backup, "daily_cleanup", fake_cleanup)
    monkeypatch.setattr(backup, "run", fake_run)
    at = datetime(2026, 9, 21, 22, 10)  # 03:10 Toshkent
    assert await backup.process(session, None, at) is True
    assert await backup.process(session, None, at + timedelta(hours=2)) is False
    assert calls == [1], "kuniga bir marta"


# ── 3. STT: bepul va VIP limiti ──


@pytest.mark.asyncio
async def test_stt_cap_depends_on_vip(make_user, monkeypatch):
    from fastapi import HTTPException

    from api import v2
    from db.models import utcnow

    v2._stt_used.clear()
    monkeypatch.setattr(v2, "STT_FREE_DAILY_CAP", 2)
    monkeypatch.setattr(v2, "STT_DAILY_CAP", 4)
    free = await make_user("Bepul")
    vip = await make_user("VIP", vip_until=utcnow() + timedelta(days=5))
    for _ in range(2):
        v2._stt_quota(free)
    with pytest.raises(HTTPException) as e:
        v2._stt_quota(free)
    assert e.value.status_code == 429
    for _ in range(4):
        v2._stt_quota(vip)
    with pytest.raises(HTTPException):
        v2._stt_quota(vip)


# ── 4. client-error va onboarding AI limiti ──


@pytest.mark.asyncio
async def test_client_error_daily_cap(client, make_user, session, monkeypatch):
    from api import routes
    from db.models import ClientError

    c, state = client
    state["user"] = await make_user()
    monkeypatch.setattr(routes, "CLIENT_ERROR_DAILY_CAP", 3)
    results = [(await c.post("/api/client-error", json={"message": f"xato {i}", "context": "t"})).json() for i in range(5)]
    assert [r["ok"] for r in results] == [True, True, True, False, False]
    assert results[-1].get("limited") is True
    n = (await session.execute(select(func.count()).select_from(ClientError))).scalar_one()
    assert n == 3


@pytest.mark.asyncio
async def test_onboarding_ai_daily_cap(client, make_user, monkeypatch):
    from api import routes
    from services import ai

    c, state = client
    state["user"] = await make_user()
    monkeypatch.setattr(routes, "ONBOARDING_AI_DAILY_CAP", 2)
    seen = []

    async def fake_generate(answers, test, use_ai=True):
        seen.append(use_ai)
        return ai._fallback_plan(answers, test), use_ai, {}

    monkeypatch.setattr(routes, "generate_plan", fake_generate)
    body = {
        "name": "Ali", "goal": "umra", "self_level": "zero", "target": "A1", "duration": "3m",
        "focus": ["speaking"], "daily_minutes": 10, "test": {},
    }
    for _ in range(3):
        r = await c.post("/api/onboarding", json=body)
        assert r.status_code == 200, r.text
        assert (await c.post("/api/settings/reset-plan")).status_code == 200
    assert seen == [True, True, False], "limitdan keyin reja AI'siz tuziladi"


# ── 5. Sertifikat ID ──


def test_certificate_id_uses_secure_random(monkeypatch):
    import random

    from services import certificate

    ids = {certificate.new_cert_id("A1") for _ in range(50)}
    assert all(re.fullmatch(r"ARB-A1-[A-Z0-9]{6}", i) for i in ids) and len(ids) == 50
    # `random` urug'i ID ni belgilamaydi (oldindan taxmin qilib bo'lmaydi)
    random.seed(1)
    a = certificate.new_cert_id("B1")
    random.seed(1)
    b = certificate.new_cert_id("B1")
    assert a != b
