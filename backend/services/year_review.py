"""🎁 «Mening 2026 yilim» (K43) — har o'quvchining yillik hisoboti (Duolingo «Year in Review» kabi).

Egasi 2026-12-11: «duolingo ga o'xshab har bir o'rganuvchining yillik hisobotini taqdim eta olamizmi?» → «Ha, qil».
Hammasi bazadagi raqamlardan (AI yo'q, bepul). Kunlar Toshkent vaqti bo'yicha (stats.TASHKENT_OFFSET).
Mijozda story varaqlari (YearReview.tsx), oxirida ulashish rasmi (render_card, 1080×1920 — share_card uslubida).
"""

from __future__ import annotations

import math
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    Battle,
    Certificate,
    DailySpeaking,
    DrillResult,
    ListeningResult,
    Plan,
    Progress,
    TutorTurn,
    User,
    UserWord,
    WritingResult,
    XpLog,
)
from services.stats import TASHKENT_OFFSET

YEAR = 2026
# Hisobot oynasi (Toshkent sanasi): dekabr o'rtasidan yanvar oxirigacha ochiq
OPEN_FROM = date(2026, 12, 11)
OPEN_UNTIL = date(2027, 1, 31)
MIN_USERS_FOR_PERCENTILE = 10
LEVELS = ("A0", "A1", "A2", "B1", "B2")

MONTHS = ("Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr")

# Qaysi soatlarda ko'proq o'qigani (Toshkent) → «o'quvchi turi»
PERSONAS = {
    "morning": ("🌅", "Tong yulduzi", "Ko'pincha ertalab o'qidingiz — bilim tong bilan keladi."),
    "day": ("☀️", "Kunduzgi bilimdon", "Kun o'rtasida ham arab tiliga vaqt topdingiz."),
    "evening": ("🌆", "Kechki kitobxon", "Kunni arab tili bilan yakunladingiz."),
    "night": ("🦉", "Tungi boyo'g'li", "Hamma uxlaganda siz o'qidingiz!"),
}


def is_open(today: date) -> bool:
    return OPEN_FROM <= today <= OPEN_UNTIL


def _bounds(year: int) -> tuple[datetime, datetime]:
    """Yil chegarasi (bazadagi naive UTC vaqt) — Toshkent 1-yanvar 00:00 dan."""
    return datetime(year, 1, 1) - TASHKENT_OFFSET, datetime(year + 1, 1, 1) - TASHKENT_OFFSET


def _local(dt: datetime) -> datetime:
    return dt + TASHKENT_OFFSET


def _bucket(hour: int) -> str:
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 17:
        return "day"
    if 17 <= hour < 22:
        return "evening"
    return "night"


def longest_run(days: set[date]) -> int:
    best = run = 0
    prev: date | None = None
    for d in sorted(days):
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    return best


async def _count(session: AsyncSession, model, *where) -> int:
    return int((await session.execute(select(func.count()).select_from(model).where(*where))).scalar_one() or 0)


async def compute(session: AsyncSession, user: User, year: int = YEAR) -> dict:
    lo, hi = _bounds(year)

    xp_rows = (
        await session.execute(
            select(XpLog.amount, XpLog.created_at, XpLog.source).where(
                XpLog.user_id == user.id, XpLog.created_at >= lo, XpLog.created_at < hi
            )
        )
    ).all()
    days: set[date] = set()
    months: Counter = Counter()
    hours: Counter = Counter()
    total_xp = 0
    articles = 0
    for amount, created, source in xp_rows:
        local = _local(created)
        amount = int(amount or 0)
        total_xp += amount
        if amount > 0:
            days.add(local.date())
            months[local.month] += amount
            hours[_bucket(local.hour)] += 1
        if (source or "").startswith("article:"):
            articles += 1

    lessons = (
        await session.execute(
            select(Progress.lesson_id).where(
                Progress.user_id == user.id, Progress.passed == 1,
                Progress.completed_at >= lo, Progress.completed_at < hi,
            )
        )
    ).scalars().all()
    lesson_ids = sorted(set(lessons))
    # a0-…/b2-… darslari; «greetings», «introduction» kabi kirish modullari — A0
    levels = sorted({(p if p in LEVELS else "A0") for p in (lid.split("-")[0].upper() for lid in lesson_ids)})

    plan_level = (
        await session.execute(
            select(Plan.level).where(Plan.user_id == user.id).order_by(Plan.id.desc()).limit(1)
        )
    ).scalar_one_or_none()

    words = await _count(
        session, UserWord, UserWord.user_id == user.id, UserWord.card_type.in_(["word", "phrase"]),
        UserWord.created_at >= lo, UserWord.created_at < hi,
    )
    # Eng ko'p adashib, keyin yengilgan so'z (oxirgi takrorlarda to'g'ri)
    hard = (
        await session.execute(
            select(UserWord)
            .where(UserWord.user_id == user.id, UserWord.card_type.in_(["word", "phrase"]), UserWord.lapses >= 2)
            .order_by(UserWord.lapses.desc())
            .limit(50)
        )
    ).scalars().all()
    # Avval haqiqiy so'z (2+ harf; alifbo kartasi «ب» emas), keyin yengilgani, keyin eng ko'p adashilgani
    multi = lambda w: len([ch for ch in (w.ar or "") if "\u0621" <= ch <= "\u064a"]) >= 2  # noqa: E731
    hard = sorted(hard, key=lambda w: (multi(w), (w.reps or 0) > 0, w.lapses or 0), reverse=True)
    hardest = (
        {"ar": hard[0].ar, "uz": (hard[0].uz or "").split("·")[0].strip(), "lapses": int(hard[0].lapses or 0),
         "beaten": (hard[0].reps or 0) > 0}
        if hard else None
    )

    in_year = lambda col: (col >= lo, col < hi)  # noqa: E731
    speak = (
        await _count(session, DailySpeaking, DailySpeaking.user_id == user.id, *in_year(DailySpeaking.created_at))
        + await _count(session, TutorTurn, TutorTurn.user_id == user.id, TutorTurn.voice == 1, *in_year(TutorTurn.created_at))
        + await _count(session, DrillResult, DrillResult.user_id == user.id, *in_year(DrillResult.created_at))
    )
    write = await _count(session, WritingResult, WritingResult.user_id == user.id, *in_year(WritingResult.created_at))
    listen = await _count(session, ListeningResult, ListeningResult.user_id == user.id, *in_year(ListeningResult.created_at))

    battles = await _count(session, Battle, or_(Battle.p1_id == user.id, Battle.p2_id == user.id), *in_year(Battle.created_at))
    wins = await _count(
        session, Battle,
        or_((Battle.p1_id == user.id) & (Battle.winner == 1), (Battle.p2_id == user.id) & (Battle.winner == 2)),
        *in_year(Battle.created_at),
    )
    certs = await _count(
        session, Certificate, Certificate.user_id == user.id, Certificate.revoked == 0, *in_year(Certificate.issued_at)
    )

    # Faollik bo'yicha o'rni: yil XP'si bo'yicha
    totals = (
        await session.execute(
            select(XpLog.user_id, func.sum(XpLog.amount))
            .where(XpLog.created_at >= lo, XpLog.created_at < hi)
            .group_by(XpLog.user_id)
        )
    ).all()
    active = [int(t or 0) for _, t in totals if (t or 0) > 0]
    top_pct = None
    if total_xp > 0 and len(active) >= MIN_USERS_FOR_PERCENTILE:
        ahead = sum(1 for t in active if t > total_xp)
        top_pct = max(1, math.ceil(100 * (ahead + 1) / len(active)))

    best_month = max(months.items(), key=lambda kv: kv[1]) if months else None
    persona_key = hours.most_common(1)[0][0] if hours else "evening"
    emoji, title, desc = PERSONAS[persona_key]
    skills = {"speak": speak, "write": write, "listen": listen, "read": articles}
    fav = max(skills, key=skills.get) if any(skills.values()) else ""

    return {
        "year": year,
        "name": (user.name or "O'rganuvchi").strip()[:24],
        "empty": total_xp == 0,
        "active_days": len(days),
        "first_day": min(days).isoformat() if days else "",
        "total_xp": total_xp,
        "months": [{"month": m, "name": MONTHS[m - 1], "xp": months.get(m, 0)} for m in range(1, 13)],
        "best_month": {"name": MONTHS[best_month[0] - 1], "xp": best_month[1]} if best_month else None,
        "longest_streak": longest_run(days),
        "lessons": len(lesson_ids),
        "levels": levels,
        "level_now": (plan_level or (levels[-1] if levels else "A0")).upper(),
        "level_from": levels[0] if levels else (plan_level or "A0").upper(),
        "words": words,
        "hardest": hardest,
        "skills": skills,
        "favorite": fav,
        "battles": battles,
        "wins": wins,
        "certificates": certs,
        "top_pct": top_pct,
        "persona": {"key": persona_key, "emoji": emoji, "title": title, "desc": desc},
    }


# ─────────────── Ulashish rasmi (1080×1920) ───────────────


def render_card(data: dict, ref_link: str, bot_username: str, out_path: Path) -> None:
    """Yil yakuni kartasi — emoji yo'q (Amiri/asosiy shrift emoji chizmaydi)."""
    import qrcode
    from PIL import Image, ImageDraw

    from services.certificate import EMERALD, EMERALD_DARK, GOLD, INK, SAND, _ar, _font
    from services.share_card import CARD, MUTED, SOFT, H, W, _rounded

    img = Image.new("RGB", (W, H), SAND)
    d = ImageDraw.Draw(img)

    d.rectangle([0, 0, W, 470], fill=EMERALD_DARK)
    d.rectangle([0, 470, W, 482], fill=GOLD)
    d.text((72, 70), "ARABIY", font=_font(60), fill=(214, 236, 226))
    d.text((72, 140), str(data["year"]), font=_font(190), fill=GOLD)
    d.text((72, 360), "mening arab tili yilim", font=_font(44), fill=SAND)
    big = _font(84)
    ar = _ar("عَامٌ مِنَ الْعِلْمِ")  # «ilm bilan o'tgan yil» (عامي harakatsiz «so'zlashuv» deb ham o'qiladi)
    d.text((W - 72 - d.textlength(ar, font=big), 92), ar, font=big, fill=(214, 236, 226))

    d.text((72, 520), data["name"], font=_font(62), fill=INK)
    persona = data["persona"]["title"]
    d.text((72, 600), persona, font=_font(36), fill=MUTED)

    def stat(x, y, w, h, value, label):
        _rounded(d, [x, y, x + w, y + h], 28, CARD, SOFT)
        f = _font(76)
        d.text((x + (w - d.textlength(value, font=f)) / 2, y + 28), value, font=f, fill=EMERALD_DARK)
        lf = _font(28)
        d.text((x + (w - d.textlength(label, font=lf)) / 2, y + h - 56), label, font=lf, fill=MUTED)

    gx, gy, gw, gh, gap = 72, 690, 456, 200, 24
    stat(gx, gy, gw, gh, str(data["active_days"]), "kun o'qidim")
    stat(gx + gw + gap, gy, gw, gh, f"{data['total_xp']:,}".replace(",", " "), "XP to'pladim")
    stat(gx, gy + gh + gap, gw, gh, str(data["lessons"]), "dars tugatdim")
    stat(gx + gw + gap, gy + gh + gap, gw, gh, str(data["words"]), "so'z o'rgandim")
    stat(gx, gy + 2 * (gh + gap), gw, gh, str(data["longest_streak"]), "kun ketma-ket (rekord)")
    lv_to = max(data["level_now"], data["level_from"], key=lambda x: LEVELS.index(x) if x in LEVELS else 0)
    path = data["level_from"] if data["level_from"] == lv_to else f"{data['level_from']} - {lv_to}"
    stat(gx + gw + gap, gy + 2 * (gh + gap), gw, gh, path, "daraja yo'li")

    y = gy + 3 * (gh + gap) + 10
    if data.get("top_pct"):
        line = f"Eng faol {data['top_pct']}% o'quvchilar qatorida"
        f = _font(40)
        _rounded(d, [72, y, W - 72, y + 96], 48, GOLD)
        d.text(((W - d.textlength(line, font=f)) / 2, y + 24), line, font=f, fill=(255, 255, 255))
        y += 120

    hf = _font(56)
    hik = _ar("مَنْ جَدَّ وَجَدَ")
    d.text(((W - d.textlength(hik, font=hf)) / 2, y + 10), hik, font=hf, fill=EMERALD_DARK)
    tf = _font(30)
    t = "Kim tirishsa — topadi. 2027 da davom etamiz!"
    d.text(((W - d.textlength(t, font=tf)) / 2, y + 86), t, font=tf, fill=MUTED)

    fy = H - 300
    d.rectangle([0, fy, W, H], fill=EMERALD)
    d.text((72, fy + 40), "Men bilan o'rganing", font=_font(46), fill=SAND)
    d.text((72, fy + 110), ref_link.replace("https://", ""), font=_font(30), fill=GOLD)
    d.text((72, fy + 170), "@" + bot_username, font=_font(30), fill=SAND)
    qr = qrcode.QRCode(box_size=6, border=1)
    qr.add_data(ref_link)
    qr.make(fit=True)
    qimg = qr.make_image(fill_color="black", back_color="white").convert("RGB").resize((220, 220))
    frame = Image.new("RGB", (244, 244), SAND)
    frame.paste(qimg, (12, 12))
    img.paste(frame, (W - 72 - 244, fy + 28))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)


def caption(data: dict, ref_link: str) -> str:
    parts = [f"{data['active_days']} kun", f"{data['total_xp']} XP", f"{data['lessons']} dars", f"{data['words']} so'z"]
    tail = f" · eng faol {data['top_pct']}% qatorida" if data.get("top_pct") else ""
    return (
        f"🎁 Mening {data['year']}-yilim Arabiy'da: {' · '.join(parts)}{tail}.\n"
        f"Arab tilini men bilan o'rganing:\n{ref_link}"
    )
