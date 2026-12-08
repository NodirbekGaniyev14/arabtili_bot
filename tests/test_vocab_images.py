"""Lug'at fleshkarta rasmlari (content/vocab/images.json) — kalitlar, taqiqlangan va yangi emoji, API maydoni."""

import json

import pytest

from services import vocab, vocab_session

DATA = json.loads(vocab.IMAGES_PATH.read_text(encoding="utf-8"))

# Spirtli ichimlik — auditoriyaga mos emas
FORBIDDEN = {"🍷", "🍺", "🍻", "🥂", "🥃", "🍸", "🍹", "🍾", "🍶"}


def _too_new(ch: str) -> bool:
    """Unicode 14+ emoji (2021–) — eski Android'da kvadrat bo'lib chiqadi."""
    cp = ord(ch)
    if 0x1FA70 <= cp <= 0x1FAFF:  # «Symbols and Pictographs Extended-A» — faqat 12.0/13.0 qismi ruxsat
        ok = (
            0x1FA70 <= cp <= 0x1FA74 or 0x1FA78 <= cp <= 0x1FA7A or 0x1FA80 <= cp <= 0x1FA86
            or 0x1FA90 <= cp <= 0x1FAA8 or 0x1FAB0 <= cp <= 0x1FAB6 or 0x1FAC0 <= cp <= 0x1FAC2
            or 0x1FAD0 <= cp <= 0x1FAD6
        )
        return not ok
    return 0x1F6DD <= cp <= 0x1F6DF or cp == 0x1F7F0


@pytest.mark.parametrize("level", sorted(DATA["images"]))
def test_keys_are_real_card_words(level):
    pool = {w["ar"] for w in vocab.card_pool(level)}
    mapping = DATA["images"][level]
    missing = [ar for ar in mapping if ar not in pool]
    assert not missing, f"{level}: lug'atda yo'q (harakat o'zgarganmi?): {missing}"
    for ar, emoji in mapping.items():
        assert emoji.strip(), ar
        assert emoji not in FORBIDDEN, ar
        assert not any(_too_new(c) for c in emoji), f"{ar}: {emoji} — Unicode 14+"


def test_card_and_search_carry_image():
    book = next(w for w in vocab.card_pool("A0") if w["ar"] == "كِتَاب")
    assert vocab_session.public(book)["img"] == "📖"
    nothing = next(w for w in vocab.card_pool("A0") if w["ar"] == "مَا")  # so'roq so'zi — rasm yo'q
    assert vocab_session.public(nothing)["img"] == ""
    hit = next(i for i in vocab.search("كتاب")["items"] if i["ar"] == "كِتَاب")
    assert hit["img"] == "📖"


def test_first_stage_covers_concrete_words():
    """Barcha darajalar: A0–B2 — aniq narsalarning ko'pi rasmli (mavhum so'z, fe'l, din tushunchalari — yo'q)."""
    for level, minimum in (("A0", 70), ("A1", 250), ("A2", 230), ("B1", 190), ("B2", 110)):
        assert len(DATA["images"].get(level, {})) >= minimum
