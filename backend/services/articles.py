"""K41: 📰 Maqolalar — har darajaga qisqa rasmli matnlar (content/articles/<daraja>.json).

Ilgari o'qish matni faqat A2–B2 darslari ichida edi (37 ta, rasmsiz, alohida bo'lim yo'q), A0–A1 da
umuman yo'q. Maqola: tepada muqova (bepul — emoji + rang, egasi qarori 2026-12-09), sarlavha,
gaplar (arabcha + tarjima), butun matn ovozi (edge-tts), so'z lug'ati (bosilganda tarjima) va
3 ta tushunish savoli. Savollar SERVERDA baholanadi (javob mijozga berilmaydi) — XP maqola uchun
bir marta (`XpLog.source = "article:<id>"`), shuning uchun alohida jadval kerak emas.
"""

import json
from functools import lru_cache
from pathlib import Path

ARTICLES_DIR = Path(__file__).resolve().parents[2] / "content" / "articles"
LEVELS = ("A0", "A1", "A2", "B1", "B2")
XP_PER_CORRECT = 5
SOURCE = "article:"


@lru_cache(maxsize=8)
def load_level(level: str) -> tuple[dict, ...]:
    f = ARTICLES_DIR / f"{level.lower()}.json"
    if not f.exists():
        return ()
    return tuple(json.loads(f.read_text(encoding="utf-8")).get("articles") or ())


@lru_cache(maxsize=1)
def _index() -> dict[str, dict]:
    return {a["id"]: {**a, "level": lv} for lv in LEVELS for a in load_level(lv)}


def get(article_id: str) -> dict | None:
    return _index().get(article_id)


def card(a: dict) -> dict:
    """Ro'yxat uchun qisqa ko'rinish."""
    return {
        "id": a["id"],
        "level": a.get("level", ""),
        "title_uz": a["title_uz"],
        "title_ar": a["title_ar"],
        "cover": a["cover"],
        "bg": a.get("bg", "sand"),
        "words": sum(len(s["ar"].split()) for s in a["sentences"]),
    }


def public(a: dict) -> dict:
    """Maqola — savollar javobsiz (to'g'ri javob serverda qoladi)."""
    return {
        **card(a),
        "sentences": a["sentences"],
        "audio": a.get("audio", ""),
        "glossary": a.get("glossary") or [],
        "questions": [{"q_uz": q["q_uz"], "options": q["options"]} for q in a["questions"]],
    }


def grade(a: dict, answers: list[str]) -> dict:
    """Javoblarni tekshiradi: har savol to'g'rimi va to'g'ri javob (endi ochiladi)."""
    qs = a["questions"]
    given = list(answers)[: len(qs)] + [""] * max(0, len(qs) - len(answers))
    results = [{"ok": g == q["a"], "answer": q["a"]} for g, q in zip(given, qs)]
    correct = sum(r["ok"] for r in results)
    return {"results": results, "correct": correct, "total": len(qs)}


def xp_for(correct: int) -> int:
    return max(0, correct) * XP_PER_CORRECT
