"""K40: dars ichidagi 🎧 TINGLASH — ikki kishilik qisqa dialog (content/dialogues/<daraja>.json).

Ilgari darsdagi «tinglash» bitta so'z edi (A1–B1 darslarining deyarli hammasida) — bu tinglab
tushunish emas, so'zni tanish. Dialog: erkak va ayol ovozi (edge-tts, content/build_audio.py
`VOICES`), har qatorning o'z mp3 si, 2–3 ta tushunish savoli. Savollar ball bermaydi (darsning
o'qish/tinglash bloklari kabi o'z-o'zini tekshirish), shuning uchun javob mijozga ochiq beriladi.
"""

import json
from functools import lru_cache
from pathlib import Path

DIALOGUES_DIR = Path(__file__).resolve().parents[2] / "content" / "dialogues"


@lru_cache(maxsize=8)
def load_level(level: str) -> dict[str, dict]:
    f = DIALOGUES_DIR / f"{level.lower()}.json"
    if not f.exists():
        return {}
    return json.loads(f.read_text(encoding="utf-8")).get("dialogues") or {}


def for_lesson(lesson_id: str) -> dict | None:
    """Darsning dialogi yoki None (hali yozilmagan darajalar — eski bitta so'zli tinglash qoladi)."""
    level = lesson_id.split("-")[0]
    return load_level(level).get(lesson_id)
