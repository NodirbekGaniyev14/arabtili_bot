"""«🎯 Zaif so'zlar» (K42) — qaysi so'zlar va qanday savollar.

Muammo (2026-12-09, egasi so'radi «qanday ishlaydi?»): kartalar `lapses` (umrbod adashishlar soni) bo'yicha
saralanardi — u faqat oshadi, to'g'ri javob uni kamaytirmaydi. Bir oy oldin 5 marta adashilgan, endi yaxshi
biladigan so'z ham doim ro'yxat boshida turardi: har gal deyarli bir xil 10 ta so'z, faqat «arabcha → ma'no».

Endi:
  - ZAIFLIK BALI: (lapses + 5·(2.5 − ease)) / (1 + reps + 2·weak_wins). `reps` — oxirgi xatodan keyingi
    muvaffaqiyatli takrorlar (xatoda 0 ga tushadi), shuning uchun YANGI xato og'irroq; bu testdagi har to'g'ri
    javob (`weak_wins`) balni pasaytiradi, xatoda yana 0.
  - DAM: shu testda to'g'ri topilgan so'z 3 kun chiqmaydi (`weak_ok`) — har safar boshqa so'zlar.
  - Zaif so'z kam bo'lsa — hali mustahkamlanmagan (reps kichik) kartalar bilan to'ldiriladi (`mode`).
  - 3 xil savol: arabcha → ma'no, ma'no → arabcha, faqat ovoz → ma'no.
"""

from __future__ import annotations

import math
import random
import re
from datetime import date, timedelta

SIZE = 10
MIN_ITEMS = 4
REST_DAYS = 3
KINDS = ("ar_uz", "uz_ar", "listen")


def meaning(w) -> str:
    return (w.uz or "").split("·")[0].strip()


def is_weak(w) -> bool:
    return (w.lapses or 0) > 0 or (w.ease if w.ease is not None else 2.5) < 2.5


def score(w) -> float:
    ease = w.ease if w.ease is not None else 2.5
    base = (w.lapses or 0) + max(0.0, 2.5 - ease) * 5
    return base / (1 + (w.reps or 0) + 2 * (w.weak_wins or 0))


def _rested(w, today: date) -> bool:
    """Oxirgi REST_DAYS kun ichida shu testda to'g'ri topilgan."""
    return bool(w.weak_ok) and w.weak_ok > (today - timedelta(days=REST_DAYS)).isoformat()


def pick(cards: list, today: date) -> tuple[list, str]:
    """(tanlangan kartalar, mode): mode — "weak" (hammasi zaif) | "mixed" | "fresh" (zaif so'z hali yo'q)."""
    usable = [w for w in cards if meaning(w) and w.ar]
    weak = sorted((w for w in usable if is_weak(w) and not _rested(w, today)), key=score, reverse=True)
    out = weak[:SIZE]
    n_weak = len(out)
    if len(out) < SIZE:
        fresh = sorted(
            (w for w in usable if not is_weak(w) and not _rested(w, today)),
            key=lambda w: (w.reps or 0, w.due_date or ""),
        )
        out += fresh[: SIZE - len(out)]
    if len(out) < MIN_ITEMS:
        # Hammasi dam olyapti (kartalar kam) — baribir mashq bo'lsin: eng zaiflaridan
        taken = {w.ar for w in out}
        rest = sorted((w for w in usable if w.ar not in taken), key=score, reverse=True)
        out += rest[: SIZE - len(out)]
    if len(out) < MIN_ITEMS:
        return [], "empty"
    mode = "weak" if n_weak == len(out) else ("mixed" if n_weak else "fresh")
    return out, mode


def _near_length(cands: list[str], target: str, rng: random.Random, k: int = 3) -> list[str]:
    """Uzunligi yaqin variantlar — javob ko'rinishidan sezilib qolmasin."""
    cands = list(dict.fromkeys(cands))
    rng.shuffle(cands)
    cands.sort(key=lambda s: abs(len(s) - len(target)) // 3)
    return cands[:k]


_LETTER = re.compile("[ء-ي]")


def group(w) -> str:
    """"letter" — alifbo kartasi (ا, بَ: bitta harf), aks holda "word". Variantlar bir guruhdan olinadi:
    aks holda «alif — tik tayoqcha» so'z ma'nolari orasida birdan ko'zga tashlanib, savol tekin bo'lardi."""
    return "letter" if len(_LETTER.findall(w.ar or "")) <= 1 else "word"


def _kinds(words: list, rng: random.Random) -> list[str]:
    """Taxminan 1/3 «faqat ovoz» (faqat ovozi bor kartalarga), qolgani «arabcha → ma'no» va «ma'no → arabcha»."""
    n = len(words)
    with_audio = [i for i, w in enumerate(words) if w.audio]
    rng.shuffle(with_audio)
    listen = set(with_audio[: math.ceil(n / 3)])
    rest = ["ar_uz", "uz_ar"] * math.ceil(n / 2)
    rng.shuffle(rest)
    it = iter(rest)
    return ["listen" if i in listen else next(it) for i in range(n)]


def build(words: list, pool: list, rng: random.Random | None = None) -> list[dict]:
    """Savollar (mcq). `pool` — o'quvchining boshqa kartalari (noto'g'ri variantlar uchun)."""
    rng = rng or random.Random()
    pool = [c for c in pool if meaning(c) and c.ar]
    items: list[dict] = []
    for w, kind in zip(words, _kinds(words, rng)):
        m = meaning(w)
        g = group(w)
        same = [c for c in pool if group(c) == g]
        pool_w = same if len({meaning(c) for c in same if meaning(c) != m}) >= 3 else pool
        base = {"type": "mcq", "explain_uz": "", "root": "", "pattern": "", "words": [], "srs_word": w.ar}
        if kind == "uz_ar":
            # sinonim (ma'nosi bir xil) variant bo'lmasin — ikkita to'g'ri javob chiqardi
            others = _near_length([c.ar for c in pool_w if c.ar != w.ar and meaning(c) != m], w.ar, rng)
            if len(others) >= 2:
                items.append({
                    **base, "q_uz": f"«{m}» arabchasi qaysi?", "q_ar": "", "audio": "",
                    "options": [w.ar, *others], "answer": w.ar,
                })
                continue
            kind = "ar_uz"
        others = _near_length([meaning(c) for c in pool_w if meaning(c) != m], m, rng)
        listen = kind == "listen"
        items.append({
            **base,
            "q_uz": "🎧 Eshiting: bu qaysi so'z?" if listen else "Bu so'zning ma'nosi?",
            "q_ar": "" if listen else w.ar,
            "audio": w.audio or "",
            "options": [m, *others],
            "answer": m,
        })
    return items
