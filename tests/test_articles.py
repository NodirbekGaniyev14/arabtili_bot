"""K41: 📰 Maqolalar — kontent yaroqliligi va API (javob yashirin, server baholaydi, XP bir marta)."""

import re
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from db.models import Plan, XpLog
from services import articles
from tests.test_vocab_images import FORBIDDEN, _too_new

ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "webapp" / "public" / "audio"
HARAKA = re.compile("[ً-ْ]")
PUNCT = re.compile("[.,،؟!·:؛«»]")
BGS = {"sky", "sand", "mint", "rose", "violet", "sun", "night"}
# Daraja: (min, max) so'z — kichik maqola, daraja oshgan sari uzayadi
WORDS = {"A0": (8, 25), "A1": (18, 45), "A2": (28, 70), "B1": (45, 110), "B2": (70, 160)}


def _norm(w: str) -> str:
    return PUNCT.sub("", HARAKA.sub("", w)).replace("ٰ", "")


def _all():
    for lv in articles.LEVELS:
        for a in articles.load_level(lv):
            yield lv, a


def test_every_level_has_articles():
    for lv in articles.LEVELS:
        assert len(articles.load_level(lv)) >= 4, f"{lv}: kamida 4 ta maqola"
    ids = [a["id"] for _, a in _all()]
    assert len(ids) == len(set(ids)), "takroriy id"


@pytest.mark.parametrize("lv,a", list(_all()), ids=lambda v: v["id"] if isinstance(v, dict) else v)
def test_article_is_valid(lv, a):
    aid = a["id"]
    assert aid.startswith(lv.lower() + "-") and len(aid) <= 16
    assert a["title_uz"].strip() and re.search("[ء-ي]", a["title_ar"])
    # Muqova: faqat emoji (harf yo'q), eski telefonda ko'rinadigan, spirtli ichimlik emas
    assert a["cover"].strip() and not re.search("[A-Za-zء-ي0-9]", a["cover"])
    assert not any(_too_new(ch) for ch in a["cover"]), f"{aid}: yangi emoji"
    assert not any(ch in a["cover"] for ch in "".join(FORBIDDEN))
    assert a["bg"] in BGS
    assert a["audio"] == f"art/{aid}.mp3"
    assert a["text_ar"] == " ".join(s["ar"] for s in a["sentences"])

    words = sum(len(s["ar"].split()) for s in a["sentences"])
    lo, hi = WORDS[lv]
    assert lo <= words <= hi, f"{aid}: {words} so'z (mo'ljal {lo}–{hi})"
    for s in a["sentences"]:
        assert s["uz"].strip()
        assert not re.search("[A-Za-z«»]", s["ar"]), f"{aid}: arabcha gapda lotin/qo'shtirnoq: {s['ar']}"
        if lv in ("A0", "A1", "A2"):
            bare = [w for w in re.findall("[ء-ْ]+", s["ar"]) if len(w) > 1 and not HARAKA.search(w)]
            assert not bare, f"{aid}: harakatsiz so'z {bare}"

    tokens = {_norm(w) for s in a["sentences"] for w in s["ar"].split()}
    assert len(a["glossary"]) >= 5
    for g in a["glossary"]:
        assert _norm(g["w"]) in tokens, f"{aid}: lug'at so'zi matnda yo'q: {g['w']}"
        assert g["uz"].strip()

    assert len(a["questions"]) == 3
    for q in a["questions"]:
        assert len(q["options"]) == 3 and len(set(q["options"])) == 3
        assert q["a"] in q["options"]


def test_audio_exists():
    for _, a in _all():
        p = AUDIO_DIR / a["audio"]
        assert p.exists() and p.stat().st_size > 5000, f"{a['audio']} yo'q yoki kesilgan"


def test_public_hides_answers_and_grade():
    a = articles.get("a0-m1")
    pub = articles.public(a)
    assert all(set(q) == {"q_uz", "options"} for q in pub["questions"])
    assert "text_ar" not in pub and "voice" not in pub
    right = [q["a"] for q in a["questions"]]
    r = articles.grade(a, right)
    assert r["correct"] == 3 and all(x["ok"] for x in r["results"])
    r = articles.grade(a, ["xato"])  # kam javob — qolganlari bo'sh
    assert r["correct"] == 0 and r["total"] == 3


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
async def test_articles_api(client, session, make_user):
    c, state = client
    u = await make_user("Sinov")
    session.add(Plan(user_id=u.id, level="A1", target_level="A2", target_date="2027-01-01"))
    await session.flush()
    state["user"] = u

    lst = (await c.get("/api/v2/articles")).json()
    assert lst["level"] == "A1"
    assert [l["level"] for l in lst["levels"]] == list(articles.LEVELS)
    first = lst["levels"][1]["articles"][0]
    assert first["done"] is False and first["cover"] and "questions" not in first

    art = (await c.get(f"/api/v2/articles/{first['id']}")).json()
    assert art["sentences"] and art["audio"]
    assert all("a" not in q for q in art["questions"]), "to'g'ri javob mijozga berilmaydi"
    assert (await c.get("/api/v2/articles/zz-m9")).status_code == 404

    right = [q["a"] for q in articles.get(first["id"])["questions"]]
    r = (await c.post(f"/api/v2/articles/{first['id']}/check", json={"answers": right})).json()
    assert r["correct"] == 3 and r["xp"] == 3 * articles.XP_PER_CORRECT
    # Qayta topshirish — XP yo'q (maqola uchun bir marta)
    r2 = (await c.post(f"/api/v2/articles/{first['id']}/check", json={"answers": right})).json()
    assert r2["correct"] == 3 and r2["xp"] == 0
    total = (
        await session.execute(select(func.sum(XpLog.amount)).where(XpLog.user_id == u.id))
    ).scalar_one()
    assert total == 3 * articles.XP_PER_CORRECT

    lst = (await c.get("/api/v2/articles")).json()
    assert lst["levels"][1]["articles"][0]["done"] is True

    # Hammasi xato — XP 0, «o'qildi» belgilanmaydi
    other = lst["levels"][1]["articles"][1]["id"]
    r3 = (await c.post(f"/api/v2/articles/{other}/check", json={"answers": ["x", "y", "z"]})).json()
    assert r3["correct"] == 0 and r3["xp"] == 0
    assert (await c.post(f"/api/v2/articles/{other}/check", json={"answers": ["x"] * 11})).status_code == 422
