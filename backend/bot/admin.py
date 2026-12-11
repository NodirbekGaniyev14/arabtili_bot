"""Admin bot buyruqlari — faqat ADMIN_ID uchun."""

import asyncio

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramRetryAfter
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

from config import settings
from db.models import User
from db.session import SessionLocal
from services import admin
from services import billing
from services import feedback as feedback_svc
from services.names import admin_show, esc

router = Router()

BOT_LINK = "https://t.me/JamalArabiy_bot"

# Do'stlarga taklif kampaniyasi (/taklif)
INVITE_TEXT = (
    "🕌 <b>Do'stlaringizni Arabiy'ga taklif qiling!</b>\n\n"
    "Arab tilini noldan o'rganish endi oson — Jamal 🐪 bilan kuniga "
    "10 daqiqa.\n\n"
    "<b>✅ Botda nima bor:</b>\n"
    "🔹 <b>223 ta dars</b> — A0 dan B2 gacha to'liq kurs\n"
    "🔹 <b>6000 so'z</b> lug'at bo'limi, har biri audio bilan\n"
    "🔹 🤖 <b>AI ustoz</b> — darajangizda suhbat mashqi, speaking, mock imtihon\n"
    "🔹 O'zak–vazn tahlili — bitta o'zakdan o'nlab so'z\n"
    "🔹 Aqlli takrorlash (SRS) — o'rgangan so'z unutilmaydi\n"
    "🔹 Har daraja oxirida imtihon va <b>sertifikat</b> 🎓\n"
    "🔹 Haftalik reyting, chellenj va yutuqlar 🏆\n"
    "🔹 O'qish matnlari, rol o'yin va yozuv mashqlari\n\n"
    "📣 Bir bosishda do'stingizga yuboring — birga o'rganish "
    "qiziqarliroq va natija tezroq keladi!\n\n"
    "<i>Asosiy darslar bepul. Telefon yoki planshet — istalgan qurilmadan "
    "ishlaydi.</i>\n\n"
    f"{BOT_LINK}\n\n"
    "👇 Quyidagi tugmani bosing"
)

def _is_admin(message: Message) -> bool:
    return bool(settings.admin_id) and message.from_user is not None and (
        message.from_user.id == settings.admin_id
    )


@router.message(Command("admin", "stats"))
async def cmd_admin(message: Message):
    if not _is_admin(message):
        return
    async with SessionLocal() as session:
        text = await admin.overview(session)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("digest"))
async def cmd_digest(message: Message):
    """Haftalik digest — o'tgan hafta (dushanba avtomatik keladi, bu qo'lda ko'rish)."""
    if not _is_admin(message):
        return
    from services import admin_digest

    async with SessionLocal() as session:
        text = await admin_digest.build(session)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("funnel"))
async def cmd_funnel(message: Message):
    if not _is_admin(message):
        return
    # K32: `/funnel A0` · `/funnel A0 14` (oxirgi 14 kunda kelganlar) · `/funnel a0-01` (dars ichida)
    from services import funnel

    target, days = funnel.parse_args((message.text or "").split()[1:])
    async with SessionLocal() as session:
        text = await funnel.report(session, target, days)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("vip_voronka", "vipvoronka", "vipfunnel"))
async def cmd_vip_funnel(message: Message):
    """K29: VIP sotuv voronkasi (paywall → sinov → chek → tasdiq). `/vip_voronka [kun]`."""
    if not _is_admin(message):
        return
    parts = (message.text or "").split(maxsplit=1)
    days = int(parts[1]) if len(parts) > 1 and parts[1].strip().isdigit() else 30
    async with SessionLocal() as session:
        text = await admin.vip_funnel(session, days)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("vip_sarf", "vipsarf", "sarf"))
async def cmd_vip_cost(message: Message):
    """Har VIP (va to'lagan har kim) bo'yicha AI sarfi so'mda va to'lov. `/vip_sarf [kun]` (standart 30)."""
    if not _is_admin(message):
        return
    parts = (message.text or "").split(maxsplit=1)
    days = int(parts[1]) if len(parts) > 1 and parts[1].strip().isdigit() else 30
    async with SessionLocal() as session:
        text = await admin.cost_vs_payments(session, days)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("retention"))
async def cmd_retention(message: Message):
    if not _is_admin(message):
        return
    async with SessionLocal() as session:
        text = await admin.retention(session)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("ratings"))
async def cmd_ratings(message: Message):
    if not _is_admin(message):
        return
    async with SessionLocal() as session:
        text = await admin.ratings_report(session)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("users"))
async def cmd_users(message: Message):
    if not _is_admin(message):
        return
    async with SessionLocal() as session:
        text = await admin.recent_users(session)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("user"))
async def cmd_user(message: Message):
    if not _is_admin(message):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().lstrip("-").isdigit():
        await message.answer(
            "Foydalanish: <code>/user &lt;telegram_id&gt;</code>\n"
            "Masalan: <code>/user 5000431126</code>",
            parse_mode="HTML",
        )
        return
    async with SessionLocal() as session:
        text = await admin.user_detail(session, int(parts[1].strip()))
    await message.answer(text, parse_mode="HTML")


async def _send_reply(bot: Bot, feedback_id: int, text: str) -> str:
    """Fikr egasiga anonim javob yuboradi. Natija — adminga ko'rsatiladigan matn."""
    async with SessionLocal() as session:
        row = await feedback_svc.load_with_user(session, feedback_id)
        if row is None:
            return f"❌ #F{feedback_id} topilmadi"
        fb, user = row
        try:
            await bot.send_message(
                user.tg_id, feedback_svc.reply_notice(fb, text), parse_mode="HTML"
            )
        except Exception as e:
            return f"❌ Yetkazilmadi (#F{feedback_id}): {e}"
        await feedback_svc.mark_replied(session, fb, text)
    return f"✅ Javob yuborildi — #F{feedback_id} ({user.name or user.tg_id})"


@router.message(Command("javob"))
async def cmd_javob(message: Message, bot: Bot):
    """/javob <fikr_id> <matn> — fikr egasiga anonim javob."""
    if not _is_admin(message):
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3 or not parts[1].strip().isdigit() or not parts[2].strip():
        await message.answer(
            "Foydalanish: <code>/javob &lt;fikr_id&gt; javob matni</code>\n"
            "Yoki fikr xabariga oddiy reply qiling.\n\n"
            "Javob faqat o'sha odamga boradi, sizning ismingiz ko'rsatilmaydi.",
            parse_mode="HTML",
        )
        return
    await message.answer(await _send_reply(bot, int(parts[1]), parts[2].strip()))


# DIQQAT: `.regexp()` matn BOSHIDAN qidiradi, `#F<id>` esa o'rtada turadi —
# shuning uchun `.contains()`. Aniq raqam handler ichida ajratiladi.
@router.message(F.reply_to_message.text.contains("#F"))
async def reply_to_feedback(message: Message, bot: Bot):
    """Admin fikr xabariga reply qilsa — o'sha odamga javob ketadi.

    Filtr faqat `#F` yorlig'i bor xabarlarga tushadi, shuning uchun
    boshqa replylar odatdagidek qayta ishlanadi.
    """
    if not _is_admin(message):
        return
    fb_id = feedback_svc.feedback_id_from_text(message.reply_to_message.text or "")
    text = (message.text or "").strip()
    if fb_id is None or not text:
        return
    await message.answer(await _send_reply(bot, fb_id, text))


async def _blast(bot: Bot, ids, text: str, **kwargs) -> tuple[int, int]:
    """Ro'yxatdagi hammaga yuboradi. Natija: (yuborildi, yetmadi).

    Telegram limitga urilsa (429) RetryAfter beradi — kutib bir marta
    qayta urinamiz, aks holda o'sha odam xabarsiz qoladi.
    """
    sent = failed = 0
    for tg_id in ids:
        for attempt in (1, 2):
            try:
                await bot.send_message(tg_id, text, **kwargs)
                sent += 1
                break
            except TelegramRetryAfter as e:
                if attempt == 2:
                    failed += 1
                    break
                await asyncio.sleep(e.retry_after + 1)
            except Exception:
                failed += 1  # bloklagan yoki chatni o'chirgan
                break
        await asyncio.sleep(0.05)  # Telegram limitidan oshmaslik uchun
    return sent, failed


@router.callback_query(F.data.startswith("fixed:"))
async def cb_issue_fixed(cb: CallbackQuery, bot: Bot):
    """K26: admin «✅ Tuzatildi» bosdi — o'quvchiga xabar (bildirishnomasi yoniq bo'lsa), fikr javobli."""
    if cb.from_user is None or cb.from_user.id != settings.admin_id:
        await cb.answer()
        return
    from services import notify_prefs

    try:
        fb_id = int((cb.data or "").split(":", 1)[1])
    except (IndexError, ValueError):
        await cb.answer()
        return
    async with SessionLocal() as session:
        row = await feedback_svc.load_with_user(session, fb_id)
        if row is None:
            await cb.answer("Topilmadi")
            return
        fb, user = row
        if fb.replied_at:
            await cb.answer("Allaqachon belgilangan")
            return
        sent = False
        if notify_prefs.enabled(user, "fixed") and user.tg_id > 0:
            try:
                await bot.send_message(user.tg_id, feedback_svc.fixed_notice(fb), parse_mode="HTML")
                sent = True
            except Exception:
                pass
        await feedback_svc.mark_replied(session, fb, "✅ Tuzatildi")
    await cb.answer("Belgilandi — o'quvchiga xabar ketdi" if sent else "Belgilandi (o'quvchi bu xabarni o'chirgan)")
    try:
        await cb.message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(
                    text="✅ Tuzatildi · " + ("xabar yuborildi" if sent else "xabarsiz"), callback_data=f"fixed:{fb_id}"
                )]]
            )
        )
    except Exception:
        pass


@router.message(Command("sorov"))
async def cmd_sorov(message: Message, bot: Bot):
    """So'rovnoma (K22.0): hammaga «fikringiz?» + tugmalar; `/sorov test` — faqat adminga ko'rish;
    `/sorov <matn>` — o'z matni bilan."""
    if not _is_admin(message):
        return
    from sqlalchemy import update

    from services import survey

    arg = (message.text or "").split(maxsplit=1)[1].strip() if len((message.text or "").split(maxsplit=1)) > 1 else ""
    if arg.lower() == "test":
        await message.answer(survey.text(), parse_mode="HTML", reply_markup=survey.kb())
        await message.answer("☝️ Shunday ko'rinadi. Hammaga yuborish: /sorov (yoki /sorov o'z matningiz)")
        return
    text = survey.text(arg)
    async with SessionLocal() as session:
        ids = await admin.all_real_tg_ids(session, "survey")
        await session.execute(update(User).where(User.is_demo == 0, User.tg_id != settings.admin_id).values(survey_pending=1))
        await session.commit()
    await message.answer(f"📤 So'rov {len(ids)} ta foydalanuvchiga yuborilmoqda… Javoblar shu chatga #F… bilan keladi, ro'yxat: /fikrlar")
    sent, failed = await _blast(bot, ids, text, parse_mode="HTML", reply_markup=survey.kb())
    await message.answer(f"✅ Yuborildi: {sent}\n❌ Yetib bormadi: {failed}")


@router.message(Command("zaxira"))
async def cmd_zaxira(message: Message, bot: Bot):
    """DB zaxira nusxasi hozir (K23.1): gzip hujjat shu chatga keladi."""
    if not _is_admin(message):
        return
    from services import backup

    wait = await message.answer("🗄 Zaxira olinmoqda… (bir necha soniya)")
    try:
        async with SessionLocal() as session:
            r = await backup.run(session, bot, manual=True)
    except Exception as e:
        await wait.edit_text(f"🔴 Zaxira olinmadi: {type(e).__name__}: {str(e)[:200]}")
        return
    info = r["info"]
    note = "hujjat yuborildi" if r["sent"] else "hujjat yuborilmadi (hajm/tarmoq) — serverda"
    await wait.edit_text(
        f"✅ Zaxira: {info.path.name} · {info.gz_size / 1024 / 1024:.1f} MB · quick_check {info.check} · {note}"
    )


@router.message(Command("oktagon"))
async def cmd_oktagon(message: Message):
    """Oktagon holati (K25.3): mavsum, joriy hafta jadvali, o'tgan davr g'oliblari."""
    if not _is_admin(message):
        return
    from services import battle as bt
    from services import battle_season as bs

    async with SessionLocal() as session:
        season = bs.season_info()
        week = await bs.week_summary(session, 0)
        last_w = await bs.past_awards(session, "week")
        last_s = await bs.past_awards(session, "season")
        top = await bt.top(session, 5)

    from services.names import show

    def _rows(items, key="points"):
        return "\n".join(
            f"{'🥇🥈🥉'[i] if i < 3 else f'{i + 1}.'} {show(x['name'])} — {x[key]}"
            + (f" ({x['wins']}/{x['games']})" if "games" in x else "")
            for i, x in enumerate(items)
        ) or "— bo'sh"

    await message.answer(
        f"⚔️ <b>Oktagon</b>\n\n"
        f"🗓 Mavsum: <b>{season['label']}</b> · {season['days_left']} kun qoldi "
        f"(yakunda ball {season['keep_pct']}% gacha tushadi)\n\n"
        f"📅 <b>Haftalik jadval</b> ({week['label']})\n{_rows(week['top'][:10])}\n"
        f"<i>G'olib e'lon qilinishi uchun kamida {week['min_players']} jangchi kerak · sovrin yo'q</i>\n\n"
        f"🏅 <b>Mavsum reytingi</b>\n{_rows(top)}\n\n"
        f"🏅 O'tgan hafta: " + (" · ".join(f"{show(x['name'])} ({x['points']})" for x in last_w) or "—") + "\n"
        f"🏆 O'tgan mavsum: " + (" · ".join(f"{show(x['name'])} ({x['points']})" for x in last_s) or "—"),
        parse_mode="HTML",
    )


@router.message(Command("javoblar"))
async def cmd_javoblar(message: Message):
    """Rad etilgan yozma javoblar (#F70).

    /javoblar · /javoblar yangi 40 — oxirgi deploydan beri (tekshiruv yangilangach nima qolganini ko'rish uchun)
    /javoblar 27.09 [n] — shu kundan beri (Toshkent vaqti)
    /javoblar 7 [n] — oxirgi 7 kun
    """
    if not _is_admin(message):
        return
    import re

    from services import answer_log, deploy_notify

    parts = (message.text or "").split()[1:]
    arg = parts[0] if parts else ""
    top_arg = parts[1] if len(parts) > 1 else ""
    days, since, label = 30, None, None
    async with SessionLocal() as session:
        if re.fullmatch(r"\d{1,2}\.\d{1,2}", arg):
            since = answer_log.since_local_date(arg)
            if since is None:
                await message.answer("Sana noto'g'ri. Masalan: /javoblar 27.09")
                return
            label = f"{arg} dan beri"
        elif arg.isdigit():
            days = min(max(int(arg), 1), 365)
        else:  # argumentsiz yoki «/javoblar yangi 40» — oxirgi deploydan beri
            since = await deploy_notify.last_deploy_at(session)
            if since:
                label = f"oxirgi deploydan beri ({since + answer_log.TASHKENT:%d.%m %H:%M})"
            else:
                label = "30 kun (deploy vaqti hali yozilmagan)"
        top = int(top_arg) if top_arg.isdigit() else 25
        rep = await answer_log.report(
            session, days=days, top=min(max(top, 1), 40), since=since, label=label or f"{days} kun"
        )
    # Qator chegarasida bo'lamiz — <b>…</b> teg o'rtasidan kesilmasin
    chunk = ""
    for line in answer_log.report_text(rep).split("\n"):
        if chunk and len(chunk) + len(line) + 1 > 3900:
            await message.answer(chunk, parse_mode="HTML")
            chunk = ""
        chunk = f"{chunk}\n{line}" if chunk else line
    if chunk:
        await message.answer(chunk, parse_mode="HTML")


@router.message(Command("fikrlar"))
async def cmd_fikrlar(message: Message):
    """So'rov javoblari ro'yxati: /fikrlar [n]."""
    if not _is_admin(message):
        return
    from sqlalchemy import func

    from db.models import Feedback
    from services import survey

    parts = (message.text or "").split()
    n = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
    async with SessionLocal() as session:
        rows = await survey.responses(session, min(max(n, 1), 100))
        total = int((await session.execute(select(func.count()).select_from(Feedback).where(Feedback.source == survey.SOURCE))).scalar() or 0)
    text = survey.responses_text(rows, total)
    for i in range(0, len(text), 3900):
        await message.answer(text[i:i + 3900], parse_mode="HTML")


VIP_KEEP_TG = 6519846998  # 2026-11-28 egasi: VIP faqat shu foydalanuvchida, 30 kun
VIP_KEEP_DAYS = 30


@router.message(Command("vip_tozalash"))
async def cmd_vip_reset(message: Message):
    """`/vip_tozalash` — kimdan VIP olinadi (ko'rish); `/vip_tozalash tasdiq` — bajarish (zaxira JSON bilan)."""
    if not _is_admin(message):
        return
    from services import billing

    apply = ((message.text or "").split(maxsplit=1) + [""])[1].strip().lower() == "tasdiq"
    async with SessionLocal() as session:
        res = await billing.reset_vip(session, VIP_KEEP_TG, VIP_KEEP_DAYS, apply=apply)
    remove, keep = res["remove"], res["keep"]
    paid = [u for u, p in remove if p]
    keep_line = (
        f"✅ Qoladi: <b>{esc(keep.name or '—')}</b> (<code>{VIP_KEEP_TG}</code>) — {VIP_KEEP_DAYS} kun"
        if keep is not None
        else f"⚠️ <code>{VIP_KEEP_TG}</code> bazada topilmadi — botga /start bosgandan keyin qayta yuboring"
    )
    head = "🧹 <b>VIP olib tashlandi</b>" if apply else "🧹 <b>VIP tozalash — ko'rish</b>"
    lines = [head, "", f"{'Olindi' if apply else 'Olinadi'}: <b>{len(remove)}</b> kishi"]
    if paid:
        lines.append(f"⚠️ Ulardan {len(paid)} tasi oxirgi 100 kunda TO'LAGAN: " + ", ".join(esc(u.name or str(u.tg_id)) for u in paid[:10]))
    lines += [keep_line, ""]
    if apply:
        lines.append(f"Zaxira (qaytarish uchun): <code>{esc(res['backup'] or '')}</code>")
    else:
        lines.append("Bajarish: <code>/vip_tozalash tasdiq</code> · o'quvchilarga xabar yuborilmaydi")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("yil", "year"))
async def cmd_year(message: Message, bot: Bot):
    """K43 «Mening 2026 yilim»: `/yil` — kimga boradi + namuna (faqat sizga); `yubor` — hammaga; `natija` — natija."""
    if not _is_admin(message):
        return
    from db.models import utcnow
    from services import comeback, year_review

    arg = ((message.text or "").split(maxsplit=1) + [""])[1].strip().lower()
    async with SessionLocal() as session:
        if arg in ("natija", "result"):
            await message.answer(await year_review.results_text(session), parse_mode="HTML")
            return
        n = len(await year_review.audience(session))
        if arg in ("yubor", "send"):
            if not comeback.in_send_hours(utcnow()):
                await message.answer(
                    f"⏰ Faqat kunduzi {comeback.SEND_FROM}:00–{comeback.SEND_TO}:00 (Toshkent) — kechasi xabar bloklashga undaydi."
                )
                return
            if not n:
                await message.answer("Hozir xabar oladigan o'quvchi yo'q (hammasi olgan yoki ochib bo'lgan).")
                return
            started = year_review.start_background(bot, message.chat.id)
            await message.answer(
                f"🚀 Boshlandi: {n} kishiga yuborilmoqda. Tugagach hisobot keladi." if started else "Yuborish allaqachon ketyapti."
            )
            return
        me = (await session.execute(select(User).where(User.tg_id == message.from_user.id))).scalar_one_or_none()
        if me is not None:
            await year_review.sample_for_admin(session, bot, me)
        hours = "" if comeback.in_send_hours(utcnow()) else (
            f"\n⏰ Hozir yuborilmaydi — faqat {comeback.SEND_FROM}:00–{comeback.SEND_TO}:00 (Toshkent)."
        )
        await message.answer(
            f"🎁 <b>«Mening {year_review.YEAR} yilim» xabari</b>\n\n"
            f"Oladi: <b>{n}</b> kishi — bu yil XP olgan, «Ilova yangiliklari» yoqilgan, hali olmagan va ilovada "
            f"ochmagan. Har kimga bir marta.{hours}\n\n"
            "Yuborish: <code>/yil yubor</code> · Natija: <code>/yil natija</code>",
            parse_mode="HTML",
        )


@router.message(Command("qaytarish", "comeback"))
async def cmd_comeback(message: Message, bot: Bot):
    """K34 qaytish kampaniyasi: `/qaytarish` — kim tushadi + namuna; `yubor` — yuborish; `natija` — natija."""
    if not _is_admin(message):
        return
    from services import comeback

    arg = ((message.text or "").split(maxsplit=1) + [""])[1].strip().lower()
    async with SessionLocal() as session:
        if arg in ("natija", "result"):
            await message.answer(await comeback.results_text(session), parse_mode="HTML")
            return
        if arg in ("qayta", "retry"):
            from db.models import utcnow

            if not comeback.in_send_hours(utcnow()):
                await message.answer(f"⏰ Faqat kunduzi {comeback.SEND_FROM}:00–{comeback.SEND_TO}:00 (Toshkent).")
                return
            started = comeback.start_background(bot, message.chat.id, retry=True)
            await message.answer(
                "🔁 Yetmagan takliflar qayta yuborilmoqda — bloklaganlarga baribir yetmaydi, faqat aniqlanadi. Tugagach hisobot."
                if started else "Yuborish allaqachon ketyapti."
            )
            return
        if arg in ("yubor", "send"):
            from db.models import utcnow

            if not comeback.in_send_hours(utcnow()):
                await message.answer(
                    f"⏰ Faqat kunduzi {comeback.SEND_FROM}:00–{comeback.SEND_TO}:00 (Toshkent) — kechasi xabar bloklashga undaydi."
                )
                return
            n = len((await comeback.audience(session))["users"])
            if not n:
                await message.answer("Hozir mos o'quvchi yo'q.")
                return
            started = comeback.start_background(bot, message.chat.id)
            await message.answer(
                f"🚀 Boshlandi: {n} kishiga yuborilmoqda. Tugagach hisobot keladi." if started else "Yuborish allaqachon ketyapti."
            )
            return
        await comeback.sample_for_admin(session, bot, message.chat.id)
        await message.answer(await comeback.preview_text(session), parse_mode="HTML")


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, bot: Bot):
    if not _is_admin(message):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer(
            "Foydalanish: <code>/broadcast xabar matni</code>\n"
            "Barcha foydalanuvchilarga yuboriladi.",
            parse_mode="HTML",
        )
        return

    text = parts[1].strip()
    async with SessionLocal() as session:
        ids = await admin.all_real_tg_ids(session, "news")

    await message.answer(f"📤 {len(ids)} ta foydalanuvchiga yuborilmoqda...")
    sent, failed = await _blast(bot, ids, text)
    await message.answer(
        f"✅ Yuborildi: {sent}\n❌ Yetib bormadi: {failed}"
    )


def _personal_invite(user: User, st: dict) -> tuple[str, InlineKeyboardMarkup]:
    """Shaxsiy taklif kartasi: havola, statistika, ulashish tugmasi."""
    from services import referral

    text = (
        "👥 <b>Do'stingizni taklif qiling — ikkalangizga 3 kun VIP!</b>\n\n"
        "Do'stingiz shu havola bilan kirib birinchi darsni tugatsa, sizga ham, unga ham "
        f"<b>{referral.REF_DAYS} kun VIP</b> (🤖 AI ustoz, 🎤 speaking, 🎯 mock) qo'shiladi.\n\n"
        f"🔗 Havolangiz:\n<code>{st['link']}</code>\n\n"
        f"📊 Taklif qilingan: <b>{st['invited']}</b> · mukofot: <b>{st['rewarded']}</b> · "
        f"olingan VIP: <b>{st['days_earned']} kun</b>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="👥 Do'stlarga ulashish", url=st["share_url"])]]
    )
    return text, kb


@router.message(Command("taklif"))
async def cmd_taklif(message: Message):
    """Hamma uchun: shaxsiy taklif havolasi + statistika (K18.1)."""
    if message.from_user is None:
        return
    from services import referral

    tg = message.from_user
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.tg_id == tg.id))
        ).scalar_one_or_none()
        if user is None:
            user = User(tg_id=tg.id, name=tg.first_name or "", username=tg.username or "")
            session.add(user)
            await session.commit()
            await session.refresh(user)
        st = await referral.stats(session, user)
    text, kb = _personal_invite(user, st)
    await message.answer(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)


@router.message(Command("taklif_yubor"))
async def cmd_taklif_yubor(message: Message, bot: Bot):
    """Admin: hammaga SHAXSIY taklif kartasini yuboradi.
    `/taklif_yubor test` — faqat adminning o'ziga namuna."""
    if not _is_admin(message):
        return
    from services import referral

    parts = (message.text or "").split(maxsplit=1)
    test = len(parts) > 1 and parts[1].strip().lower() == "test"
    async with SessionLocal() as session:
        users = (
            await session.execute(select(User).where(User.is_demo == 0))
        ).scalars().all()
        if test:
            users = [u for u in users if u.tg_id == settings.admin_id]
        else:
            from services import notify_prefs

            users = [u for u in users if notify_prefs.enabled(u, "news")]  # K26: «Ilova yangiliklari» o'chirilgan
        cards = [(u.tg_id, await referral.stats(session, u), u) for u in users]

    await message.answer(f"📤 {len(cards)} ta foydalanuvchiga yuborilmoqda...")
    sent = failed = 0
    for tg_id, st, u in cards:
        text, kb = _personal_invite(u, st)
        text = INVITE_TEXT + "\n\n" + text
        for attempt in (1, 2):
            try:
                await bot.send_message(
                    tg_id, text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True
                )
                sent += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after)
                if attempt == 2:
                    failed += 1
            except Exception:
                failed += 1
                break
        await asyncio.sleep(0.05)
    await message.answer(f"✅ Yuborildi: {sent}\n❌ Yetib bormadi: {failed}")


# ─────────────────── VIP to'lovlari (K17.2) ───────────────────


def _is_admin_cb(cb: CallbackQuery) -> bool:
    return bool(settings.admin_id) and cb.from_user is not None and (
        cb.from_user.id == settings.admin_id
    )


@router.callback_query(F.data.startswith("pay:"))
async def cb_payment(cb: CallbackQuery, bot: Bot):
    """Chek ostidagi tugmalar: pay:ok:<id>:<kun> yoki pay:no:<id>[:<sabab>] (sabab: low | blur | none)."""
    if not _is_admin_cb(cb):
        await cb.answer("Faqat admin", show_alert=True)
        return
    parts = (cb.data or "").split(":")
    action, req_id = parts[1], int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    days = int(parts[3]) if action == "ok" and len(parts) > 3 and parts[3].isdigit() else 0
    reason = parts[3] if action == "no" and len(parts) > 3 and parts[3] in billing.REJECT_REASONS else ""

    async with SessionLocal() as session:
        row = await billing.load_request(session, req_id)
        if row is None:
            await cb.answer("So'rov topilmadi", show_alert=True)
            return
        req, user = row
        if req.status != "pending":
            await cb.answer(f"Allaqachon: {req.status}", show_alert=True)
            return
        if action == "ok" and days > 0:
            until = await billing.approve(session, req, user, days)
            result = f"✅ Tasdiqlandi — {days} kun, {until:%d.%m.%Y} gacha"
            user_text = billing.user_approved_text(days, until)
        else:
            await billing.reject(session, req, reason)
            result = "❌ Rad etildi" + (f" — {billing.REJECT_REASONS[reason][2:]}" if reason else "")
            user_text = billing.user_rejected_text(reason, req.amount)
        tg_id = user.tg_id

    # K29: rad etilgan xaridor yo'qolmasin — xabar ostida to'g'ridan-to'g'ri «qayta yuborish» tugmasi
    markup = None
    if action != "ok" and reason in ("low", "blur"):
        from services.vip_reminders import paywall_keyboard

        markup = paywall_keyboard("🔁 Chekni qayta yuborish")
    try:
        await bot.send_message(tg_id, user_text, parse_mode="HTML", reply_markup=markup)
    except Exception:
        result += " (foydalanuvchiga xabar yetmadi)"

    # Tugmalarni olib tashlab, natijani chek ostiga yozamiz
    try:
        caption = (cb.message.caption or "") if cb.message else ""
        await cb.message.edit_caption(
            caption=f"{caption}\n\n<b>{result}</b>", parse_mode="HTML", reply_markup=None
        )
    except Exception:
        pass
    await cb.answer(result)


@router.message(Command("ustoz", "tutor_stats"))
async def cmd_ustoz(message: Message):
    """AI ustoz: Anthropic sarfi ($), foydalanish, VIP, xizmatlar holati."""
    if not _is_admin(message):
        return
    async with SessionLocal() as session:
        text = await admin.tutor_report(session)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("tekshir", "diag"))
async def cmd_tekshir(message: Message):
    """Tizim tekshiruvi: kalitlar jonli (Anthropic, Groq, edge-tts), DB, webapp, fon halqalari."""
    if not _is_admin(message):
        return
    wait = await message.answer("🩺 Tekshirilmoqda… (10–20 soniya)")
    from services import diag

    try:
        text = await diag.run_all()
    except Exception as e:
        text = f"❌ Tekshiruv buzildi: {e!r}"
    try:
        await wait.edit_text(text, parse_mode="HTML")
    except Exception:
        await message.answer(text, parse_mode="HTML")


@router.message(Command("payments"))
async def cmd_payments(message: Message):
    """Tekshirilmagan cheklar ro'yxati. `/payments rad` — so'nggi 30 kunda RAD etilganlar (ular bilan bog'lanish)."""
    if not _is_admin(message):
        return
    if "rad" in (message.text or "").lower().split()[1:]:
        async with SessionLocal() as session:
            rej = await billing.rejected_recent(session)
        if not rej:
            await message.answer("✅ So'nggi 30 kunda rad etilgan chek yo'q.")
            return
        out = ["🚫 <b>Rad etilgan cheklar (30 kun)</b> — to'lamoqchi bo'lgan odamlar, shaxsan yozing:\n"]
        for req, user in rej:
            uname = f"@{user.username}" if user.username else "—"
            why = billing.REJECT_REASONS.get(req.reject_reason, "❌ sababi yozilmagan")[2:]
            amount = f"{req.amount:,}".replace(",", " ")
            out.append(
                f"#{req.id} · {admin_show(user.name, user.username, user.tg_id)} ({esc(uname)}) · ID <code>{user.tg_id}</code> · "
                f"{amount} so'm · {why} · {req.created_at:%d.%m %H:%M}"
            )
        await message.answer("\n".join(out), parse_mode="HTML")
        return
    async with SessionLocal() as session:
        rows = await billing.pending_list(session)
    if not rows:
        await message.answer("✅ Kutayotgan chek yo'q.")
        return
    lines = ["💳 <b>Kutayotgan cheklar:</b>\n"]
    for req, user in rows:
        uname = f"@{user.username}" if user.username else "—"
        lines.append(
            f"#{req.id} · {admin_show(user.name, user.username, user.tg_id)} ({esc(uname)}) · ID <code>{user.tg_id}</code> · "
            f"{billing.PLANS.get(req.plan, {}).get('title', req.plan)} · "
            f"{req.created_at:%d.%m %H:%M}"
        )
    lines.append("\nQo'lda berish: <code>/vip &lt;telegram_id&gt; &lt;kun&gt;</code>")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("vip"))
async def cmd_vip(message: Message, bot: Bot):
    """`/vip <tg_id> <kun>` — VIP beradi/uzaytiradi; `/vip <tg_id> off` — o'chiradi."""
    if not _is_admin(message):
        return
    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].lstrip("-").isdigit():
        await message.answer(
            "Foydalanish:\n<code>/vip 5000431126 30</code> — 30 kun VIP\n"
            "<code>/vip 5000431126 off</code> — o'chirish",
            parse_mode="HTML",
        )
        return
    tg_id = int(parts[1])
    arg = parts[2].lower()

    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.tg_id == tg_id))
        ).scalar_one_or_none()
        if user is None:
            await message.answer(f"❌ <code>{tg_id}</code> topilmadi.", parse_mode="HTML")
            return
        if arg == "off":
            user.vip_until = None
            await session.commit()
            await message.answer(f"VIP o'chirildi: {user.name or tg_id}")
            return
        if not arg.isdigit() or int(arg) <= 0:
            await message.answer("Kun soni butun son bo'lsin (masalan 30).")
            return
        days = int(arg)
        until = billing.grant(user, days)
        await session.commit()
        name = user.name or str(tg_id)

    try:
        await bot.send_message(tg_id, billing.user_approved_text(days, until), parse_mode="HTML")
        note = ""
    except Exception:
        note = " (foydalanuvchiga xabar yetmadi)"
    await message.answer(f"👑 {name}: VIP {until:%d.%m.%Y} gacha{note}")


# ─────────── Sharhlar (testimonials) — rozilik bilan (K17.7) ───────────
# Admin fikrni tanlaydi (/sharh <fikr_id>) → bot fikr egasidan ruxsat so'raydi
# → ✅ bo'lsa paywall'dagi «O'quvchilar» bo'limiga tushadi (services/billing).


def _consent_kb(fb_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="✅ Ha, ko'rsating", callback_data=f"tst:ok:{fb_id}"),
            InlineKeyboardButton(text="❌ Yo'q", callback_data=f"tst:no:{fb_id}"),
        ]]
    )


@router.message(Command("sharh"))
async def cmd_sharh(message: Message, bot: Bot):
    """`/sharh <fikr_id>` — fikr egasidan ilovada ko'rsatishga rozilik so'raydi;
    `/sharh off <id>` — sharhni yashiradi."""
    if not _is_admin(message):
        return
    parts = (message.text or "").split()
    if len(parts) >= 3 and parts[1].lower() == "off" and parts[2].isdigit():
        from db.models import Testimonial

        async with SessionLocal() as session:
            t = await session.get(Testimonial, int(parts[2]))
            if t is None:
                await message.answer("❌ Bunday sharh yo'q.")
                return
            t.published = 0
            await session.commit()
        await message.answer(f"Sharh #{parts[2]} yashirildi.")
        return
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer(
            "Foydalanish:\n<code>/sharh 12</code> — #F12 fikr egasidan rozilik so'rash\n"
            "<code>/sharh off 3</code> — 3-sharhni yashirish\n<code>/sharhlar</code> — ro'yxat",
            parse_mode="HTML",
        )
        return
    fb_id = int(parts[1])
    async with SessionLocal() as session:
        row = await feedback_svc.load_with_user(session, fb_id)
    if row is None:
        await message.answer(f"❌ #F{fb_id} topilmadi.")
        return
    fb, user = row
    text = (
        "🙏 <b>Fikringiz uchun rahmat!</b>\n\n"
        f"<blockquote>{feedback_svc.esc(fb.text[:300])}</blockquote>\n"
        "Shu fikringizni ilovaning VIP sahifasida boshqa o'quvchilarga ko'rsatsak "
        f"maylimi? Ismingiz «{feedback_svc.esc(user.name or 'O\'quvchi')}» va darajangiz "
        "ko'rinadi, boshqa ma'lumot yo'q."
    )
    try:
        await bot.send_message(user.tg_id, text, parse_mode="HTML", reply_markup=_consent_kb(fb_id))
    except Exception as e:
        await message.answer(f"❌ So'rov yetmadi: {e}")
        return
    await message.answer(f"✅ Rozilik so'rovi yuborildi — #F{fb_id} ({user.name or user.tg_id})")


@router.callback_query(F.data.startswith("tst:"))
async def cb_testimonial(cb: CallbackQuery, bot: Bot):
    """Fikr egasining javobi: ✅ — sharh nashr etiladi, ❌ — yo'q."""
    from db.models import Plan, Testimonial

    from bot.callbacks import from_real_button

    parts = (cb.data or "").split(":")
    if len(parts) != 3 or parts[1] not in ("ok", "no") or not parts[2].isdigit():
        await cb.answer()
        return
    # K37: sharh FAQAT admin `/sharh` bilan so'ragan xabardagi tugmadan e'lon qilinadi — ilgari o'zgartirilgan
    # Telegram mijozi istalgan xabarga «tst:ok:<o'z fikri>» yuborib, matnini VIP sahifasida hammaga chiqara olardi
    if not from_real_button(cb):
        await cb.answer("Bu tugma eskirgan.", show_alert=True)
        return
    action, fb_id = parts[1], int(parts[2])
    async with SessionLocal() as session:
        row = await feedback_svc.load_with_user(session, fb_id)
        if row is None or cb.from_user is None or row[1].tg_id != cb.from_user.id:
            await cb.answer("Bu so'rov sizga tegishli emas.", show_alert=True)
            return
        fb, user = row
        if action == "ok":
            exists = (
                await session.execute(
                    select(Testimonial.id).where(Testimonial.feedback_id == fb_id).limit(1)
                )
            ).scalar_one_or_none()
            if exists is None:
                level = (
                    await session.execute(
                        select(Plan.level).where(Plan.user_id == user.id).order_by(Plan.id.desc()).limit(1)
                    )
                ).scalar_one_or_none() or ""
                session.add(
                    Testimonial(
                        user_id=user.id, feedback_id=fb_id, name=(user.name or "O'quvchi")[:64],
                        level=level, text=fb.text.strip()[:400],
                    )
                )
                await session.commit()
            done_text = "✅ Rahmat! Fikringiz ilovada ko'rsatiladi."
        else:
            done_text = "Tushunarli — fikringiz ko'rsatilmaydi. Rahmat!"
    await cb.answer()
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
        await cb.message.answer(done_text)
    except Exception:
        pass
    if settings.admin_id:
        try:
            await bot.send_message(
                settings.admin_id,
                f"{'✅' if action == 'ok' else '❌'} Sharh #F{fb_id}: {user.name or user.tg_id} "
                f"{'rozi' if action == 'ok' else 'rad etdi'}.",
            )
        except Exception:
            pass


@router.message(Command("sharhlar"))
async def cmd_sharhlar(message: Message):
    """Nashr etilgan sharhlar ro'yxati."""
    if not _is_admin(message):
        return
    from db.models import Testimonial

    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Testimonial).where(Testimonial.published == 1).order_by(Testimonial.id.desc())
            )
        ).scalars().all()
    if not rows:
        await message.answer("Hali sharh yo'q. Fikr xabaridagi #F raqami bilan: /sharh <id>")
        return
    lines = ["⭐ <b>Sharhlar (paywall):</b>\n"]
    for t in rows:
        lines.append(f"#{t.id} · {feedback_svc.esc(t.name)} ({t.level or '—'}): {feedback_svc.esc(t.text[:80])}")
    lines.append("\nYashirish: <code>/sharh off &lt;id&gt;</code>")
    await message.answer("\n".join(lines), parse_mode="HTML")
