"""Admin statistikasi — bot foydalanuvchilari va faollik haqida ma'lumot."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    Achievement,
    Feedback,
    LessonRating,
    MockResult,
    PaymentRequest,
    Plan,
    Progress,
    TutorRating,
    TutorTurn,
    User,
    UserWord,
    XpLog,
    utcnow,
)
from services.stats import TASHKENT_OFFSET, _local_date, _today
from services.names import admin_show, esc


def _day_start_utc(d) -> datetime:
    """Toshkent sanasi 00:00 → naive UTC datetime.

    DIQQAT: isoformat() MATNI qaytarilmaydi — SQLite datetime'ni
    "2026-07-19 21:00:00" ko'rinishida saqlaydi va u "2026-07-19T19:00:00"
    matnidan KICHIK sanaladi (probel < "T"). Natijada kunning dastlabki
    5 soatidagi XP hisobga olinmay qolardi.
    """
    local_midnight = datetime(d.year, d.month, d.day)
    return local_midnight - TASHKENT_OFFSET


async def overview(session: AsyncSession) -> str:
    today = _today()
    today_start = _day_start_utc(today)
    week_start = _day_start_utc(today - timedelta(days=6))

    async def scalar(q):
        return (await session.execute(q)).scalar_one()

    real = User.is_demo == 0

    total_users = await scalar(
        select(func.count()).select_from(User).where(real)
    )
    onboarded = await scalar(
        select(func.count(func.distinct(Plan.user_id)))
    )
    new_today = await scalar(
        select(func.count()).select_from(User).where(
            real, User.created_at >= today_start
        )
    )
    new_week = await scalar(
        select(func.count()).select_from(User).where(
            real, User.created_at >= week_start
        )
    )

    active_today = await scalar(
        select(func.count(func.distinct(XpLog.user_id)))
        .select_from(XpLog)
        .join(User, User.id == XpLog.user_id)
        .where(real, XpLog.created_at >= today_start)
    )
    active_week = await scalar(
        select(func.count(func.distinct(XpLog.user_id)))
        .select_from(XpLog)
        .join(User, User.id == XpLog.user_id)
        .where(real, XpLog.created_at >= week_start)
    )

    lessons_done = await scalar(
        select(func.count())
        .select_from(Progress)
        .join(User, User.id == Progress.user_id)
        .where(real)
    )
    total_xp = await scalar(
        select(func.coalesce(func.sum(XpLog.amount), 0))
        .select_from(XpLog)
        .join(User, User.id == XpLog.user_id)
        .where(real)
    )
    reviews = await scalar(
        select(func.count())
        .select_from(XpLog)
        .join(User, User.id == XpLog.user_id)
        .where(real, XpLog.source == "review")
    )
    badges = await scalar(
        select(func.count())
        .select_from(Achievement)
        .join(User, User.id == Achievement.user_id)
        .where(real)
    )
    words = await scalar(
        select(func.count())
        .select_from(UserWord)
        .join(User, User.id == UserWord.user_id)
        .where(real)
    )

    # Daraja taqsimoti (har foydalanuvchining oxirgi rejasi)
    latest_plan = (
        select(Plan.user_id, func.max(Plan.id).label("mid"))
        .group_by(Plan.user_id)
        .subquery()
    )
    level_rows = (
        await session.execute(
            select(Plan.level, func.count())
            .join(latest_plan, latest_plan.c.mid == Plan.id)
            .group_by(Plan.level)
        )
    ).all()
    level_dist = " · ".join(f"{lvl}: {cnt}" for lvl, cnt in sorted(level_rows)) or "—"

    return (
        "📊 <b>Arabiy — Admin panel</b>\n\n"
        "👥 <b>Foydalanuvchilar</b>\n"
        f"• Jami: <b>{total_users}</b>\n"
        f"• Ro'yxatdan o'tgan (reja tuzgan): <b>{onboarded}</b>\n"
        f"• Bugun yangi: <b>{new_today}</b> · 7 kunda: <b>{new_week}</b>\n\n"
        "🔥 <b>Faollik</b>\n"
        f"• Bugun faol: <b>{active_today}</b>\n"
        f"• 7 kunda faol: <b>{active_week}</b>\n\n"
        "📚 <b>O'quv</b>\n"
        f"• Tugatilgan darslar: <b>{lessons_done}</b>\n"
        f"• Takror kartalari: <b>{words}</b>\n"
        f"• Takror mashqlari: <b>{reviews}</b>\n"
        f"• Jami XP: <b>{total_xp}</b>\n"
        f"• Berilgan yutuqlar: <b>{badges}</b>\n\n"
        "🎯 <b>Darajalar</b>\n"
        f"• {level_dist}\n\n"
        "ℹ️ Buyruqlar: /stats /users /user /broadcast /oktagon"
    )


async def recent_users(session: AsyncSession, limit: int = 15) -> str:
    rows = (
        await session.execute(
            select(User)
            .where(User.is_demo == 0)
            .order_by(User.id.desc())
            .limit(limit)
        )
    ).scalars().all()

    if not rows:
        return "Hozircha foydalanuvchilar yo'q."

    lines = [f"👥 <b>Oxirgi {len(rows)} foydalanuvchi</b>\n"]
    for u in rows:
        # Har biriga qisqa: daraja, darslar, XP
        plan = (
            await session.execute(
                select(Plan.level)
                .where(Plan.user_id == u.id)
                .order_by(Plan.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        lessons = (
            await session.execute(
                select(func.count()).select_from(Progress).where(
                    Progress.user_id == u.id
                )
            )
        ).scalar_one()
        joined = _local_date(u.created_at).isoformat()
        uname = f"@{u.username}" if u.username else "—"
        name = admin_show(u.name, u.username, u.tg_id)
        level = plan or "reja yo‘q"
        lines.append(
            f"• <b>{name}</b> ({esc(uname)}) · ID <code>{u.tg_id}</code>\n"
            f"  {level} · {lessons} dars · {joined}"
        )
    return "\n".join(lines)


async def user_detail(session: AsyncSession, tg_id: int) -> str:
    user = (
        await session.execute(select(User).where(User.tg_id == tg_id))
    ).scalar_one_or_none()
    if user is None:
        return f"❌ <code>{tg_id}</code> ID'li foydalanuvchi topilmadi."

    plan = (
        await session.execute(
            select(Plan)
            .where(Plan.user_id == user.id)
            .order_by(Plan.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    lessons = (
        await session.execute(
            select(func.count()).select_from(Progress).where(
                Progress.user_id == user.id
            )
        )
    ).scalar_one()
    total_xp = (
        await session.execute(
            select(func.coalesce(func.sum(XpLog.amount), 0)).where(
                XpLog.user_id == user.id
            )
        )
    ).scalar_one()
    words = (
        await session.execute(
            select(func.count()).select_from(UserWord).where(
                UserWord.user_id == user.id
            )
        )
    ).scalar_one()
    badges = (
        await session.execute(
            select(func.count()).select_from(Achievement).where(
                Achievement.user_id == user.id
            )
        )
    ).scalar_one()
    last_xp = (
        await session.execute(
            select(func.max(XpLog.created_at)).where(XpLog.user_id == user.id)
        )
    ).scalar_one()

    uname = f"@{user.username}" if user.username else "—"
    plan_line = (
        f"{plan.level} → {plan.target_level} ({plan.target_date}), "
        f"kunlik {plan.daily_xp_goal} XP"
        if plan
        else "reja tuzmagan"
    )
    last = _local_date(last_xp).isoformat() if last_xp else "—"

    return (
        f"👤 <b>{admin_show(user.name, user.username, user.tg_id)}</b> ({esc(uname)})\n"
        f"ID: <code>{user.tg_id}</code>\n"
        f"Ro'yxatdan o'tgan: {_local_date(user.created_at).isoformat()}\n"
        f"Oxirgi faollik: {last}\n\n"
        f"📋 Reja: {plan_line}\n"
        f"📚 Darslar: {lessons}\n"
        f"🔁 Takror kartalari: {words}\n"
        f"💎 Jami XP: {total_xp}\n"
        f"🏆 Yutuqlar: {badges}"
    )


def _bar(frac: float, width: int = 10) -> str:
    filled = round(frac * width)
    return "█" * filled + "░" * (width - filled)


def _pct(a: int, b: int) -> int:
    return round(100 * a / b) if b else 0


async def vip_funnel(session: AsyncSession, days: int = 30) -> str:
    """K29: VIP sotuv voronkasi — foydalanuvchi nimagacha yetib keldi va qayerda uzilyapti.

    `/funnel` faqat DARS voronkasi; to'lov tomoni ko'rinmasdi (VIP hali hech kim olmadi — sabab kimda?).
    Foizlar «faol foydalanuvchilar» (oynada XP olganlar) ga nisbatan. Faqat haqiqiy foydalanuvchilar."""
    import statistics

    from config import settings
    from services import referral

    days = max(1, min(int(days), 365))
    now = utcnow()
    since = now - timedelta(days=days)
    real = User.is_demo == 0

    async def scalar(q):
        return (await session.execute(q)).scalar_one()

    total = await scalar(select(func.count()).select_from(User).where(real))
    new = await scalar(select(func.count()).select_from(User).where(real, User.created_at >= since))
    active = await scalar(
        select(func.count(func.distinct(XpLog.user_id)))
        .select_from(XpLog).join(User, User.id == XpLog.user_id)
        .where(real, XpLog.created_at >= since)
    )
    tutor_rows = (
        await session.execute(
            select(TutorTurn.user_id, TutorTurn.created_at)
            .join(User, User.id == TutorTurn.user_id)
            .where(real, TutorTurn.created_at >= since)
        )
    ).all()
    tutor_users = {uid for uid, _ in tutor_rows}
    per_day: dict[tuple[int, object], int] = {}
    for uid, dt in tutor_rows:
        key = (uid, _local_date(dt))
        per_day[key] = per_day.get(key, 0) + 1
    hit_limit = {uid for (uid, _), n in per_day.items() if n >= settings.tutor_free_turns}

    paywall = await scalar(
        select(func.count()).select_from(User).where(real, User.paywall_seen_at >= since)
    )
    trial_days = timedelta(days=referral.TRIAL_DAYS)
    trial = await scalar(
        select(func.count()).select_from(User).where(real, User.trial_until >= since + trial_days)
    )
    trial_ever = await scalar(select(func.count()).select_from(User).where(real, User.trial_until.isnot(None)))

    def in_window(col):
        return [PaymentRequest.provider == "receipt", col >= since]

    receipts = (
        await session.execute(
            select(
                PaymentRequest.user_id, PaymentRequest.status, PaymentRequest.created_at, PaymentRequest.decided_at,
                PaymentRequest.reject_reason,
            )
            .join(User, User.id == PaymentRequest.user_id)
            .where(real, *in_window(PaymentRequest.created_at))
        )
    ).all()
    r_users = {r[0] for r in receipts}
    approved = sum(1 for r in receipts if r[1] == "approved")
    rejected = sum(1 for r in receipts if r[1] == "rejected")
    pending = [r for r in receipts if r[1] == "pending"]
    waits = [(r[3] - r[2]).total_seconds() / 60 for r in receipts if r[3] is not None]
    revenue = await scalar(
        select(func.coalesce(func.sum(PaymentRequest.amount), 0))
        .select_from(PaymentRequest).join(User, User.id == PaymentRequest.user_id)
        .where(real, PaymentRequest.status == "approved", PaymentRequest.decided_at >= since)
    )
    paid_ever = await scalar(
        select(func.count(func.distinct(PaymentRequest.user_id)))
        .select_from(PaymentRequest).join(User, User.id == PaymentRequest.user_id)
        .where(real, PaymentRequest.status == "approved")
    )
    trial_then_receipt = await scalar(
        select(func.count(func.distinct(PaymentRequest.user_id)))
        .select_from(PaymentRequest).join(User, User.id == PaymentRequest.user_id)
        .where(real, User.trial_until.isnot(None))
    )
    # Sinovchilar sinov DAVOMIDA ustozdan foydalanganmi (0 ta javob = faollashtirish muammosi, narx emas)
    trial_turn_rows = (
        await session.execute(
            select(TutorTurn.user_id, TutorTurn.created_at, User.trial_until)
            .join(User, User.id == TutorTurn.user_id)
            .where(real, User.trial_until >= since + trial_days, TutorTurn.created_at >= since)
        )
    ).all()
    trial_turns: dict[int, int] = {}
    for uid, dt, end in trial_turn_rows:
        if end - trial_days <= dt <= end:
            trial_turns[uid] = trial_turns.get(uid, 0) + 1
    vip_now = await scalar(select(func.count()).select_from(User).where(real, User.vip_until > now))
    invited = await scalar(select(func.count()).select_from(User).where(real, User.invited_by.isnot(None), User.created_at >= since))

    def row(icon: str, label: str, n: int, base: int = 0, extra: str = "") -> str:
        tail = f"  {_bar(n / base)} {_pct(n, base)}%" if base else ""
        return f"{icon} {label}: <b>{n}</b>{tail}{extra}"

    lines = [
        f"👑 <b>VIP voronkasi — oxirgi {days} kun</b>\n",
        f"1️⃣ Foydalanuvchi: <b>{total}</b> jami · yangi <b>{new}</b>",
        row("2️⃣", "Faol (XP olgan)", active),
        row("3️⃣", "AI ustozga kirgan", len(tutor_users), active),
        row("4️⃣", f"Bepul limitga yetgan (kuniga {settings.tutor_free_turns}+ javob)", len(hit_limit), active),
        row("5️⃣", "Paywall ochgan", paywall, active),
        row("6️⃣", f"{referral.TRIAL_DAYS} kunlik sinovni yoqqan", trial, active),
        row("7️⃣", "Chek yuborgan", len(r_users), active),
        f"8️⃣ Tasdiqlangan: <b>{approved}</b> · rad: {rejected} · kutmoqda: {len(pending)}",
        "",
        f"💰 Daromad: <b>{revenue:,}</b> so'm".replace(",", " "),
        f"⏱ Chek tasdiqlash: "
        + (f"median <b>{round(statistics.median(waits))}</b> daq · eng sekin {round(max(waits))} daq" if waits else "—"),
    ]
    if rejected:
        why = {code: sum(1 for r in receipts if r[1] == "rejected" and r[4] == code) for code in ("low", "blur", "none")}
        blank = sum(1 for r in receipts if r[1] == "rejected" and r[4] not in why)
        lines.append(
            f"🚫 Rad sabablari: summa kam {why['low']} · chek noaniq {why['blur']} · pul tushmadi {why['none']}"
            f" · sababsiz {blank} — ro'yxat: /payments rad"
        )
    if pending:
        oldest = max((now - r[2]).total_seconds() / 3600 for r in pending)
        lines.append(f"⏳ Eng eski kutayotgan chek: <b>{oldest:.1f}</b> soat")
    lines += [
        f"🎁 Sinov (jami): {trial_ever} · sinovdan keyin chek yuborgan: {trial_then_receipt}",
        f"🎁 Sinovchilar ustozdan foydalangan: <b>{len(trial_turns)}</b>/{trial}"
        + (f" · 5+ javob: {sum(1 for n in trial_turns.values() if n >= 5)} · median {round(statistics.median(trial_turns.values()))} javob" if trial_turns else ""),
        f"💎 Umr bo'yi to'lagan: {paid_ever} · hozir VIP (sinov/sovrin ham): {vip_now}",
        f"👥 Taklif orqali kelgan (yangi): {invited}",
    ]

    hints: list[str] = []
    if active >= 20 and _pct(paywall, active) < 10:
        hints.append("Paywallni ko'rganlar kam — foydalanuvchi Ustoz bo'limiga kirmayapti: botga sinov taklifini qo'shing")
    if paywall >= 10 and _pct(trial, paywall) < 25:
        hints.append("Paywall ochganlarning oz qismi sinovni yoqyapti — va'da/sarlavhani kuchaytiring")
    if trial >= 10 and _pct(trial_then_receipt, max(trial_ever, 1)) < 5:
        hints.append("Sinovdan keyin deyarli hech kim to'lamayapti — sinov paytidagi xabarlar va taklif kerak")
    if trial >= 10 and _pct(len(trial_turns), trial) < 50:
        hints.append("Sinovchilarning yarmidan ko'pi ustozdan foydalanmagan — sinov boshida faollashtirish xabari kerak")
    if receipts and rejected * 2 >= len(receipts):
        hints.append("Cheklarning kamida yarmi rad etilgan — sabablarni ko'ring (/payments rad), narx/ko'rsatma nomuvofiq bo'lishi mumkin")
    if len(r_users) >= 5 and waits and statistics.median(waits) > 60:
        hints.append("Chek tasdiqlash sekin (median > 1 soat) — kutish odamni yo'qotadi")
    if pending and max((now - r[2]).total_seconds() for r in pending) > 3 * 3600:
        hints.append("3 soatdan oshgan tasdiqlanmagan chek bor — /payments")
    lines.append("\n🔎 <b>Xulosa</b>\n" + ("\n".join(f"• {h}" for h in hints) if hints else "• Aniq uzilish belgisi yo'q (yoki namuna kichik)"))
    return "\n".join(lines)


async def ratings_report(session: AsyncSession) -> str:
    """Dars baholari (👍/👎) va so'nggi fikrlar."""
    up = (
        await session.execute(
            select(func.count()).select_from(LessonRating).where(LessonRating.rating == 1)
        )
    ).scalar_one()
    down = (
        await session.execute(
            select(func.count()).select_from(LessonRating).where(LessonRating.rating == -1)
        )
    ).scalar_one()

    lines = [f"⭐ <b>Dars baholari</b>\n👍 {up} · 👎 {down}\n"]

    # Eng ko'p 👎 olgan darslar
    neg = (
        await session.execute(
            select(LessonRating.lesson_id, func.count())
            .where(LessonRating.rating == -1)
            .group_by(LessonRating.lesson_id)
            .order_by(func.count().desc())
            .limit(8)
        )
    ).all()
    if neg:
        lines.append("👎 <b>Ko'p shikoyat bo'lgan darslar</b>")
        for lid, cnt in neg:
            lines.append(f"<code>{lid}</code> · {cnt} 👎")

    # So'nggi fikrlar
    fb = (
        await session.execute(
            select(Feedback, User.name, User.tg_id)
            .join(User, User.id == Feedback.user_id)
            .order_by(Feedback.id.desc())
            .limit(8)
        )
    ).all()
    if fb:
        lines.append("\n💬 <b>So'nggi fikrlar</b>")
        for f, name, tg_id in fb:
            when = _local_date(f.created_at).isoformat()
            snippet = esc(f.text[:120])
            lines.append(f"• <b>{admin_show(name, '', tg_id)}</b> ({when}): {snippet}")

    if up == down == 0 and not fb:
        return "Hozircha baho yoki fikr yo'q."
    return "\n".join(lines)


async def retention(session: AsyncSession, weeks: int = 6) -> str:
    """Kogorta retentsiyasi — D1/D7/D30 va haftalik kogortalar.

    Tashqi analitika xizmati kerak emas: ro'yxatdan o'tgan sana (users) va
    faollik kunlari (xp_log) allaqachon bazada. Faol kun = o'sha kuni XP
    olingan kun (dars, takror, imtihon — hammasi XP yozadi).
    """
    users = (
        await session.execute(
            select(User.id, User.created_at).where(User.is_demo == 0)
        )
    ).all()
    if not users:
        return "Hali foydalanuvchi yo'q."

    real_ids = {uid for uid, _ in users}
    xp_rows = (
        await session.execute(select(XpLog.user_id, XpLog.created_at))
    ).all()
    active: dict[int, set] = {}
    for uid, dt in xp_rows:
        if uid in real_ids:  # demo raqiblar hisobga olinmaydi
            active.setdefault(uid, set()).add(_local_date(dt))

    today = _today()

    def retained(uid: int, joined, day_from: int, day_to: int) -> bool:
        """[day_from, day_to] oynasida kamida bir kun faolmi."""
        j = _local_date(joined)
        days = active.get(uid, set())
        return any(
            (j + timedelta(days=n)) in days for n in range(day_from, day_to + 1)
        )

    lines = ["📈 <b>Retentsiya</b>\n"]

    # D1 / D7 / D30 — faqat yetarlicha ulg'aygan kogortalar
    for label, lo, hi, min_age in (
        ("D1", 1, 1, 1),
        ("D7", 7, 7, 7),
        ("D30", 30, 30, 30),
    ):
        pool = [
            (uid, cr) for uid, cr in users
            if (today - _local_date(cr)).days >= min_age
        ]
        if not pool:
            lines.append(f"{label}: — (kogorta hali yosh)")
            continue
        kept = sum(1 for uid, cr in pool if retained(uid, cr, lo, hi))
        frac = kept / len(pool)
        lines.append(
            f"{label}: {_bar(frac)} {round(frac * 100)}% ({kept}/{len(pool)})"
        )

    # Haftalik kogortalar — kim qachon qo'shildi va 7 kunda qaytdimi
    lines.append("\n🗓 <b>Haftalik kogortalar</b> (qo'shilgan → 7 kunda qaytgan)")
    buckets: dict[str, list] = {}
    for uid, cr in users:
        j = _local_date(cr)
        monday = j - timedelta(days=j.weekday())
        buckets.setdefault(monday.isoformat(), []).append((uid, cr))

    for wk in sorted(buckets)[-weeks:]:
        group = buckets[wk]
        mature = [
            (uid, cr) for uid, cr in group
            if (today - _local_date(cr)).days >= 7
        ]
        if not mature:
            lines.append(f"{wk}: {len(group)} ta yangi · (hali 7 kun to'lmagan)")
            continue
        kept = sum(1 for uid, cr in mature if retained(uid, cr, 1, 7))
        frac = kept / len(mature)
        lines.append(
            f"{wk}: {len(group):3d} ta · D1-7 {_bar(frac, 8)} {round(frac * 100)}%"
        )

    # Yopishqoqlik: DAU/MAU
    dau = sum(1 for uid in active if today in active[uid])
    mau = sum(
        1 for uid, days in active.items()
        if any((today - d).days <= 30 for d in days)
    )
    sticky = round(dau / mau * 100) if mau else 0
    lines.append(f"\n🔁 <b>Yopishqoqlik</b>: DAU {dau} / MAU {mau} = {sticky}%")

    return "\n".join(lines)


async def all_real_tg_ids(session: AsyncSession, pref: str = "") -> list[int]:
    """Haqiqiy foydalanuvchilar; `pref` berilsa — shu bildirishnomani o'chirmaganlar (K26)."""
    from services import notify_prefs

    rows = (await session.execute(select(User.tg_id, User.notify_off).where(User.is_demo == 0))).all()
    return [tg for tg, off in rows if not pref or notify_prefs.enabled_raw(off, pref)]


# ─────────────────── AI ustoz — sarf va holat (K17.3) ───────────────────


def _usd(x: float) -> str:
    return f"${x:.2f}" if x >= 0.01 or x == 0 else f"${x:.4f}"


async def tutor_report(session: AsyncSession) -> str:
    """`/ustoz` — Anthropic sarfi ($), foydalanish, VIP holati, ogohlantirishlar.

    Maqsad: kredit qachon tugashini oldindan ko'rish va VIP daromad/xarajat
    nisbatini bir qarashda bilish."""
    from config import settings
    from services import ai_usage, alerts, stt

    today = _today()
    now = utcnow()
    today_start = _day_start_utc(today)
    week_start = _day_start_utc(today - timedelta(days=6))
    month_start = _day_start_utc(today - timedelta(days=29))
    cal_month_start = _day_start_utc(today.replace(day=1))

    async def scalar(q):
        return (await session.execute(q)).scalar_one()

    # ── Anthropic sarfi ──
    u_today = await ai_usage.summary(session, today_start)
    u_week = await ai_usage.summary(session, week_start)
    u_month = await ai_usage.summary(session, month_start)
    u_all = await ai_usage.summary(session)
    per_call = u_month["cost"] / u_month["calls"] if u_month["calls"] else 0.0
    daily_avg = u_week["cost"] / 7
    by_feature = " · ".join(
        f"{ai_usage.feature_label(f)} {v['calls']} ({_usd(v['cost'])})"
        for f, v in sorted(u_month["by"].items(), key=lambda kv: -kv[1]["cost"])
    ) or "—"
    # K23.4: model bo'yicha (30 kun) — VIP modeli sozlangan bo'lsa ulushi ko'rinsin
    models_line = " · ".join(
        f"{ai_usage.short_model(m) if m else 'Haiku 4.5'} {v['calls']} ({_usd(v['cost'])})"
        for m, v in sorted(u_month["by_model"].items(), key=lambda kv: -kv[1]["cost"])
    ) or ai_usage.short_model(settings.tutor_model)
    if settings.tutor_vip_model:
        models_line += f" · VIP: {ai_usage.short_model(settings.tutor_vip_model)}"
    tok = u_month["usage"]
    cache_share = (
        round(tok["cache_read"] / (tok["in"] + tok["cache_read"] + tok["cache_write"]) * 100)
        if (tok["in"] + tok["cache_read"] + tok["cache_write"])
        else 0
    )

    # ── Foydalanish (tutor_turns) ──
    async def turns(since):
        rows = (
            await session.execute(
                select(
                    TutorTurn.mode,
                    func.count(),
                    func.coalesce(func.sum(TutorTurn.voice), 0),
                )
                .where(TutorTurn.created_at >= since)
                .group_by(TutorTurn.mode)
            )
        ).all()
        d = {"chat": 0, "mock": 0, "voice": 0}
        total = 0
        for mode, n, voice in rows:
            d[mode if mode in d else "chat"] += n
            d["voice"] += voice
            total += n
        d["total"] = total
        d["users"] = await scalar(
            select(func.count(func.distinct(TutorTurn.user_id))).where(
                TutorTurn.created_at >= since
            )
        )
        return d

    t_today = await turns(today_start)
    t_week = await turns(week_start)
    voice_pct = round(t_week["voice"] / t_week["total"] * 100) if t_week["total"] else 0
    mocks_month, mock_avg = (
        await session.execute(
            select(func.count(), func.coalesce(func.avg(MockResult.score), 0)).where(
                MockResult.created_at >= month_start
            )
        )
    ).one()

    # ── VIP ──
    vip_active = await scalar(
        select(func.count()).select_from(User).where(User.vip_until > now)
    )
    vip_expiring = await scalar(
        select(func.count())
        .select_from(User)
        .where(User.vip_until > now, User.vip_until <= now + timedelta(days=3))
    )
    pending = await scalar(
        select(func.count()).select_from(PaymentRequest).where(PaymentRequest.status == "pending")
    )
    paid_n, paid_sum = (
        await session.execute(
            select(func.count(), func.coalesce(func.sum(PaymentRequest.amount), 0)).where(
                PaymentRequest.status == "approved",
                PaymentRequest.decided_at >= cal_month_start,
            )
        )
    ).one()

    auto_n = await scalar(
        select(func.count()).select_from(PaymentRequest).where(
            PaymentRequest.status == "approved",
            PaymentRequest.provider == "telegram",
            PaymentRequest.decided_at >= cal_month_start,
        )
    )
    paid_fmt = f"{paid_sum:,}".replace(",", " ")

    # ── Sifat halqasi: 👍/👎 ──
    async def rating(since):
        n, good = (
            await session.execute(
                select(func.count(), func.coalesce(func.sum(TutorRating.good), 0)).where(
                    TutorRating.created_at >= since
                )
            )
        ).one()
        return n, good

    r_n, r_good = await rating(month_start)
    w_n, w_good = await rating(week_start)
    bad_rows = (
        await session.execute(
            select(TutorRating.mode, TutorRating.topic, TutorRating.comment)
            .where(TutorRating.good == 0, TutorRating.created_at >= month_start)
            .order_by(TutorRating.id.desc())
            .limit(3)
        )
    ).all()
    if r_n:
        quality_line = (
            f"• Sifat (30 kun): 👍 <b>{round(r_good / r_n * 100)}%</b> ({r_n} baho)"
            + (f" · 7 kun: 👍 {round(w_good / w_n * 100)}% ({w_n})" if w_n else "")
        )
    else:
        quality_line = "• Sifat: hali baho yo'q"
    bad_lines = "".join(
        f"\n  👎 {m} · {t or '—'}" + (f": {c[:60]}" if c else "") for m, t, c in bad_rows
    )

    # ── Kalitlar va ogohlantirishlar ──
    from services.tutor import ai_state

    ai_ok = ai_state()
    if not settings.stt_api_key:
        stt_state = "❌ STT_API_KEY bo'sh (mikrofon o'chiq)"
    elif stt.last_error == "auth":
        stt_state = "❌ kalit rad etildi (401) — Groq gsk_ kaliti kerak"
    elif stt.last_error == "rate":
        stt_state = "⚠️ Groq limiti (429) — Dev Tier yoqing"
    elif stt.last_error:
        stt_state = f"⚠️ oxirgi xato: {stt.last_error}"
    else:
        stt_state = "✅"
    st = stt.stats()
    stt_today = (
        f"{st['ok']} ok · {st['empty']} tushunilmadi · {st['rate']} limit(429) · {st['fail']} xato"
        + (f" · {st['retried']} qayta urinish" if st["retried"] else "")
    )
    if settings.stt_openai_api_key:
        oa = f"✅ {settings.stt_openai_model}" if not stt.openai_error else f"⚠️ xato «{stt.openai_error}» — Groq zaxira ishladi"
        stt_today += (
            f"\n• OpenAI STT: {oa} · bugun {st['openai']} ta · ~${st['openai_cost']:.2f}"
            + (f" · {st['fallback']} marta Groq'ga o'tildi" if st["fallback"] else "")
        )
    sent = alerts.last_sent()
    alert_line = (
        " · ".join(
            f"{k} {(v + TASHKENT_OFFSET):%d.%m %H:%M}" for k, v in sorted(sent.items())
        )
        or "yo'q"
    )

    return (
        "🎓 <b>AI ustoz — sarf va holat</b>\n\n"
        f"💰 <b>Anthropic sarfi</b> ({models_line})\n"
        f"• Bugun: <b>{u_today['calls']}</b> chaqiruv · <b>{_usd(u_today['cost'])}</b>\n"
        f"• 7 kun: {u_week['calls']} · {_usd(u_week['cost'])} "
        f"(kuniga o'rtacha {_usd(daily_avg)})\n"
        f"• 30 kun: {u_month['calls']} · {_usd(u_month['cost'])} "
        f"(chaqiruv o'rtacha {_usd(per_call)}, cache {cache_share}%)\n"
        f"• Jami: {u_all['calls']} · <b>{_usd(u_all['cost'])}</b>\n"
        f"• Prognoz: shu sur'atda oyiga ≈ <b>{_usd(daily_avg * 30)}</b>\n"
        f"• 30 kun bo'yicha: {by_feature}\n\n"
        "🗣 <b>Foydalanish</b>\n"
        f"• Bugun: <b>{t_today['total']}</b> javob (💬 {t_today['chat']} · 🎯 {t_today['mock']}) · "
        f"{t_today['users']} o'quvchi\n"
        f"• 7 kun: {t_week['total']} javob · {t_week['users']} o'quvchi · 🎤 ovozli {voice_pct}%\n"
        f"• Mock yakunlangan (30 kun): {mocks_month} · o'rtacha ball {round(mock_avg)}\n"
        f"• Limitlar: VIP {settings.tutor_daily_turns}/kun · bepul {settings.tutor_free_turns}/kun\n"
        f"{quality_line}{bad_lines}\n\n"
        "👑 <b>VIP</b>\n"
        f"• Faol: <b>{vip_active}</b> · 3 kun ichida tugaydi: {vip_expiring}\n"
        f"• Kutayotgan cheklar: <b>{pending}</b>\n"
        f"• Bu oy tasdiqlangan: {paid_n} ta ({auto_n} avto) · <b>{paid_fmt}</b> so'm\n"
        "• To'lov usuli: chek (kartaga o'tkazma + skrinshot)\n\n"
        "🔑 <b>Xizmatlar</b>\n"
        f"• Anthropic: {ai_ok}\n"
        f"• Ovoz (STT): {stt_state}\n"
        f"• STT bugun: {stt_today}\n"
        f"• Ogohlantirishlar: {alert_line}\n\n"
        "ℹ️ /payments /vip"
    )


# ─────────────────── Sarf va to'lov — har VIP bo'yicha (2026-12-02) ───────────────────

# Egasi: «90k bir oyga yetmayapti». /ustoz faqat umumiy $ ni ko'rsatadi — kim qancha AI ishlatgani va qancha
# to'lagani yonma-yon ko'rinmasdi. Bu hisobot har VIP (va oyna ichida to'lagan har kim) uchun AI sarfini so'mda
# to'lov bilan solishtiradi. Faqat Anthropic va Gemini (o'chirilgan, tarix) — server, STT kirmaydi.

VIP_LIST_MAX = 25
FREE_TOP = 5


def _som(x: float) -> str:
    return f"{round(x):,}".replace(",", " ")


def _feature_icon(feature: str) -> str:
    from services import ai_usage

    label = ai_usage.feature_label(feature)
    return label.split()[0] if label != feature else "•"  # noma'lum xususiyat — yorliq o'zi qaytadi


async def ai_cost_by_user(session: AsyncSession, since: datetime) -> dict[int | None, dict]:
    """{user_id: {"cost": $, "calls": n, "by": {feature: calls}}} — Anthropic (har qator o'z modeli narxida) va
    Gemini jonli suhbati (o'chirilgan; oyna ichidagi tarixiy sarf «gemini» xususiyati sifatida)."""
    from db.models import AiUsage, LiveSession
    from services import ai_usage

    out: dict[int | None, dict] = {}

    def slot(uid):
        return out.setdefault(uid, {"cost": 0.0, "calls": 0, "by": {}})

    rows = (
        await session.execute(
            select(
                AiUsage.user_id,
                AiUsage.feature,
                AiUsage.model,
                func.count(),
                func.coalesce(func.sum(AiUsage.tokens_in), 0),
                func.coalesce(func.sum(AiUsage.tokens_out), 0),
                func.coalesce(func.sum(AiUsage.cache_read), 0),
                func.coalesce(func.sum(AiUsage.cache_write), 0),
            )
            .where(AiUsage.created_at >= since)
            .group_by(AiUsage.user_id, AiUsage.feature, AiUsage.model)
        )
    ).all()
    for uid, feature, model, n, t_in, t_out, c_read, c_write in rows:
        s = slot(uid)
        usage = {"in": t_in, "out": t_out, "cache_read": c_read, "cache_write": c_write}
        s["cost"] += ai_usage.cost_usd(usage, model or "")
        s["calls"] += n
        s["by"][feature] = s["by"].get(feature, 0) + n

    live = (
        await session.execute(
            select(LiveSession.user_id, func.count(), func.coalesce(func.sum(LiveSession.cost_usd), 0.0))
            .where(LiveSession.created_at >= since)
            .group_by(LiveSession.user_id)
        )
    ).all()
    for uid, n, cost in live:
        s = slot(uid)
        s["cost"] += float(cost or 0)
        s["calls"] += n
        s["by"]["gemini"] = s["by"].get("gemini", 0) + n
    return out


async def cost_vs_payments(session: AsyncSession, days: int = 30, now: datetime | None = None) -> str:
    """`/vip_sarf [kun]` — har VIP (va oynada to'lagan har kim): AI sarfi so'mda va to'lov; bepul o'quvchilar
    sarfi; jami farq. Kurs — settings.usd_uzs."""
    from config import settings
    from db.models import LiveSession
    from services import billing

    now = now or utcnow()
    days = max(1, min(days, 365))
    since = now - timedelta(days=days)
    rate = settings.usd_uzs or 1

    costs = await ai_cost_by_user(session, since)

    paid_rows = (
        await session.execute(
            select(PaymentRequest.user_id, PaymentRequest.amount, PaymentRequest.decided_at, PaymentRequest.created_at)
            .where(PaymentRequest.status == "approved")
            .order_by(PaymentRequest.id)
        )
    ).all()
    paid_window: dict[int, int] = {}
    last_paid: dict[int, tuple[int, datetime | None]] = {}
    for uid, amount, decided, created in paid_rows:
        when = decided or created
        last_paid[uid] = (amount or 0, when)
        if when and when >= since:
            paid_window[uid] = paid_window.get(uid, 0) + (amount or 0)

    vip_users = (
        await session.execute(
            select(User).where(User.vip_until.is_not(None), User.vip_until > now, User.is_demo == 0)
        )
    ).scalars().all()
    missing = set(paid_window) - {u.id for u in vip_users}
    others = (
        (await session.execute(select(User).where(User.id.in_(missing)))).scalars().all() if missing else []
    )
    people = list(vip_users) + list(others)
    people_ids = {u.id for u in people}

    total_cost = sum(v["cost"] for v in costs.values())
    vip_cost = sum(costs.get(uid, {}).get("cost", 0.0) for uid in people_ids)
    anon_cost = costs.get(None, {}).get("cost", 0.0)
    free_cost = total_cost - vip_cost - anon_cost
    revenue = sum(paid_window.values())
    margin = revenue - total_cost * rate
    gemini_cost = float(
        (
            await session.execute(
                select(func.coalesce(func.sum(LiveSession.cost_usd), 0.0)).where(LiveSession.created_at >= since)
            )
        ).scalar_one()
        or 0
    )

    def money(usd: float) -> str:
        return f"{_usd(usd)} ≈ {_som(usd * rate)}"

    def uses(uid) -> str:
        by = costs.get(uid, {}).get("by", {})
        parts = [
            ("📞" if f == "gemini" else _feature_icon(f)) + f" {n}"
            for f, n in sorted(by.items(), key=lambda kv: -kv[1])
        ]
        return " ".join(parts) or "AI ishlatmagan"

    def line(u: User) -> tuple[float, str]:
        cost = costs.get(u.id, {}).get("cost", 0.0)
        cost_som = cost * rate
        status = f"{billing.vip_days_left(u)} kun" if billing.is_vip(u) else "VIP tugagan"
        if u.id in paid_window:
            paid = paid_window[u.id]
            mark = "✅" if cost_som < paid * 0.5 else ("⚠️" if cost_som <= paid else "❌")
            pay = f"to'lov <b>{_som(paid)}</b> {mark}"
        elif u.id in last_paid:
            amount, when = last_paid[u.id]
            pay = f"oxirgi to'lov {_som(amount)} ({(when + TASHKENT_OFFSET):%d.%m})" if when else "to'lagan"
        else:
            pay = "to'lovsiz (sinov/taklif/admin)"
        name = admin_show(u.name, u.username, u.tg_id)
        return cost, f"• {name} — {status} · AI {money(cost)} · {uses(u.id)} · {pay}"

    vip_lines = [text for _, text in sorted((line(u) for u in people), key=lambda x: -x[0])]
    extra = len(vip_lines) - VIP_LIST_MAX
    vip_lines = vip_lines[:VIP_LIST_MAX] + ([f"… yana {extra} ta"] if extra > 0 else [])

    free_ids = sorted(
        (uid for uid in costs if uid is not None and uid not in people_ids and costs[uid]["cost"] > 0),
        key=lambda uid: -costs[uid]["cost"],
    )
    top = free_ids[:FREE_TOP]
    free_users = (
        {u.id: u for u in (await session.execute(select(User).where(User.id.in_(top)))).scalars().all()}
        if top
        else {}
    )
    free_lines = [
        f"• {admin_show(free_users[uid].name, free_users[uid].username, free_users[uid].tg_id)} — "
        f"AI {money(costs[uid]['cost'])} · {uses(uid)}"
        for uid in top
        if uid in free_users
    ]

    per_vip = vip_cost / len(people) if people else 0.0
    sign = "+" if margin >= 0 else "−"
    split = f"  — VIP va to'laganlar ({len(people)}): {money(vip_cost)} · bepul o'quvchilar ({len(free_ids)}): {money(free_cost)}"
    if anon_cost:
        split += f" · egasiz: {money(anon_cost)}"
    lines = [
        f"💸 <b>Sarf va to'lov</b> · oxirgi {days} kun",
        f"Kurs: 1$ = {_som(rate)} so'm (.env USD_UZS)",
        "",
        "<b>Jami</b>",
        f"• AI sarfi: <b>{money(total_cost)}</b> so'm",
        split,
    ]
    if gemini_cost:
        lines.append(f"  — shundan Gemini (o'chirilgan, tarix): {money(gemini_cost)}")
    lines += [
        f"• To'lovlar: {len(paid_window)} kishi · <b>{_som(revenue)}</b> so'm",
        f"• Farq (to'lov − AI): <b>{sign}{_som(abs(margin))}</b> so'm",
        f"• Bir VIP o'rtacha: AI {money(per_vip)} so'm",
        "<i>Server va ovoz (STT) xarajati kirmaydi.</i>",
        "",
        f"<b>VIP va to'laganlar</b> ({len(people)}) — eng ko'p sarfdan",
        *(vip_lines or ["• yo'q"]),
        "",
        f"<b>Eng ko'p sarflagan bepul o'quvchilar</b> (top {FREE_TOP})",
        *(free_lines or ["• yo'q"]),
        "",
        "✅ AI to'lovning yarmidan kam · ⚠️ yarmidan ko'p · ❌ to'lovdan ko'p",
        "ℹ️ /vip_sarf 7 — boshqa davr · /ustoz — umumiy holat",
    ]
    return "\n".join(lines)
