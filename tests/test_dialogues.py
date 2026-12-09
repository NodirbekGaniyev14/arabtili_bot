"""K40: darsdagi 🎧 TINGLASH dialoglari (content/dialogues/*.json).

Ilgari A1–B1 darslaridagi «tinglash» bitta so'z edi. Dialog: ikki kishi (erkak/ayol ovozi),
har qatorning o'z mp3 si, 2–3 ta tushunish savoli. Bu testlar kontent yaroqliligini va dars
API'si dialogni qaytarishini tekshiradi.
"""

import json
import re
from pathlib import Path

import httpx
import pytest

from db.models import Plan
from services import dialogues
from services.curriculum import load_curriculum

ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "webapp" / "public" / "audio"
FILES = sorted((ROOT / "content" / "dialogues").glob("*.json"))
HARAKA = re.compile("[ً-ْ]")
ARABIC_LETTER = re.compile("[ء-ي]")

# Daraja: (min qator, max qator)
LINES = {"A0": (3, 6), "A1": (4, 8), "A2": (5, 9), "B1": (6, 10), "B2": (6, 12)}


def _all():
    for f in FILES:
        data = json.loads(f.read_text(encoding="utf-8"))
        for lid, d in data["dialogues"].items():
            yield data["level"], lid, d


def test_files_exist():
    assert FILES, "content/dialogues/*.json yo'q"
    assert any(f.stem == "a1" for f in FILES)


@pytest.mark.parametrize("f", FILES, ids=lambda f: f.stem)
def test_level_covers_every_lesson(f):
    """Dialog fayli bor daraja — shu darajaning yozilgan HAMMA darsida dialog bo'lsin (yarim daraja emas)."""
    level = f.stem
    in_level = {lid for lid, m in load_curriculum().items() if m["level"] == level.upper()}
    written = {p.stem for p in (ROOT / "content" / "modules" / level).glob("*.json")}
    missing = sorted((in_level & written) - set(dialogues.load_level(level)))
    assert not missing, f"dialogsiz {level.upper()} darslari: {missing}"


@pytest.mark.parametrize("level,lid,d", list(_all()), ids=lambda v: v if isinstance(v, str) else "")
def test_dialogue_is_valid(level, lid, d):
    meta = load_curriculum().get(lid)
    assert meta and meta["level"] == level, f"{lid}: curriculum'da yo'q yoki darajasi boshqa"
    assert d["names"].keys() == {"m", "f"} and all(n.strip() for n in d["names"].values())
    assert d["scene_uz"].strip()

    lines = d["lines"]
    lo, hi = LINES[level]
    assert lo <= len(lines) <= hi, f"{lid}: {len(lines)} qator (mo'ljal {lo}–{hi})"
    assert {ln["voice"] for ln in lines} == {"m", "f"}, f"{lid}: ikki kishi gapirishi kerak"
    for i, ln in enumerate(lines, 1):
        assert ln["audio"] == f"dlg/{lid}-{i}.mp3", f"{lid}#{i}: audio nomi"
        assert ARABIC_LETTER.search(ln["ar"]), f"{lid}#{i}: arabcha emas"
        assert ln["uz"].strip(), f"{lid}#{i}: tarjima yo'q"
        assert not re.search("[A-Za-z«»]", ln["ar"]), f"{lid}#{i}: arabcha qatorda lotin/qo'shtirnoq"
        if level in ("A0", "A1", "A2"):
            # boshlovchilar uchun to'liq harakat: har arabcha so'zda kamida bitta harakat
            bare = [w for w in re.findall("[ء-ْ]+", ln["ar"]) if len(w) > 1 and not HARAKA.search(w)]
            assert not bare, f"{lid}#{i}: harakatsiz so'z {bare}"

    qs = d["questions"]
    assert 2 <= len(qs) <= 4, f"{lid}: savollar {len(qs)}"
    for q in qs:
        assert q["q_uz"].strip()
        assert len(q["options"]) == 3 and len(set(q["options"])) == 3, f"{lid}: variantlar {q['options']}"
        assert q["a"] in q["options"], f"{lid}: to'g'ri javob variantlarda yo'q"


def test_audio_files_exist_and_voiced():
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("build_audio", ROOT / "content" / "build_audio.py")
    ba = importlib.util.module_from_spec(spec)
    sys.modules["build_audio"] = ba
    spec.loader.exec_module(ba)
    voices = ba.line_voices()
    for _level, _lid, d in _all():
        for ln in d["lines"]:
            p = AUDIO_DIR / ln["audio"]
            assert p.exists() and p.stat().st_size >= ba.MIN_BYTES, f"{ln['audio']} yo'q yoki kesilgan"
            assert voices[ln["audio"]] == ln["voice"]
    # dialog qatori o'z ovozida va takrorsiz aytiladi; oddiy so'z avvalgidek
    f_line = next(ln for _l, _i, d in _all() for ln in d["lines"] if ln["voice"] == "f")
    voice, spoken, rate = ba.plan_for(f_line["audio"], f_line["ar"])
    assert (voice, spoken, rate) == (ba.VOICES["f"], ba.spoken(f_line["ar"]), ba.RATE)
    assert ba.plan_for("x.mp3", "بَ")[0] == ba.VOICE


def test_for_lesson():
    d = dialogues.for_lesson("a1-01")
    assert d and d["lines"][0]["audio"] == "dlg/a1-01-1.mp3"
    assert dialogues.for_lesson("zz-01") is None


@pytest.fixture
def client(session):
    from db.session import get_session
    from main import app
    from services.telegram_auth import get_current_user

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
async def test_lesson_api_returns_dialogue(client, session, make_user):
    c, state = client
    u = await make_user("Sinov")
    session.add(Plan(user_id=u.id, level="A1", target_level="A2", target_date="2027-01-01"))
    await session.flush()
    state["user"] = u
    lesson = (await c.get("/api/v2/lessons/a1-05?v=2")).json()
    dlg = lesson["skills"]["listening"]["dialogue"]
    assert dlg["names"] and len(dlg["lines"]) >= 4
    assert lesson["skills"]["listening"]["audio"], "eski maydonlar saqlanadi (eski mijoz uchun)"
