"""K43: 🎁 «Mening 2026 yilim» — yillik hisobot raqamlari, Toshkent chegarasi, foiz, ulashish rasmi."""

from datetime import date, datetime

import httpx
import pytest

from db.models import Battle, DailySpeaking, Plan, Progress, UserWord, XpLog
from services import year_review


def test_longest_run():
    d = lambda m, x: date(2026, m, x)  # noqa: E731
    assert year_review.longest_run(set()) == 0
    assert year_review.longest_run({d(1, 1), d(1, 2), d(1, 3), d(1, 5), d(1, 6)}) == 3
    assert year_review.longest_run({d(2, 28), d(3, 1)}) == 2


def test_window():
    assert not year_review.is_open(date(2026, 12, 10))
    assert year_review.is_open(date(2026, 12, 11)) and year_review.is_open(date(2027, 1, 31))
    assert not year_review.is_open(date(2027, 2, 1))


async def _xp(session, uid, when: datetime, amount=10, source="lesson:x"):
    session.add(XpLog(user_id=uid, amount=amount, source=source, created_at=when))


@pytest.mark.asyncio
async def test_compute(session, make_user):
    u = await make_user("Malika")
    # Toshkent: 2025-12-31 20:00 UTC = 2026-01-01 01:00 → 2026 ga kiradi (tun — «boyo'g'li» soati)
    await _xp(session, u.id, datetime(2025, 12, 31, 20, 0), 5)
    # 2026-12-31 19:30 UTC = 2027-01-01 00:30 → kirmaydi
    await _xp(session, u.id, datetime(2026, 12, 31, 19, 30), 999)
    # Mart: 3 kun ketma-ket (ertalab 04:00 UTC = 09:00 Toshkent)
    for day in (10, 11, 12):
        await _xp(session, u.id, datetime(2026, 3, day, 4, 0), 100)
    await _xp(session, u.id, datetime(2026, 5, 2, 4, 0), 50, source="article:a1-m2")
    session.add_all([
        Progress(user_id=u.id, lesson_id="greetings-01", correct=5, total=5, xp_earned=10, passed=1,
                 completed_at=datetime(2026, 3, 10, 4)),
        Progress(user_id=u.id, lesson_id="a1-05", correct=5, total=5, xp_earned=10, passed=1,
                 completed_at=datetime(2026, 3, 11, 4)),
        Progress(user_id=u.id, lesson_id="a1-06", correct=1, total=5, xp_earned=0, passed=0,
                 completed_at=datetime(2026, 3, 12, 4)),
        Plan(user_id=u.id, level="A2", target_level="B1", target_date="2027-01-01"),
        UserWord(user_id=u.id, ar="كِتَاب", uz="kitob · ism", card_type="word", due_date="2026-03-10",
                 lapses=4, reps=3, created_at=datetime(2026, 3, 10)),
        UserWord(user_id=u.id, ar="قَلَم", uz="qalam", card_type="word", due_date="2026-03-10",
                 lapses=6, reps=0, created_at=datetime(2026, 3, 10)),
        UserWord(user_id=u.id, ar="ب", uz="bo", card_type="root", due_date="2026-03-10", created_at=datetime(2026, 3, 10)),
        # alifbo kartasi ko'p adashilgan bo'lsa ham «eng qaysar so'z» — haqiqiy so'z
        UserWord(user_id=u.id, ar="ثَ", uz="so", card_type="word", due_date="2026-03-10",
                 lapses=9, reps=2, created_at=datetime(2026, 3, 10)),
        Battle(level="A1", p1_id=u.id, p2_id=None, winner=1, status="done", created_at=datetime(2026, 4, 1)),
        Battle(level="A1", p1_id=u.id, p2_id=None, winner=2, status="done", created_at=datetime(2026, 4, 2)),
        DailySpeaking(user_id=u.id, day="2026-04-03", question_id="q1", level="A1", score=80,
                      created_at=datetime(2026, 4, 3)),
    ])
    await session.commit()

    d = await year_review.compute(session, u, 2026)
    assert not d["empty"]
    assert d["total_xp"] == 5 + 300 + 50, "2027 ga o'tgan yozuv kirmaydi"
    assert d["active_days"] == 5 and d["first_day"] == "2026-01-01"
    assert d["longest_streak"] == 3
    assert d["best_month"] == {"name": "Mart", "xp": 300}
    assert d["lessons"] == 2, "o'tilmagan dars sanalmaydi"
    assert d["levels"] == ["A0", "A1"] and d["level_from"] == "A0" and d["level_now"] == "A2"
    assert d["words"] == 3, "faqat so'z/ibora kartalari"
    assert d["hardest"]["ar"] == "كِتَاب" and d["hardest"]["beaten"] and d["hardest"]["uz"] == "kitob"
    assert d["skills"]["read"] == 1 and d["skills"]["speak"] == 1
    assert d["battles"] == 2 and d["wins"] == 1
    assert d["persona"]["key"] == "morning"
    assert d["top_pct"] is None, "o'quvchilar kam — foiz ko'rsatilmaydi"


@pytest.mark.asyncio
async def test_percentile_and_empty(session, make_user):
    users = [await make_user(f"U{i}") for i in range(10)]
    for i, u in enumerate(users):
        await _xp(session, u.id, datetime(2026, 6, 1, 6), 10 * (i + 1))
    await session.commit()
    top = await year_review.compute(session, users[-1], 2026)
    assert top["top_pct"] == 10
    low = await year_review.compute(session, users[0], 2026)
    assert low["top_pct"] == 100
    fresh = await make_user("Yangi")
    e = await year_review.compute(session, fresh, 2026)
    assert e["empty"] and e["active_days"] == 0 and e["hardest"] is None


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
async def test_api(client, session, make_user, tmp_path, monkeypatch):
    from api import year as year_api
    from services import share_card

    monkeypatch.setattr(share_card, "SHARE_DIR", tmp_path)
    monkeypatch.setattr(year_api, "_today", lambda: date(2026, 12, 20))
    c, state = client
    state["user"] = u = await make_user("Sardor")
    await _xp(session, u.id, datetime(2026, 7, 1, 12), 40)
    await session.commit()

    d = (await c.get("/api/v2/year")).json()
    assert d["open"] is True and d["total_xp"] == 40 and d["name"] == "Sardor"

    r = (await c.post("/api/v2/year/share", json={"send": False})).json()
    assert r["path"].startswith("/api/share/year_") and "40 XP" in r["caption"]
    f = tmp_path / r["path"].rsplit("/", 1)[1]
    assert f.exists() and f.stat().st_size > 20_000
    # Ikkinchi marta — eski rasm o'chadi (foydalanuvchida bittasi qoladi)
    r2 = (await c.post("/api/v2/year/share", json={"send": False})).json()
    assert len(list(tmp_path.glob(f"year_{u.id}_*.png"))) == 1 and r2["path"] != r["path"]
    png = await c.get(r2["path"])
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"

    state["user"] = await make_user("Bosh")
    assert (await c.post("/api/v2/year/share", json={"send": False})).status_code == 404


@pytest.mark.asyncio
async def test_pending_and_opened(client, session, make_user, monkeypatch):
    from api import year as year_api

    c, state = client
    state["user"] = u = await make_user("Ochuvchi")
    assert not await year_review.pending(session, u, date(2026, 12, 20)), "XP yo'q — o'zi ochilmaydi"
    await _xp(session, u.id, datetime(2026, 8, 1, 12), 30)
    await session.commit()
    assert not await year_review.pending(session, u, date(2026, 12, 1)), "oyna hali ochilmagan"
    assert await year_review.pending(session, u, date(2026, 12, 20))
    monkeypatch.setattr(year_api, "_today", lambda: date(2026, 12, 20))
    assert (await c.get("/api/v2/year")).status_code == 200
    assert not await year_review.pending(session, u, date(2026, 12, 20)), "ochildi — qayta o'zi ochilmaydi"


class _Bot:
    def __init__(self, blocked: set[int]):
        self.blocked, self.sent = blocked, []

    async def send_message(self, chat_id, text, **kw):
        if chat_id in self.blocked:
            raise RuntimeError("Forbidden: bot was blocked by the user")
        self.sent.append((chat_id, text))


@pytest.mark.asyncio
async def test_broadcast_once_and_respects_settings(session, make_user, monkeypatch):
    from services import winback

    monkeypatch.setattr(winback, "_kb", lambda rows: None)  # webapp URL yo'q — tugmasiz
    ok = await make_user("<b>Ali</b>")
    blk = await make_user("Vali")
    off = await make_user("Soli")
    off.notify_off = "news"
    opened = await make_user("Gani")
    lazy = await make_user("Yo'q")  # bu yil XP yo'q
    for u in (ok, blk, off, opened):
        await _xp(session, u.id, datetime(2026, 9, 1, 12), 25)
    await session.commit()
    await year_review.mark(session, opened.id, "opened_at")

    ids = {u.id for u in await year_review.audience(session)}
    assert ok.id in ids and blk.id in ids
    assert off.id not in ids and opened.id not in ids and lazy.id not in ids

    bot = _Bot(blocked={blk.tg_id})
    res = await year_review.send_all(session, bot)
    assert res == {"sent": 1, "blocked": 1, "failed": 0}
    (chat, text), = bot.sent
    assert chat == ok.tg_id and "&lt;b&gt;Ali" in text and "25 XP" in text, "ism HTML-escape"
    assert await year_review.audience(session) == [], "ikkinchi marta hech kimga bormaydi"
    rep = await year_review.results_text(session)
    assert "yetdi 1" in rep and "bloklagan 1" in rep and "Ilovada ochdi: <b>1</b>" in rep
