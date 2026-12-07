"""Dinamik matn → ovoz (edge-tts) — AI ustoz javoblari uchun.

Dars audiosi build vaqtida tayyorlanadi (content/build_audio.py); ustoz
javobi esa har safar yangi, shuning uchun serverda vaqtida yaratiladi va
matn xeshi bo'yicha diskda cache'lanadi. Bir xil jumla ikkinchi marta
bepul. Brauzer speechSynthesis'ga tayanmaymiz — Telegram WebView'da ko'pincha
jim.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import time
from pathlib import Path

from config import BASE_DIR, settings

log = logging.getLogger(__name__)

VOICE = "ar-SA-HamedNeural"  # dars audiosi bilan bir xil ovoz
VOLUME = "+25%"
RATES = {"A0": "-30%", "A1": "-25%", "A2": "-18%", "B1": "-10%", "B2": "-5%"}
_SEM = asyncio.Semaphore(3)  # edge-tts parallel so'rovlar chegarasi
MAX_CHARS = 400
# K37: navbat va disk nazorati. Navbat to'lsa yangi sintez boshlanmaydi (javob ovozsiz ketadi, matn baribir bor);
# kesh — har ishlatilganda mtime yangilanadi, KEEP_DAYS ishlatilmagan mp3 o'chiriladi (kerak bo'lsa qayta sintez).
MAX_PENDING = 200
KEEP_DAYS = 30


def cache_dir() -> Path:
    """DB bilan yonma-yon (prod: doimiy disk), aks holda loyiha ildizi."""
    base = Path(settings.db_path).parent if settings.db_path else BASE_DIR / "data"
    d = base / "tts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def key_for(text: str, level: str) -> str:
    rate = RATES.get(level.upper(), RATES["A2"])
    h = hashlib.sha1(f"{VOICE}|{rate}|{VOLUME}|{text}".encode("utf-8")).hexdigest()
    return h[:24]


def path_for(key: str) -> Path:
    return cache_dir() / f"{key}.mp3"


# Fonda ishlayotgan sintezlar: kalit → task. Endpoint tayyor bo'lishini kutadi.
_PENDING: dict[str, asyncio.Task] = {}


def backlog() -> int:
    """Navbatdagi (hali tugamagan) sintezlar soni."""
    return len(_PENDING)


def _touch(path: Path) -> None:
    """Keshdan olindi — «yaqinda ishlatilgan» (prune uni o'chirmasin)."""
    try:
        os.utime(path, None)
    except OSError:
        pass


def prune(keep_days: int = KEEP_DAYS, now: float | None = None) -> tuple[int, int]:
    """keep_days dan beri ishlatilmagan mp3 va 1 kundan eski yarim (.part) fayllarni o'chiradi.
    Qaytaradi: (o'chirilgan fayllar, bo'shagan bayt). Faqat tts kesh papkasi — boshqa fayllarga tegmaydi."""
    now = time.time() if now is None else now
    removed = freed = 0
    for path in cache_dir().iterdir():
        if path.suffix not in (".mp3", ".part"):
            continue
        limit = now - (86400 if path.suffix == ".part" else keep_days * 86400)
        try:
            st = path.stat()
            if st.st_mtime < limit:
                path.unlink()
                removed += 1
                freed += st.st_size
        except OSError:
            continue
    if removed:
        log.info("TTS kesh tozalandi: %d fayl, %.1f MB", removed, freed / 1e6)
    return removed, freed


def schedule(text: str, level: str) -> str:
    """Sintezni fonda boshlaydi, kalitni DARHOL qaytaradi (bo'sh matnda '').

    Javob matni o'quvchiga kutdirmasdan ketsin — mp3 1-3 soniyada tayyor
    bo'ladi; /tutor/audio endpointi (wait_for) va klient retry uni oladi."""
    text = (text or "").strip()[:MAX_CHARS]
    if not text:
        return ""
    key = key_for(text, level)
    path = path_for(key)
    if path.exists():
        _touch(path)
        return key
    if key in _PENDING:
        return key
    if len(_PENDING) >= MAX_PENDING:  # navbat to'la (spam yoki edge-tts sekin) — xotira cheksiz o'smasin
        log.warning("TTS navbati to'la (%d) — ovozsiz javob", len(_PENDING))
        return ""
    task = asyncio.create_task(synthesize(text, level))
    _PENDING[key] = task
    task.add_done_callback(lambda _t: _PENDING.pop(key, None))
    return key


async def wait_for(key: str, timeout: float = 6) -> None:
    task = _PENDING.get(key)
    if task is None:
        return
    try:
        await asyncio.wait_for(asyncio.shield(task), timeout=timeout)
    except Exception:
        pass  # tayyor bo'lmasa endpoint 404 beradi, klient qayta so'raydi


async def synthesize(text: str, level: str) -> str:
    """mp3 yaratadi (yoki cache'dan oladi) va kalitni qaytaradi. Xatoda ''."""
    text = (text or "").strip()[:MAX_CHARS]
    if not text:
        return ""
    key = key_for(text, level)
    out = path_for(key)
    if out.exists() and out.stat().st_size > 0:
        _touch(out)
        return key

    rate = RATES.get(level.upper(), RATES["A2"])
    tmp = out.with_suffix(".part")
    try:
        import edge_tts

        async with _SEM:
            comm = edge_tts.Communicate(text, VOICE, rate=rate, volume=VOLUME)
            await asyncio.wait_for(comm.save(str(tmp)), timeout=20)
        os.replace(tmp, out)  # atomik — yarim fayl hech qachon ko'rinmaydi
        return key
    except Exception as e:
        log.warning("TTS xatosi: %r", e)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return ""
