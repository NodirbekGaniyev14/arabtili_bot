import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Windows konsoli ba'zan cp1251 bo'ladi — emoji/arabcha belgilarda
# UnicodeEncodeError bermasligi uchun UTF-8 ga o'tkazamiz
for stream in (sys.stdout, sys.stderr):
    if stream and hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

from aiogram import Bot, Dispatcher
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    MenuButtonWebApp,
    WebAppInfo,
)
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.articles import router as articles_router
from api.year import router as year_router
from api.exam import router as exam_router
from api.lugat import router as lugat_router
from api.battle import router as battle_router
from api.pay import router as pay_router
from api.share import router as share_router
from api.routes import router as api_router
from api.v2 import router as api_v2_router
from bot.admin import router as admin_router
from bot.handlers import router as bot_router
from config import settings


async def _setup_commands(bot: Bot):
    # Hammaga ko'rinadigan buyruq
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Botni ishga tushirish"),
            BotCommand(command="taklif", description="👥 Do'st taklif qil — 3 kun VIP"),
            BotCommand(command="hisobot", description="🗣 Haftalik speaking hisobotim"),
            BotCommand(command="fikr", description="💬 Fikr bildirish"),
        ],
        scope=BotCommandScopeDefault(),
    )
    # Admin buyruqlari — faqat admin chatida ko'rinadi
    if settings.admin_id:
        await bot.set_my_commands(
            [
                BotCommand(command="admin", description="📊 Statistika paneli"),
                BotCommand(command="digest", description="📊 Haftalik digest (o'tgan hafta)"),
                BotCommand(command="funnel", description="📉 Voronka (drop-off)"),
                BotCommand(command="retention", description="📈 Retentsiya (D1/D7/D30)"),
                BotCommand(command="ratings", description="⭐ Dars baholari va fikrlar"),
                BotCommand(command="users", description="👥 Oxirgi foydalanuvchilar"),
                BotCommand(command="user", description="👤 Foydalanuvchi ma'lumoti"),
                BotCommand(command="qaytarish", description="↩️ Qaytish kampaniyasi (jim o'quvchilar)"),
                BotCommand(command="yil", description="🎁 «Mening 2026 yilim» xabari (namuna / yubor / natija)"),
                BotCommand(command="broadcast", description="📤 Hammaga xabar"),
                BotCommand(command="sorov", description="📋 So'rovnoma: hammadan fikr (test — ko'rish)"),
                BotCommand(command="fikrlar", description="📋 So'rov javoblari"),
                BotCommand(command="javoblar", description="📝 Rad etilgan yozma javoblar (soxta-salbiy)"),
                BotCommand(command="taklif_yubor", description="👥 Hammaga shaxsiy taklif kartasi"),
                BotCommand(command="taklif", description="👥 O'z taklif havolam"),
                BotCommand(command="hisobot", description="🗣 Haftalik speaking hisobotim"),
                BotCommand(command="ustoz", description="🎓 AI ustoz: sarf ($), VIP, holat"),
                BotCommand(command="vip_sarf", description="💸 Har VIP: AI sarfi va to'lov (so'mda)"),
                BotCommand(command="tekshir", description="🩺 Tizim tekshiruvi (kalitlar jonli)"),
                BotCommand(command="zaxira", description="🗄 DB zaxira nusxasi hozir (hujjat keladi)"),
                BotCommand(command="payments", description="💳 Kutayotgan cheklar"),
                BotCommand(command="vip", description="👑 VIP berish/olib tashlash"),
                BotCommand(command="sharh", description="⭐ Fikrni sharh sifatida so'rash"),
                BotCommand(command="sharhlar", description="⭐ Nashr etilgan sharhlar"),
                BotCommand(command="start", description="Botni ishga tushirish"),
            ],
            scope=BotCommandScopeChat(chat_id=settings.admin_id),
        )

# Prod rejimda React build shu yerdan xizmat qilinadi
WEBAPP_DIST = Path(__file__).resolve().parent.parent / "webapp" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    from db.session import init_db

    await init_db()

    from config import dev_auth_active

    if dev_auth_active():
        print(
            "🔓 DEV_AUTH YOQILGAN — imzo tekshiruvi o'chiq! "
            "Bu faqat lokal ishlab chiqish uchun."
        )
    elif settings.dev_auth:
        print(
            "ℹ️  DEV_AUTH=1, lekin BOT_TOKEN mavjud — imzo tekshiruvi "
            "kuchda qoldi (xavfsiz)."
        )

    # Daraja o'sishi K10'da qo'shildi — undan oldin imtihondan o'tganlarni
    # bir marta to'g'ri darajaga ko'taramiz.
    try:
        from db.session import SessionLocal
        from services.exam import backfill_levels

        async with SessionLocal() as _s:
            n = await backfill_levels(_s)
            if n:
                print(f"📈 {n} ta foydalanuvchining darajasi to'g'rilandi")
    except Exception as e:
        print(f"Daraja to'g'rilash xatosi: {e!r}")

    polling_task = None
    reminder_task = None
    weekly_task = None
    vip_task = None
    report_task = None
    writing_task = None
    winback_task = None
    day2_task = None
    backup_task = None
    season_task = None
    bot = None
    if settings.bot_token:
        from services.reminders import reminder_loop
        from services.weekly import weekly_loop

        bot = Bot(token=settings.bot_token)
        app.state.bot = bot  # sertifikat yuborish uchun
        dp = Dispatcher()
        dp.include_router(admin_router)  # admin buyruqlari birinchi
        dp.include_router(bot_router)
        await _setup_commands(bot)
        from bot.branding import setup_branding

        await setup_branding(bot)
        # Menu tugmasi — versiyali URL: har deploy'da telefon WebView'i yangi
        # index.html oladi (aks holda eski build keshda qolib ketadi)
        from services.deploy_notify import webapp_url_versioned

        url = webapp_url_versioned()
        if url.startswith("https://"):
            try:
                await bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(text="Arabiy", web_app=WebAppInfo(url=url))
                )
            except Exception as e:
                print(f"Menu tugmasi yangilanmadi: {e!r}")
        # FastAPI bilan bitta processda polling
        polling_task = asyncio.create_task(
            dp.start_polling(bot, handle_signals=False)
        )
        # Kunlik eslatma fon vazifasi
        reminder_task = asyncio.create_task(reminder_loop(bot))
        # Haftalik reyting: dushanba yakuni + o'rin kuzatuvi
        weekly_task = asyncio.create_task(weekly_loop(bot))
        # VIP muddati / chegirma taymeri / admin chek ro'yxati eslatmalari
        from services.vip_reminders import vip_loop

        vip_task = asyncio.create_task(vip_loop(bot))
        # Haftalik speaking hisoboti — dushanba kunduzi (K18.4)
        from services.speaking_report import report_loop

        report_task = asyncio.create_task(report_loop(bot))
        # Yozuv mashqi eslatmasi — 2 kunda bir, yangi matn kuni (K19.2)
        from services import writing_reminder

        writing_task = asyncio.create_task(writing_reminder.loop(bot))
        # Qaytarish ketma-ketligi — 3/7/30 kun jim yurganlarga (K20.1)
        from services import winback

        winback_task = asyncio.create_task(winback.loop(bot))
        # Yangi foydalanuvchi 2-kun xabari (K20.4)
        from services import first_day

        day2_task = asyncio.create_task(first_day.loop(bot))
        # Kunlik DB zaxira nusxasi — 03:00 Toshkent, adminga hujjat (K23.1)
        from services import backup

        backup_task = asyncio.create_task(backup.loop(bot))
        # Oktagon: haftalik sovrin + oylik mavsum yakuni (K25.3)
        from services import battle_season

        season_task = asyncio.create_task(battle_season.loop(bot))
        # /tekshir — fon halqalari holati
        from services import diag

        for _name, _task in (
            ("polling", polling_task), ("reminder", reminder_task),
            ("weekly", weekly_task), ("vip", vip_task), ("report", report_task),
            ("writing", writing_task), ("winback", winback_task), ("day2", day2_task),
            ("backup", backup_task), ("oktagon", season_task),
        ):
            diag.register_task(_name, _task)
        # Deploy xabari — versiya o'zgargan bo'lsa foydalanuvchilarga bildiradi
        from services.deploy_notify import notify_if_updated

        asyncio.create_task(notify_if_updated(bot))
        print("🤖 Bot polling boshlandi")
    else:
        print("⚠️  BOT_TOKEN yo'q — bot ishga tushmadi (.env faylini to'ldiring)")
    yield
    for task in (polling_task, reminder_task, weekly_task, vip_task, report_task, writing_task, winback_task, day2_task, backup_task, season_task):
        if task:
            task.cancel()
    if bot:
        await bot.session.close()


app = FastAPI(title="Arabiy API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def cache_headers(request, call_next):
    """index.html hech qachon keshlanmasin; xeshlangan /assets/ — bir yil.

    Telegram mobil WebView'i HTML'ni uzoq keshlab, yangi deploy'dan keyin ham
    eski buildni ko'rsatardi (kompyuterda esa yangisi chiqardi)."""
    response = await call_next(request)
    path = request.url.path
    ctype = response.headers.get("content-type", "")
    # K28: brauzer turni taxmin qilmasin (yuklangan fayl HTML sifatida ochilmasin); havola manzili sirqimasin.
    # X-Frame-Options QO'YILMAYDI — Telegram Web mini ilovani iframe ichida ochadi.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif path.startswith("/audio/"):
        # K39: talaffuz fayllari. Versiyali manzil (?v=manifest xeshi) ovoz o'zgarsa o'zi o'zgaradi — uzoq keshlash
        # xavfsiz; versiyasiz (eski klient) — har safar ETag bilan tekshirilsin. Ilgari sarlavha yo'q edi va telefon
        # qayta yaratilgan mp3 o'rniga eskisini (feʼl oxiri unlisiz) kunlab chalardi.
        versioned = bool(request.query_params.get("v"))
        response.headers["Cache-Control"] = "public, max-age=2592000" if versioned else "no-cache"
    elif ctype.startswith("text/html"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    return response


app.include_router(api_router)
app.include_router(lugat_router)  # K24 Lug'at 2.0: /api/vocab/levels|topics|session
app.include_router(battle_router)  # K25 Oktagon: /ws/battle + /api/battle/*
app.include_router(year_router)  # K43 🎁 Mening 2026 yilim: /api/v2/year
app.include_router(articles_router)  # K41 📰 Maqolalar: /api/v2/articles (v2 dan oldin — /{id} to'qnashmasin)
app.include_router(api_v2_router)
app.include_router(exam_router)
app.include_router(pay_router)
app.include_router(share_router)

if WEBAPP_DIST.exists():
    app.mount("/", StaticFiles(directory=WEBAPP_DIST, html=True), name="webapp")
