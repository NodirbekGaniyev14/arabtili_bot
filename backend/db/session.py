from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from config import BASE_DIR, settings

DB_PATH = Path(settings.db_path) if settings.db_path else BASE_DIR / "arabiy.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_async_engine(f"sqlite+aiosqlite:///{DB_PATH}")
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session():
    async with SessionLocal() as session:
        yield session


# Mavjud jadvalga yangi ustunlar (SQLite create_all ustun qo'shmaydi)
_MIGRATIONS = {
    "users": {
        "notified_date": "VARCHAR(10) DEFAULT ''",
        "is_demo": "INTEGER DEFAULT 0",
        "rank_notice_at": "DATETIME",
        "last_rank": "INTEGER DEFAULT 0",
        "league_id": "VARCHAR(12) DEFAULT 'bronze'",
        "streak_freezes": "INTEGER DEFAULT 2",
        "frozen_days": "TEXT DEFAULT ''",
        "freeze_granted_week": "VARCHAR(10) DEFAULT ''",
        # K17: VIP tarif
        "vip_until": "DATETIME",
        "paywall_seen_at": "DATETIME",
        "vip_notice": "VARCHAR(24) DEFAULT ''",
        "discount_notified": "INTEGER DEFAULT 0",
        "trial_nudge": "INTEGER DEFAULT 0",
        "invited_by": "INTEGER",
        "ref_rewarded": "INTEGER DEFAULT 0",
        "trial_until": "DATETIME",
        # K18.4 haftalik speaking hisoboti
        "speak_report_key": "VARCHAR(10) DEFAULT ''",
        # K19.2 yozuv mashqi eslatmasi
        "writing_notice": "VARCHAR(10) DEFAULT ''",
        # K20.1 qaytarish ketma-ketligi
        "winback_stage": "INTEGER DEFAULT 0",
        "winback_at": "DATETIME",
        # K20.4 2-kun xabari
        "day2_notice": "INTEGER DEFAULT 0",
        # K22.1 birinchi dars turtkisi
        "first_nudge": "INTEGER DEFAULT 0",
        # K22.0 so'rovnoma
        "survey_pending": "INTEGER DEFAULT 0",
        # K25 Oktagon
        "battle_points": "INTEGER DEFAULT 0",
        "battle_games": "INTEGER DEFAULT 0",
        "battle_wins": "INTEGER DEFAULT 0",
        # K26 bildirishnoma sozlamalari
        "notify_off": "VARCHAR(200) DEFAULT ''",
    },
    "user_words": {
        "card_type": "VARCHAR(16) DEFAULT 'word'",
        "deck": "VARCHAR(8) DEFAULT 'msa'",
        # K42 Zaif so'zlar: dam olish sanasi va ketma-ket to'g'ri javoblar
        "weak_ok": "VARCHAR(10) DEFAULT ''",
        "weak_wins": "INTEGER DEFAULT 0",
    },
    "plans": {
        "start_lesson": "VARCHAR(12) DEFAULT 'a0-01'",
        "placement_version": "INTEGER DEFAULT 0",
    },
    "certificates": {
        "kind": "VARCHAR(8) DEFAULT 'level'",
    },
    "weekly_awards": {
        "period": "VARCHAR(8) DEFAULT 'week'",
        "vip_days": "INTEGER DEFAULT 0",
    },
    "exam_attempts": {
        "kind": "VARCHAR(8) DEFAULT 'level'",
        "checkpoint": "INTEGER DEFAULT 0",
    },
    "feedback": {
        "reply_text": "TEXT DEFAULT ''",
        "replied_at": "DATETIME",
    },
    # Eski yozuvlar 1 bo'lib qoladi: 60% qoidasi kuchga kirgunicha tugatilgan
    # darslar qayta qulflanmaydi.
    "progress": {
        "passed": "INTEGER DEFAULT 1",
    },
    # K17: mock imtihon rejimi va javob bali; K17.6: mezonlar
    "tutor_turns": {
        "mode": "VARCHAR(8) DEFAULT 'chat'",
        "score": "INTEGER DEFAULT -1",
        "vocab": "INTEGER DEFAULT -1",
        "grammar": "INTEGER DEFAULT -1",
        "content": "INTEGER DEFAULT -1",
        "pron": "INTEGER DEFAULT -1",
    },
    "mock_results": {
        "vocab": "INTEGER DEFAULT -1",
        "grammar": "INTEGER DEFAULT -1",
        "content": "INTEGER DEFAULT -1",
        "pron": "INTEGER DEFAULT -1",
    },
    # K25.2 Oktagon: jang turi (navbat / do'st / qayta jang)
    "battles": {
        "mode": "VARCHAR(10) DEFAULT 'queue'",
    },
    # K23.4 VIP modeli — sarf qatori qaysi modelda
    "ai_usage": {
        "model": "VARCHAR(40) DEFAULT ''",
    },
    # K18.5 avto to'lov (Telegram Payments: Payme/Click)
    "payment_requests": {
        "provider": "VARCHAR(12) DEFAULT 'receipt'",
        "charge_id": "VARCHAR(64) DEFAULT ''",
        "provider_charge_id": "VARCHAR(64) DEFAULT ''",
        "reject_reason": "VARCHAR(8) DEFAULT ''",  # K29
        "receipt_hash": "VARCHAR(64) DEFAULT ''",  # K29.3
        "admin_nudged": "INTEGER DEFAULT 0",  # K29.3
    },
}


async def _ensure_columns(conn) -> None:
    for table, columns in _MIGRATIONS.items():
        existing = {
            row[1]
            for row in (await conn.exec_driver_sql(f"PRAGMA table_info({table})"))
        }
        for col, ddl in columns.items():
            if col not in existing:
                await conn.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"
                )


async def _shift_a2_lessons(conn) -> None:
    """Bir martalik migratsiya: sarf moduli (9 dars) A2 boshiga qo'shilgani
    uchun eski a2-01..a2-45 identifikatorlari a2-10..a2-54 ga suriladi.
    Meta jadvalidagi kalit orqali qayta ishlamaydi."""
    key = "a2_sarf_shift_v1"
    row = (
        await conn.exec_driver_sql(
            "SELECT value FROM meta WHERE key = ?", (key,)
        )
    ).first()
    if row:
        return
    shift = (
        "UPDATE {t} SET {c} = printf('a2-%02d', "
        "CAST(substr({c}, 4) AS INTEGER) + 9) WHERE {c} LIKE 'a2-%'"
    )
    for table, col in (
        ("progress", "lesson_id"),
        ("lesson_ratings", "lesson_id"),
        ("plans", "start_lesson"),
    ):
        await conn.exec_driver_sql(shift.format(t=table, c=col))
    await conn.exec_driver_sql(
        "INSERT INTO meta (key, value) VALUES (?, 'done')", (key,)
    )


async def _remove_b1_quran_module(conn) -> None:
    """Bir martalik migratsiya: B1 dagi «Qur'on va hadis» moduli (b1-27..b1-34)
    olib tashlandi. Shu darslarning progressi o'chiriladi, keyingi darslar
    (b1-35..b1-50) 8 taga pastga suriladi: b1-27..b1-42."""
    key = "b1_quran_removal_v1"
    row = (
        await conn.exec_driver_sql(
            "SELECT value FROM meta WHERE key = ?", (key,)
        )
    ).first()
    if row:
        return

    removed = "{c} IN ('b1-27','b1-28','b1-29','b1-30','b1-31','b1-32','b1-33','b1-34')"
    kept = "CAST(substr({c}, 4) AS INTEGER) BETWEEN 35 AND 50"
    shift = (
        "UPDATE {t} SET {c} = printf('b1-%02d', "
        "CAST(substr({c}, 4) AS INTEGER) - 8) "
        "WHERE {c} LIKE 'b1-%' AND " + kept
    )

    # 1) O'chirilgan darslar yozuvlari
    for table, col in (("progress", "lesson_id"), ("lesson_ratings", "lesson_id")):
        await conn.exec_driver_sql(
            f"DELETE FROM {table} WHERE " + removed.format(c=col)
        )
    # start_lesson o'chirilgan darsga ishora qilsa — modul boshiga qaytaramiz
    await conn.exec_driver_sql(
        "UPDATE plans SET start_lesson = 'b1-27' WHERE "
        + removed.format(c="start_lesson")
    )

    # 2) Qolganini surish
    for table, col in (
        ("progress", "lesson_id"),
        ("lesson_ratings", "lesson_id"),
        ("plans", "start_lesson"),
    ):
        await conn.exec_driver_sql(shift.format(t=table, c=col))

    await conn.exec_driver_sql(
        "INSERT INTO meta (key, value) VALUES (?, 'done')", (key,)
    )


# Eski A0 (25 dars) -> yangi A0 (42 dars) xaritasi.
# A0 poydevori maydalandi: harflar kichik guruhlarga bo'lindi, ulanish/harakat
# mashqlari qo'shildi. Eski darslar mazmuni yangi o'ringa ko'chdi.
_A0_REMAP = {
    1: 1, 2: 4, 3: 5, 4: 7, 5: 9, 6: 11, 7: 14, 8: 17, 9: 18,
    10: 24, 11: 26, 12: 28, 13: 29, 14: 30, 15: 31, 16: 32, 17: 33,
    18: 37, 19: 34, 20: 35, 21: 36, 22: 40, 23: 39, 24: 41, 25: 42,  # 25 = imtihon
}


async def _remap_a0_lessons(conn) -> None:
    """Bir martalik migratsiya: eski A0 dars ID'lari yangi (kengaytirilgan)
    tartibga ko'chiriladi. Meta kaliti orqali qayta ishlamaydi.

    IKKI BOSQICH — TO'QNASHUVNI OLDINI OLISH UCHUN.
    Xarita zich va nomonoton (masalan 2->4, 4->7). Bitta CASE UPDATE
    qatorlarni KETMA-KET yangilaydi, shuning uchun oraliqda ikki qator bir
    xil ID ga tushib, lesson_ratings dagi UNIQUE(user_id, lesson_id) buziladi
    (server startup shu sababli yiqilgan edi). Yechim: avval vaqtinchalik
    'zz-<yangi>' prefiksiga, keyin 'a0-<yangi>' ga — hech qanday oraliqda
    a0 ID'lari to'qnashmaydi."""
    key = "a0_expand_v1"
    row = (
        await conn.exec_driver_sql("SELECT value FROM meta WHERE key = ?", (key,))
    ).first()
    if row:
        return

    to_tmp = " ".join(
        f"WHEN 'a0-{old:02d}' THEN 'zz-{new:02d}'" for old, new in _A0_REMAP.items()
    )
    for table, col in (
        ("progress", "lesson_id"),
        ("lesson_ratings", "lesson_id"),
        ("plans", "start_lesson"),
    ):
        # 1) eski a0-* -> vaqtinchalik zz-* (yangi raqam bilan, to'qnashuvsiz)
        await conn.exec_driver_sql(
            f"UPDATE {table} SET {col} = CASE {col} {to_tmp} ELSE {col} END "
            f"WHERE {col} LIKE 'a0-%'"
        )
        # 2) zz-* -> a0-* (barchasi allaqachon noyob yangi raqamda)
        await conn.exec_driver_sql(
            f"UPDATE {table} SET {col} = 'a0-' || substr({col}, 4) "
            f"WHERE {col} LIKE 'zz-%'"
        )
    await conn.exec_driver_sql(
        "INSERT INTO meta (key, value) VALUES (?, 'done')", (key,)
    )


async def init_db():
    import logging

    from db.models import Base

    log = logging.getLogger("uvicorn.error")

    # Sxema + ustunlar — bu bo'lmasa API umuman ishlamaydi, xato bo'lsa ko'taramiz.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _ensure_columns(conn)

    # Kontent migratsiyalari — HAR BIRI ALOHIDA transaksiyada.
    # Biri xato bersa ham server ishga tushadi (progress joyida qoladi);
    # xatoni log'ga yozamiz, meta yozilmaganidan keyingi startda qayta urinadi.
    for fn in (_shift_a2_lessons, _remove_b1_quran_module, _remap_a0_lessons):
        try:
            async with engine.begin() as conn:
                await fn(conn)
        except Exception:  # noqa: BLE001
            log.exception("Migratsiya xatosi (%s) — o'tkazib yuborildi", fn.__name__)
