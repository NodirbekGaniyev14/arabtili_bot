"""/vip_sarf — har VIP (va to'lagan har kim) bo'yicha AI sarfi so'mda va to'lov (2026-12-02)."""

from datetime import timedelta

import pytest

from db.models import AiUsage, LiveSession, PaymentRequest, utcnow
from services import admin


def _usage(user_id, feature, model, t_in=0, t_out=0, c_read=0, c_write=0, ago_days=1):
    return AiUsage(
        user_id=user_id, feature=feature, model=model, tokens_in=t_in, tokens_out=t_out,
        cache_read=c_read, cache_write=c_write, created_at=utcnow() - timedelta(days=ago_days),
    )


@pytest.fixture
def rate(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "usd_uzs", 10_000)  # hisob oson bo'lsin: $1 = 10 000 so'm


@pytest.mark.asyncio
async def test_report_compares_cost_with_payment(session, make_user, rate):
    now = utcnow()
    heavy = await make_user("Og'ir", username="ogir", vip_until=now + timedelta(days=10))
    light = await make_user("Yengil", vip_until=now + timedelta(days=20))
    trial = await make_user("Sinov", vip_until=now + timedelta(days=1))
    free = await make_user("Bepul")
    lapsed = await make_user("Tugagan", vip_until=now - timedelta(days=2))  # to'lagan, VIP tugagan

    # Og'ir: Sonnet 5.5 — 1M chiqish token = $10 = 100 000 so'm > 90 000 to'lov → ❌
    session.add(_usage(heavy.id, "tutor", "claude-sonnet-5-5", t_out=1_000_000))
    # Yengil: Haiku 4.5 — 1M kirish = $1 = 10 000 so'm < 45 000 → ✅
    session.add(_usage(light.id, "tutor", "claude-haiku-4-5-20251001", t_in=1_000_000))
    session.add(_usage(light.id, "writing", "claude-sonnet-5-5", t_in=0))
    # Bepul: $0.50 (Haiku 4.5, 100k chiqish)
    session.add(_usage(free.id, "lesson_writ", "claude-haiku-4-5-20251001", t_out=100_000))
    # Oynadan tashqari — hisobga olinmaydi
    session.add(_usage(heavy.id, "tutor", "claude-sonnet-5-5", t_out=5_000_000, ago_days=40))
    # Gemini (tarix): $2
    session.add(LiveSession(user_id=heavy.id, seconds=600, cost_usd=2.0, created_at=now - timedelta(days=3)))

    for uid, amount in ((heavy.id, 90_000), (light.id, 90_000), (lapsed.id, 40_000)):
        session.add(PaymentRequest(user_id=uid, plan="1oy", amount=amount, status="approved", days=30,
                                   created_at=now - timedelta(days=5), decided_at=now - timedelta(days=5)))
    session.add(PaymentRequest(user_id=trial.id, plan="1oy", amount=90_000, status="rejected",
                               created_at=now - timedelta(days=2)))
    await session.commit()

    text = await admin.cost_vs_payments(session, 30)
    assert "oxirgi 30 kun" in text and "1$ = 10 000 so'm" in text
    # Jami: heavy $10 + $2 Gemini, light $1, free $0.50 = $13.50
    assert "AI sarfi: <b>$13.50 ≈ 135 000</b>" in text
    assert "VIP va to'laganlar (4): $13.00 ≈ 130 000" in text
    assert "bepul o'quvchilar (1): $0.50 ≈ 5 000" in text
    assert "shundan Gemini (o'chirilgan, tarix): $2.00" in text
    assert "To'lovlar: 3 kishi · <b>220 000</b> so'm" in text, "rad etilgan chek kirmaydi"
    assert "Farq (to'lov − AI): <b>+85 000</b>" in text

    lines = text.splitlines()
    heavy_line = next(l for l in lines if "Og'ir" in l)
    assert "AI $12.00 ≈ 120 000" in heavy_line and "💬 1" in heavy_line and "📞 1" in heavy_line
    assert "to'lov <b>90 000</b> ❌" in heavy_line
    assert "to'lov <b>90 000</b> ✅" in next(l for l in lines if "Yengil" in l)
    assert "to'lovsiz (sinov/taklif/admin)" in next(l for l in lines if "Sinov" in l)
    tugagan = next(l for l in lines if "Tugagan" in l)
    assert "VIP tugagan" in tugagan and "AI ishlatmagan" in tugagan
    # eng ko'p sarflagan birinchi
    order = [l for l in lines if l.startswith("• ") and any(n in l for n in ("Og'ir", "Yengil", "Sinov", "Tugagan"))]
    assert "Og'ir" in order[0]
    assert "Bepul" in text.split("Eng ko'p sarflagan bepul")[1]


@pytest.mark.asyncio
async def test_report_empty_and_html_safe(session, make_user, rate):
    text = await admin.cost_vs_payments(session, 7)
    assert "oxirgi 7 kun" in text and "AI sarfi: <b>$0.00 ≈ 0</b>" in text and "• yo'q" in text
    assert "Farq (to'lov − AI): <b>+0</b>" in text

    await make_user("<b>Hack</b>", vip_until=utcnow() + timedelta(days=3))
    await session.commit()
    text = await admin.cost_vs_payments(session, 7)
    assert "&lt;b&gt;Hack&lt;/b&gt;" in text and "<b>Hack</b>" not in text


@pytest.mark.asyncio
async def test_report_caps_long_vip_list(session, make_user, rate):
    for i in range(admin.VIP_LIST_MAX + 3):
        await make_user(f"V{i}", vip_until=utcnow() + timedelta(days=5))
    await session.commit()
    text = await admin.cost_vs_payments(session, 30)
    assert f"VIP va to'laganlar ({admin.VIP_LIST_MAX + 3})" in text and "… yana 3 ta" in text


def test_truncated_feature_names_get_labels():
    """Bazada «lesson_writing» 12 belgiga qisqargan — /ustoz da xom «lesson_writi» chiqardi."""
    from services import ai_usage

    assert ai_usage.feature_label("lesson_writi") == "📝 Dars yozuvi (AI)"
    assert ai_usage.feature_label("tutor") == "💬 Suhbat"
    assert ai_usage.feature_label("noma'lum") == "noma'lum"
    assert admin._feature_icon("lesson_writi") == "📝" and admin._feature_icon("noma'lum") == "•"
