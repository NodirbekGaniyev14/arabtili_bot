"""Kontentdagi barcha arabcha matnlar uchun mp3 generatsiya qiladi (edge-tts).

Ishlatish:
    python content/build_audio.py            # o'zgarganini qayta yaratadi
    python content/build_audio.py --check    # faqat tekshiradi (CI uchun)
    python content/build_audio.py --force    # hammasini qaytadan yaratadi

MUHIM: fayl mavjudligiga emas, MATN O'ZGARGANIGA qarab qayta yaratiladi.
Manifest (audio_manifest.json) har fayl uchun matn xeshini saqlaydi — dars
matni o'zgarsa audio ham yangilanadi. Ilgari mavjud fayl shunchaki
o'tkazib yuborilardi va dars boshqa harfning ovozini chalardi.

ESHITILISH (2026-07-30): yakka harf va bo'g'in ("بَ") juda qisqa chiqib
eshitilmasdi. Endi matn uzunligiga qarab tezlik tanlanadi va 1-2 harfli
matn IKKI MARTA, orasida pauza bilan aytiladi. Ovoz balandligi ham
oshirildi (`VOLUME`). Tezlik/balandlik o'zgarsa manifest xeshi ham
o'zgaradi — hamma fayl avtomatik qayta yaratiladi.
"""

import argparse
import asyncio
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import edge_tts

VOICE = "ar-SA-HamedNeural"
# K40 dialoglar (content/dialogues/*.json): har qatorda "voice": "m" | "f" — ikki kishi gaplashadi.
# "voice" maydoni yo'q yozuvlar avvalgidek VOICE bilan (ularning manifest xeshi o'zgarmaydi).
VOICES = {"m": VOICE, "f": "ar-SA-ZariyahNeural"}
RATE = "-20%"  # o'rganuvchilar uchun sekinroq talaffuz
SHORT_RATE = "-35%"  # 3-4 harfli so'z
TINY_RATE = "-45%"  # 1-2 harf: yakka harf yoki bo'g'in
VOLUME = "+25%"  # telefon karnayida ham aniq eshitilishi uchun
CONCURRENCY = 8
# Eng qisqa to'g'ri audio ~10 KB. Undan ancha kichigi — tarmoq uzilib, yarim saqlangan fayl
# (#F122: vocab/jazar.mp3 2 KB, 0.3 s — «talaffuz xato» deb xabar qilindi).
MIN_BYTES = 5000

# Harakatlar, sukun, tanvin, tatweel — "harf sanog'i"ga kirmaydi
_MARKS = re.compile(r"[ً-ْٰـۖ-ۭ\s]")


def core_letters(text: str) -> int:
    """Matndagi haqiqiy harflar soni (harakatlar hisobga olinmaydi)."""
    return len(_MARKS.sub("", text))


TATWEEL = chr(0x0640)
DAGGER_ALIF = chr(0x0670)
FATHA = chr(0x064E)
_HARAKA = re.compile("[" + chr(0x064B) + "-" + chr(0x0652) + "]")
_LETTER = re.compile("[" + chr(0x0621) + "-" + chr(0x064A) + "]")


def spoken(text: str) -> str:
    """TTS'ga beriladigan matn (ekrandagi matn o'zgarmaydi) — talaffuzni buzadigan belgilar tozalanadi.

    TALAFFUZ (2026-09-25, «ba'zi so'zlar xato o'qilyapti»):
    - « ـ » ajratkich (عَ ـ حَ) → pauza «، »; so'z oxiridagi tatvil (بِـ, لِـ) olib tashlanadi —
      osilib qolgan qo'shimcha harf nomi bo'lib o'qilmasin;
    - « / » (تَمَام / زَيْن) → pauza «، » — «slash» o'qilmasin;
    - xanjar alif «ٰ» (ذٰلِكَ, هٰذِهِ) → oddiy cho'ziq «َا» — ovoz uni tashlab ketmasin, «zālika» bo'lsin;
    - ة dan oldingi harakatsiz harfga fatha (سِفارة → سِفارَة) — ta marbuta oldi doim «a».
    """
    t = re.sub(r"\s+" + TATWEEL + r"\s+", "، ", text)
    t = t.replace(TATWEEL, "")
    t = re.sub(r"\s*/\s*", "، ", t)
    t = re.sub(FATHA + "?" + DAGGER_ALIF, FATHA + "ا", t)

    def fatha_before_ta(m: re.Match) -> str:
        return m.group(1) + FATHA + m.group(2)

    t = re.sub("(" + _LETTER.pattern + ")(ة)", lambda m: m.group(0) if m.group(1) in "اى" else fatha_before_ta(m), t)
    return t.strip()


DAMMA = chr(0x064F)
KASRA = chr(0x0650)
SHADDA = chr(0x0651)
_VOWEL_LETTER = {FATHA: "ا", DAMMA: "و", KASRA: "ي"}
_VOWEL_LATIN = {FATHA: "a", DAMMA: "u", KASRA: "i"}


def _norm_translit(tr: str) -> str:
    return tr.split("(")[0].strip().lower().rstrip(".,!?;:·").strip()


def translit_index() -> dict[str, frozenset[str]]:
    """Kontentdagi har arabcha yozuv → uning transliteratsiyalari (so'z kartalari, dars so'zlari)."""
    global _TRANSLIT
    if _TRANSLIT is None:
        found: dict[str, set[str]] = defaultdict(set)

        def scan(obj):
            if isinstance(obj, dict):
                ar, tr = obj.get("ar"), obj.get("translit")
                if isinstance(ar, str) and isinstance(tr, str) and ar.strip() and tr.strip():
                    found[ar.strip()].add(_norm_translit(tr))
                for v in obj.values():
                    scan(v)
            elif isinstance(obj, list):
                for v in obj:
                    scan(v)

        for f in sorted(CONTENT_DIR.rglob("*.json")):
            if f.name not in SKIP_FILES:
                scan(json.loads(f.read_text(encoding="utf-8")))
        _TRANSLIT = {ar: frozenset(trs) for ar, trs in found.items()}
    return _TRANSLIT


_TRANSLIT: dict[str, frozenset[str]] | None = None


def final_vowel(text: str) -> str:
    """Oxirgi qisqa unlini ovozda aytdirish uchun qo'shiladigan harf («ا/و/ي») yoki "".

    TALAFFUZ (2026-12-08, «فَتَحَ ni 'fatah' deyapti, tepada 'fataha' yozilgan»): ovoz bitta so'zni
    to'xtash (vaqf) shaklida o'qiydi — oxirgi fatha/damma/kasra tushib qoladi: «fatah», «jalas», «yaktub».
    Ekrandagi transliteratsiya unli bilan tugasa («fataha», «yaktubu», «huwa»), ovozga cho'ziq unli harfi
    qo'shiladi — Whisper tekshiruvida «Zahaba», «Jalasa», «Katabta» eshitildi. Faqat bitta so'z; yakka
    bo'g'in (بَ — A0 da qisqa/cho'ziq farqi o'rgatiladi), ة/ى/ا bilan tugaganlar va transliteratsiyasi
    unlisiz («kutub») yoki bir xil bo'lmagan so'zlar o'zgarmaydi. Ekrandagi matn o'zgarmaydi."""
    t = text.strip()
    if not t or " " in t or t[-1] not in _VOWEL_LETTER or core_letters(t) <= 1:
        return ""
    base = t.rstrip("".join(_VOWEL_LETTER) + SHADDA)[-1:]
    if base in "ةاى":
        return ""
    trs = translit_index().get(t)
    if not trs or not all(tr.endswith(_VOWEL_LATIN[t[-1]]) for tr in trs):
        return ""
    return _VOWEL_LETTER[t[-1]]


def voice_plan(text: str) -> tuple[str, str]:
    """(aytiladigan matn, tezlik) — qisqa matn sekinroq va takrorlanadi.

    Yakka harf/bo'g'in ("بَ") bir marta aytilganda 0.3 sekund chiqadi va
    o'quvchi ulgurmaydi — shuning uchun ikki marta, orasida arabcha vergul
    (pauza) bilan aytiladi. Oxirgi unli — `final_vowel`.
    """
    extra = final_vowel(text)
    text = spoken(text)
    n = core_letters(text)
    text += extra
    if n <= 2:
        return f"{text}، {text}", TINY_RATE
    if n <= 4:
        return text, SHORT_RATE
    return text, RATE

CONTENT_DIR = Path(__file__).parent
OUT_DIR = Path(__file__).parent.parent / "webapp" / "public" / "audio"
MANIFEST = CONTENT_DIR / "audio_manifest.json"

# Bu fayllarda audio maydonlari yo'q — o'tkazib yuboriladi
SKIP_FILES = {"curriculum.json", "audio_manifest.json"}


def _text_of(obj: dict) -> str | None:
    return (
        obj.get("audio_text")
        or obj.get("ar")
        or obj.get("arabic")
        or obj.get("hejazi_ar")
        or obj.get("transcript_ar")
        or obj.get("text_ar")  # o'qish matnlari (content/reading/*.json)
        or obj.get("root")
        # K29.4: «arabcha → o'zbekcha» tarjima savoli — savol matnining o'zi (audio: "q/<xesh>.mp3")
        or (obj.get("q_ar") if str(obj.get("audio", "")).startswith("q/") else None)
    )


def collect(with_sources: bool = False):
    """audio fayl yo'li -> matn (with_sources: fayl -> matn -> manbalar)."""
    found: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))

    def scan(obj, src: str):
        if isinstance(obj, dict):
            audio = obj.get("audio")
            if audio:
                text = _text_of(obj)
                if text:
                    found[audio][text].append(src)
            for v in obj.values():
                scan(v, src)
        elif isinstance(obj, list):
            for v in obj:
                scan(v, src)

    for f in sorted(CONTENT_DIR.rglob("*.json")):
        if f.name in SKIP_FILES:
            continue
        scan(json.loads(f.read_text(encoding="utf-8")), f.stem)

    if with_sources:
        return found
    return {name: next(iter(texts)) for name, texts in found.items()}


def find_conflicts() -> dict[str, dict[str, list[str]]]:
    """Bitta audio fayliga BIR NECHA xil matn biriktirilgan joylar.

    Bu jim buzuqlik: qaysi matn birinchi uchrasa, o'sha yoziladi va qolgan
    darslar boshqa so'zning (yoki harfning) ovozini chaladi.
    """
    return {
        name: dict(texts)
        for name, texts in collect(with_sources=True).items()
        if len(texts) > 1
    }


def line_voices() -> dict[str, str]:
    """Dialog qatorlari: audio fayl -> "m" | "f" (kontentdagi "voice" maydoni)."""
    out: dict[str, str] = {}

    def scan(obj):
        if isinstance(obj, dict):
            if obj.get("audio") and obj.get("voice") in VOICES:
                out[obj["audio"]] = obj["voice"]
            for v in obj.values():
                scan(v)
        elif isinstance(obj, list):
            for v in obj:
                scan(v)

    for f in sorted(CONTENT_DIR.rglob("*.json")):
        if f.name not in SKIP_FILES:
            scan(json.loads(f.read_text(encoding="utf-8")))
    return out


_LINE_VOICES: dict[str, str] | None = None


def plan_for(name: str, text: str) -> tuple[str, str, str]:
    """(ovoz, aytiladigan matn, tezlik). Dialog qatori — oddiy jumla: bir xil tezlik, takrorsiz
    (qisqa «وَأَنْتَ؟» yakka bo'g'in kabi ikki marta aytilmasin), oxirgi unli qo'shilmaydi."""
    global _LINE_VOICES
    if _LINE_VOICES is None:
        _LINE_VOICES = line_voices()
    code = _LINE_VOICES.get(name)
    if code:
        return VOICES[code], spoken(text), RATE
    sp, rate = voice_plan(text)
    return VOICE, sp, rate


def _key(text: str, name: str = "") -> str:
    """Matn + ovoz + tezlik + balandlik xeshi — biri o'zgarsa qayta yaratiladi."""
    voice, spoken_text, rate = plan_for(name, text)
    return hashlib.sha256(
        f"{voice}|{rate}|{VOLUME}|{spoken_text}".encode()
    ).hexdigest()[:16]


def is_stale(name: str, text: str, manifest: dict[str, str]) -> bool:
    """Qayta yaratish kerakmi: matn/ovoz o'zgargan, fayl yo'q yoki kesilib qolgan (MIN_BYTES dan kichik)."""
    path = OUT_DIR / name
    return manifest.get(name) != _key(text, name) or not path.exists() or path.stat().st_size < MIN_BYTES


def load_manifest() -> dict[str, str]:
    if not MANIFEST.exists():
        return {}
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except Exception:
        return {}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="faqat tekshirish")
    ap.add_argument("--force", action="store_true", help="hammasini qayta yaratish")
    args = ap.parse_args()

    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    conflicts = find_conflicts()
    if conflicts:
        print(f"❌ {len(conflicts)} ta audio fayliga bir nechta matn biriktirilgan:\n")
        for name, texts in sorted(conflicts.items()):
            print(f"  {name}")
            for t, srcs in texts.items():
                print(f"      {t!r}  <- {sorted(set(srcs))}")
        print("\nHar bir audio faylga BITTA matn bo'lishi kerak.")
        return 1

    tasks = collect()
    manifest = {} if args.force else load_manifest()

    stale = [(n, t) for n, t in tasks.items() if is_stale(n, t, manifest)]

    if args.check:
        if stale:
            print(f"❌ {len(stale)} ta audio eskirgan yoki yo'q:")
            for n, t in stale[:20]:
                print(f"  - {n}  ({t})")
            return 1
        print(f"✅ {len(tasks)} ta audio dolzarb.")
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    made = failed = 0
    sem = asyncio.Semaphore(CONCURRENCY)
    done = 0

    async def one(name: str, text: str):
        nonlocal made, failed, done
        out = OUT_DIR / name
        out.parent.mkdir(parents=True, exist_ok=True)  # a0/, hj/, roots/ kabi
        voice, spoken_text, rate = plan_for(name, text)
        async with sem:
            for attempt in range(3):  # tarmoq uzilishi bo'lsa qayta urinadi
                try:
                    await edge_tts.Communicate(
                        spoken_text, voice, rate=rate, volume=VOLUME
                    ).save(str(out))
                    if out.stat().st_size < MIN_BYTES:  # oqim uzilib, yarim fayl saqlangan
                        raise RuntimeError(f"juda kichik fayl: {out.stat().st_size} B")
                    manifest[name] = _key(text, name)
                    made += 1
                    break
                except Exception as e:
                    if attempt == 2:
                        failed += 1
                        print(f"  ! {name} XATO: {e}", flush=True)
                    else:
                        await asyncio.sleep(1 + attempt)
        done += 1
        if done % 50 == 0:
            print(f"  ... {done}/{len(stale)}", flush=True)

    await asyncio.gather(*(one(n, t) for n, t in stale))

    # Kontentdan olib tashlangan yozuvlarni manifestdan tozalaymiz
    manifest = {n: h for n, h in manifest.items() if n in tasks}
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True),
        encoding="utf-8",
    )

    print(
        f"\nJami: {len(tasks)} | yangilandi: {made} | "
        f"o'zgarmagan: {len(tasks) - len(stale)} | xato: {failed}"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
