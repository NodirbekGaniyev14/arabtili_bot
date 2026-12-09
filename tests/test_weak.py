"""K42: «🎯 Zaif so'zlar» — zaiflik bali, 3 kunlik dam, aralash savollar, xato/to'g'ri javob oqibati."""

import random
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from db.models import UserWord
from play_helpers import answer_run, run_items
from services import blind_quiz, weak

TODAY = date(2026, 12, 9)


def card(ar, uz, lapses=0, reps=0, ease=2.5, wins=0, ok="", audio="a.mp3", due="2026-12-01"):
    return SimpleNamespace(ar=ar, uz=uz, lapses=lapses, reps=reps, ease=ease, weak_wins=wins, weak_ok=ok,
                           audio=audio, due_date=due)


def test_recent_mistake_outweighs_old_recovered_one():
    old = card("قَدِيم", "eski", lapses=5, reps=6)  # bir oy oldin ko'p adashgan, keyin 6 marta to'g'ri
    fresh = card("جَدِيد", "yangi", lapses=2, reps=0, ease=2.1)  # yaqinda adashgan
    assert weak.score(fresh) > weak.score(old)
    won = card("كَبِير", "katta", lapses=2, reps=0, ease=2.1, wins=2)
    assert weak.score(won) < weak.score(fresh), "shu testdagi to'g'ri javoblar balni pasaytiradi"


def test_pick_rests_correct_words_and_fills():
    cards = [card(f"w{i}", f"m{i}", lapses=i + 1) for i in range(6)]
    cards[5].weak_ok = "2026-12-08"  # kecha to'g'ri topilgan — 3 kun dam
    cards[4].weak_ok = "2026-12-06"  # 3 kun o'tdi — qaytadi
    cards += [card(f"n{i}", f"y{i}") for i in range(6)]  # hali adashilmagan kartalar
    out, mode = weak.pick(cards, TODAY)
    ars = [w.ar for w in out]
    assert "w5" not in ars and "w4" in ars
    assert ars[:5] == ["w4", "w3", "w2", "w1", "w0"], "eng zaif birinchi"
    assert len(out) == weak.SIZE and mode == "mixed"

    only_new = [card(f"n{i}", f"y{i}") for i in range(5)]
    out, mode = weak.pick(only_new, TODAY)
    assert len(out) == 5 and mode == "fresh"

    rested = [card(f"w{i}", f"m{i}", lapses=1, ok="2026-12-09") for i in range(5)]
    out, mode = weak.pick(rested, TODAY)
    assert len(out) == 5, "kartalar kam bo'lsa dam olayotganlari ham beriladi — mashq bo'sh qolmasin"

    assert weak.pick(only_new[:3], TODAY) == ([], "empty")


def test_build_mixes_three_kinds():
    pool = [card(f"كَلِمَة{i}", f"so'z {i}") for i in range(12)]
    pool.append(card("بَيْت", "so'z 0"))  # sinonim: ma'nosi «so'z 0» bilan bir xil
    items = weak.build(pool[:9], pool, random.Random(1))
    kinds = {("uz_ar" if i["answer"] == i["srs_word"] else "listen" if not i["q_ar"] else "ar_uz") for i in items}
    assert kinds == {"ar_uz", "uz_ar", "listen"}
    for it in items:
        assert it["answer"] in it["options"] and len(set(it["options"])) == len(it["options"]) >= 3
        assert it["srs_word"]
        if it["answer"] == it["srs_word"]:  # ma'no → arabcha
            assert not it["audio"], "ovoz javobni aytib qo'ymasin"
            assert "بَيْت" not in it["options"] or it["srs_word"] != "كَلِمَة0", "sinonim variant emas"
        elif not it["q_ar"]:  # faqat ovoz
            assert it["audio"]
    # Mijozga srs_word va javob ketmaydi
    pub = blind_quiz.public_items(items)
    assert all("srs_word" not in p and "answer" not in p for p in pub)
    # «Faqat ovoz» savolidagi xato ham takrorga tushadi
    listen = next(i for i in items if not i["q_ar"] and i["answer"] != i["srs_word"])
    assert blind_quiz._wrong_word(listen) == listen["srs_word"]


def test_listen_goes_to_cards_with_audio_and_letters_stay_together():
    words = [card(f"كَلِمَة{i}", f"so'z {i}", audio="" if i < 6 else f"{i}.mp3") for i in range(9)]
    items = weak.build(words, words, random.Random(7))
    listen = [i for i in items if not i["q_ar"] and i["answer"] != i["srs_word"]]
    assert len(listen) == 3, "ovozi bor 3 karta — 3 ta «faqat ovoz» savoli (tasodif ovozsiz kartaga tushirmasin)"

    letters = [card(a, f"{a} harfi") for a in ("ا", "بَ", "تَ", "ثَ", "جَ")]
    pool = letters + [card(f"كَلِمَة{i}", f"so'z {i}") for i in range(8)]
    for it in weak.build(letters, pool, random.Random(2)):
        bad = [o for o in it["options"] if "so'z" in o or "كَلِمَة" in o]
        assert not bad, f"harf savoliga so'z variant aralashdi: {it['options']}"


def test_no_audio_falls_back_to_text():
    pool = [card(f"كَلِمَة{i}", f"so'z {i}", audio="") for i in range(6)]
    items = weak.build(pool, pool, random.Random(3))
    assert all(i["q_ar"] or i["answer"] == i["srs_word"] for i in items), "ovozsiz kartada «faqat ovoz» savoli yo'q"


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
async def test_weak_api_rotates_words(client, session, make_user):
    c, state = client
    state["user"] = u = await make_user("Zaif")
    for i in range(24):
        session.add(UserWord(user_id=u.id, ar=f"كَلِمَة{i}", uz=f"so'z {i}", audio=f"w{i}.mp3",
                             kind="word", card_type="word", due_date="2026-01-01", lapses=1 + i % 3))
    await session.commit()

    first = (await c.get("/api/practice/weak?v=2")).json()
    assert first["mode"] == "weak" and len(first["items"]) == 10
    run_id = first["run"]["id"]
    full = await run_items(session, run_id)
    await answer_run(c, session, run_id, n_correct=7)  # 7 ta to'g'ri, 3 ta xato
    d = (await c.post("/api/practice/weak/complete", json={"run_id": run_id})).json()
    assert d["correct"] == 7

    right = {it["srs_word"] for it in full[:7]}
    wrong = {it["srs_word"] for it in full[7:]}
    rows = {w.ar: w for w in (await session.execute(select(UserWord).where(UserWord.user_id == u.id))).scalars()}
    for ar in right:
        assert rows[ar].weak_ok and rows[ar].weak_wins == 1
    for ar in wrong:
        assert rows[ar].weak_wins == 0 and rows[ar].lapses >= 2 and rows[ar].reps == 0

    second = (await c.post("/api/practice/weak/complete", json={"run_id": run_id})).status_code
    assert second == 409, "bir urinish ikki marta yopilmaydi"
    nxt = await run_items(session, (await c.get("/api/practice/weak?v=2")).json()["run"]["id"])
    nxt_words = {it["srs_word"] for it in nxt}
    assert not (nxt_words & right), "to'g'ri topilgan so'zlar 3 kun dam oladi"
    assert wrong <= nxt_words, "xato qilingan so'zlar darhol qaytadi"
