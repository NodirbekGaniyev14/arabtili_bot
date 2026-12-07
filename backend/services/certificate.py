"""Sertifikat generatori — PNG (Pillow) + PDF (reportlab, rasm ichida).

Dizayn: qum fon, oltin hoshiya, to'q yashil sarlavha, arab kalligrafiya
qatori, QR kod bilan tekshirish (spec §12.3).
"""

import json
import secrets
import string
from datetime import datetime, timezone
from pathlib import Path

import arabic_reshaper
import qrcode
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.ext.asyncio import AsyncSession

from config import BASE_DIR, settings
from db.models import Certificate

FONT_PATH = BASE_DIR / "assets" / "fonts" / "Amiri-Regular.ttf"
CERT_DIR = Path(settings.db_path).parent / "certificates" if settings.db_path else BASE_DIR / "data" / "certificates"

SAND = (250, 246, 238)
EMERALD = (14, 107, 78)
EMERALD_DARK = (10, 77, 56)
GOLD = (201, 162, 39)
INK = (38, 33, 26)

LEVEL_NAMES = {
    "A0": "التأسيس",
    "A1": "المبتدئ",
    "A2": "ما قبل المتوسط",
    "B1": "المتوسط",
    "B2": "فوق المتوسط",
}


def _ar(text: str) -> str:
    """Arab matnini to'g'ri ulangan + RTL ko'rinishga keltiradi."""
    return get_display(arabic_reshaper.reshape(text))


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_PATH), size)


def new_cert_id(level: str) -> str:
    # K37: kriptografik tasodif — `random` (Mersenne Twister) natijalari oldindan taxmin qilinishi mumkin;
    # ID tekshirish sahifasi (/api/verify) va ochiq PNG manzili shu qo'shimchaga tayanadi
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"ARB-{level}-{suffix}"


def _center(draw: ImageDraw.ImageDraw, y: int, text: str, font, fill, width: int):
    w = draw.textlength(text, font=font)
    draw.text(((width - w) / 2, y), text, font=font, fill=fill)


def render_png(
    cert_id: str,
    name: str,
    level: str,
    total: int,
    scores: dict,
    issued: str,
    verify_url: str,
    out_path: Path,
) -> None:
    W, H = 1200, 850
    img = Image.new("RGB", (W, H), SAND)
    d = ImageDraw.Draw(img)

    # Hoshiyalar
    d.rectangle([20, 20, W - 20, H - 20], outline=GOLD, width=6)
    d.rectangle([36, 36, W - 36, H - 36], outline=EMERALD, width=2)

    # Sarlavha
    _center(d, 60, "ARABIY", _font(64), EMERALD_DARK, W)
    _center(d, 140, _ar("شَهادة إتمام دَورة المستوى"), _font(44), GOLD, W)
    _center(d, 205, "KURSNI TUGATGANLIK SERTIFIKATI", _font(22), INK, W)

    # Daraja muhri (aylantirilgan kvadrat effekti — romb)
    cx, cy, r = W // 2, 330, 70
    d.polygon(
        [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)],
        fill=EMERALD, outline=EMERALD_DARK,
    )
    lf = _font(52)
    lw = d.textlength(level, font=lf)
    d.text((cx - lw / 2, cy - 34), level, font=lf, fill=SAND)
    _center(d, cy + r + 10, _ar(LEVEL_NAMES.get(level, "")), _font(30), EMERALD, W)

    # Ism va ball
    _center(d, 480, name or "O'rganuvchi", _font(48), INK, W)
    _center(d, 548, f"Arabiy {level} kursini tugatdi", _font(26), EMERALD_DARK, W)
    _center(d, 590, f"Yakuniy imtihon: {total} / 100", _font(26), EMERALD_DARK, W)
    # 4-bo'lim darajaga qarab: A0/A1 — gapirish, A2+ — matn o'qish
    fourth_uz = "Matn" if scores.get("fourth") == "passage" else "Gapirish"
    parts = (
        f"O'qish {scores.get('reading', 0)}  ·  Tinglash {scores.get('listening', 0)}"
        f"  ·  Yozish {scores.get('writing', 0)}  ·  {fourth_uz} {scores.get('speaking', 0)}"
    )
    _center(d, 634, parts, _font(22), INK, W)

    # Halollik izohi — bu rasmiy CEFR guvohnomasi EMAS
    _center(
        d, 672,
        "Ichki kurs sertifikati · rasmiy CEFR guvohnomasi emas",
        _font(17), (138, 128, 113), W,
    )

    # Pastki qator: sana, ID
    d.text((70, H - 142), f"Sana: {issued}", font=_font(24), fill=INK)
    d.text((70, H - 104), f"ID: {cert_id}", font=_font(24), fill=INK)
    d.text((70, H - 70), verify_url, font=_font(18), fill=EMERALD_DARK)

    # QR
    qr = qrcode.QRCode(box_size=4, border=2)
    qr.add_data(verify_url)
    qr.make(fit=True)
    qimg = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qimg = qimg.resize((150, 150))
    img.paste(qimg, (W - 220, H - 220))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")


RANK_META = {
    1: ("🥇", "BIRINCHI O'RIN", "المَرْكَزُ الأَوَّل", (201, 162, 39)),
    2: ("🥈", "IKKINCHI O'RIN", "المَرْكَزُ الثَّانِي", (150, 150, 156)),
    3: ("🥉", "UCHINCHI O'RIN", "المَرْكَزُ الثَّالِث", (170, 118, 60)),
    4: ("🎗", "TO'RTINCHI O'RIN", "المَرْكَزُ الرَّابِع", (14, 107, 78)),
    5: ("🎗", "BESHINCHI O'RIN", "المَرْكَزُ الخَامِس", (14, 107, 78)),
}

# Davr: (arabcha sarlavha, o'zbekcha sarlavha, davr yorlig'i so'zi)
PERIOD_META = {
    "week": ("جَائِزَةُ الأُسْبُوع", "HAFTALIK REYTING SOVRINI", "Hafta"),
    "month": ("جَائِزَةُ الشَّهْر", "OYLIK REYTING SOVRINI", "Oy"),
}


def render_rank_png(
    cert_id: str,
    name: str,
    rank: int,
    xp: int,
    period_label: str,
    verify_url: str,
    out_path: Path,
    period: str = "week",
) -> None:
    """Reyting sovrini (haftalik/oylik) — daraja sertifikatidan farqli dizayn."""
    _, title_uz, title_ar, accent = RANK_META.get(rank, RANK_META[3])
    head_ar, head_uz, label_word = PERIOD_META.get(period, PERIOD_META["week"])
    W, H = 1200, 850
    img = Image.new("RGB", (W, H), SAND)
    d = ImageDraw.Draw(img)

    d.rectangle([20, 20, W - 20, H - 20], outline=accent, width=6)
    d.rectangle([36, 36, W - 36, H - 36], outline=EMERALD, width=2)

    _center(d, 60, "ARABIY", _font(64), EMERALD_DARK, W)
    _center(d, 140, _ar(head_ar), _font(44), accent, W)
    _center(d, 205, head_uz, _font(22), INK, W)

    # O'rin doirasi
    cx, cy, r = W // 2, 335, 78
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent, outline=EMERALD_DARK, width=3)
    rf = _font(76)
    rt = str(rank)
    rw = d.textlength(rt, font=rf)
    d.text((cx - rw / 2, cy - 50), rt, font=rf, fill=SAND)
    _center(d, cy + r + 12, _ar(title_ar), _font(30), EMERALD, W)

    _center(d, 500, name or "O'rganuvchi", _font(48), INK, W)
    _center(d, 570, title_uz, _font(30), EMERALD_DARK, W)
    _center(d, 618, f"{label_word} XP: {xp}  ·  {period_label}", _font(22), INK, W)

    d.text((70, H - 145), f"{label_word}: {period_label}", font=_font(24), fill=INK)
    d.text((70, H - 105), f"ID: {cert_id}", font=_font(24), fill=INK)
    d.text((70, H - 68), verify_url, font=_font(18), fill=EMERALD_DARK)

    qr = qrcode.QRCode(box_size=4, border=2)
    qr.add_data(verify_url)
    qr.make(fit=True)
    qimg = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qimg = qimg.resize((150, 150))
    img.paste(qimg, (W - 220, H - 220))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")


async def issue_rank_certificate(
    session: AsyncSession,
    user_id: int,
    name: str,
    rank: int,
    xp: int,
    period_label: str,
    period: str = "week",
) -> Certificate:
    """Reyting sovrini (haftalik / oylik top-3) sertifikatini yaratadi."""
    prefix = "W" if period == "week" else "M"
    cert_id = new_cert_id(f"{prefix}{rank}")
    issued = datetime.now(timezone.utc).replace(tzinfo=None)
    base_url = settings.webapp_url or "https://arabiy.digitalcfo.uz"
    verify_url = f"{base_url}/api/verify/{cert_id.split('-')[-1]}"

    png_path = CERT_DIR / f"{cert_id}.png"
    render_rank_png(
        cert_id, name, rank, xp, period_label, verify_url, png_path, period
    )

    cert = Certificate(
        cert_id=cert_id,
        user_id=user_id,
        kind=period,  # "week" | "month"
        level=f"{prefix}{rank}",
        score=xp,
        scores_json=json.dumps({"rank": rank, "period": period, "label": period_label}),
        holder_name=name,
        issued_at=issued,
        png_path=str(png_path),
        pdf_path="",
    )
    session.add(cert)
    await session.commit()
    await session.refresh(cert)
    return cert


async def issue_weekly_certificate(
    session: AsyncSession,
    user_id: int,
    name: str,
    rank: int,
    weekly_xp: int,
    week_label: str,
) -> Certificate:
    """Orqaga moslik uchun — haftalik sovrin (issue_rank_certificate ustidagi qulaylik)."""
    return await issue_rank_certificate(
        session, user_id, name, rank, weekly_xp, week_label, period="week"
    )


MOCK_CRITERIA_UZ = (("vocab", "Lug'at"), ("grammar", "Grammatika"), ("content", "Mazmun"), ("pron", "Talaffuz"))


def render_mock_png(
    cert_id: str,
    name: str,
    mock_title: str,
    level: str,
    score: int,
    criteria: dict,
    issued: str,
    verify_url: str,
    out_path: Path,
) -> None:
    """Speaking mock imtihoni natijasi — ulashish uchun rasm (bepul reklama)."""
    W, H = 1200, 850
    img = Image.new("RGB", (W, H), SAND)
    d = ImageDraw.Draw(img)

    d.rectangle([20, 20, W - 20, H - 20], outline=EMERALD, width=6)
    d.rectangle([36, 36, W - 36, H - 36], outline=GOLD, width=2)

    _center(d, 60, "ARABIY", _font(64), EMERALD_DARK, W)
    _center(d, 140, _ar("شَهَادَةُ اِمْتِحَانِ المُحَادَثَة"), _font(44), GOLD, W)
    _center(d, 205, "SPEAKING MOCK IMTIHONI NATIJASI", _font(22), INK, W)

    # Ball doirasi
    cx, cy, r = W // 2, 335, 80
    accent = EMERALD if score >= 80 else GOLD if score >= 60 else (170, 118, 60)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent, outline=EMERALD_DARK, width=3)
    sf = _font(60)
    st = f"{score}"
    sw = d.textlength(st, font=sf)
    d.text((cx - sw / 2, cy - 42), st, font=sf, fill=SAND)
    pf = _font(22)
    pw = d.textlength("/100", font=pf)
    d.text((cx - pw / 2, cy + 24), "/100", font=pf, fill=SAND)

    _center(d, 450, name or "O'rganuvchi", _font(48), INK, W)
    _center(d, 518, f"{mock_title}  ·  daraja {level}", _font(28), EMERALD_DARK, W)
    parts = "  ·  ".join(
        f"{uz} {criteria.get(k)}" for k, uz in MOCK_CRITERIA_UZ if (criteria.get(k) or -1) >= 0
    )
    _center(d, 566, parts, _font(22), INK, W)
    _center(
        d, 612,
        "5 savollik og'zaki imtihon · AI ustoz baholadi · rasmiy guvohnoma emas",
        _font(17), (138, 128, 113), W,
    )

    d.text((70, H - 142), f"Sana: {issued}", font=_font(24), fill=INK)
    d.text((70, H - 104), f"ID: {cert_id}", font=_font(24), fill=INK)
    d.text((70, H - 70), verify_url, font=_font(18), fill=EMERALD_DARK)

    qr = qrcode.QRCode(box_size=4, border=2)
    qr.add_data(verify_url)
    qr.make(fit=True)
    qimg = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qimg = qimg.resize((150, 150))
    img.paste(qimg, (W - 220, H - 220))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")


async def issue_mock_certificate(
    session: AsyncSession,
    user_id: int,
    name: str,
    mock_id: str,
    mock_title: str,
    level: str,
    score: int,
    criteria: dict,
) -> Certificate:
    """Mock imtihoni sertifikati (kind="mock") — shaxsiy rekord bo'lganda beriladi."""
    cert_id = new_cert_id("MK")
    issued = datetime.now(timezone.utc).replace(tzinfo=None)
    base_url = settings.webapp_url or "https://arabiy.digitalcfo.uz"
    verify_url = f"{base_url}/api/verify/{cert_id.split('-')[-1]}"

    png_path = CERT_DIR / f"{cert_id}.png"
    render_mock_png(
        cert_id, name, mock_title, level, score, criteria,
        issued.strftime("%d.%m.%Y"), verify_url, png_path,
    )
    cert = Certificate(
        cert_id=cert_id,
        user_id=user_id,
        kind="mock",
        level=level,
        score=score,
        scores_json=json.dumps({"mock_id": mock_id, "title": mock_title, **criteria}),
        holder_name=name,
        issued_at=issued,
        png_path=str(png_path),
        pdf_path="",
    )
    session.add(cert)
    await session.commit()
    await session.refresh(cert)
    return cert


def render_pdf(png_path: Path, pdf_path: Path) -> None:
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.pdfgen import canvas

    page = landscape(A4)
    c = canvas.Canvas(str(pdf_path), pagesize=page)
    pw, ph = page
    # PNG nisbatini saqlab markazga joylashtiramiz
    img = Image.open(png_path)
    iw, ih = img.size
    scale = min(pw / iw, ph / ih)
    w, h = iw * scale, ih * scale
    c.drawImage(str(png_path), (pw - w) / 2, (ph - h) / 2, w, h)
    c.showPage()
    c.save()


async def issue_certificate(
    session: AsyncSession,
    user_id: int,
    name: str,
    level: str,
    total: int,
    scores: dict,
) -> Certificate:
    cert_id = new_cert_id(level)
    issued = datetime.now(timezone.utc).replace(tzinfo=None)
    base_url = settings.webapp_url or "https://arabiy.digitalcfo.uz"
    verify_url = f"{base_url}/api/verify/{cert_id.split('-')[-1]}"

    png_path = CERT_DIR / f"{cert_id}.png"
    pdf_path = CERT_DIR / f"{cert_id}.pdf"
    render_png(
        cert_id, name, level, total, scores,
        issued.strftime("%d.%m.%Y"), verify_url, png_path,
    )
    try:
        render_pdf(png_path, pdf_path)
    except Exception:
        pdf_path = Path("")

    cert = Certificate(
        cert_id=cert_id,
        user_id=user_id,
        level=level,
        score=total,
        scores_json=json.dumps(scores),
        holder_name=name,
        issued_at=issued,
        png_path=str(png_path),
        pdf_path=str(pdf_path) if pdf_path else "",
    )
    session.add(cert)
    await session.commit()
    await session.refresh(cert)
    return cert
