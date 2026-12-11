"""🎁 «Mening 2026 yilim» API (K43): yillik hisobot + ulashish rasmi."""

import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from db.models import User
from db.session import get_session
from services import referral, share_card, year_review
from services.stats import _today
from services.telegram_auth import get_current_user

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v2/year")


@router.get("")
async def year_info(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Joriy yil hisoboti; `open` — oyna ochiqmi (dekabr o'rtasi — yanvar oxiri)."""
    data = await year_review.compute(session, user, year_review.YEAR)
    if not data["empty"]:
        await year_review.mark(session, user.id, "opened_at")  # endi o'zi qayta ochilmaydi
    return {**data, "open": year_review.is_open(_today())}


class ShareBody(BaseModel):
    send: bool = False


@router.post("/share")
async def year_share(
    body: ShareBody,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Yil yakuni kartasi (PNG, story 9:16) — /api/share/<fayl> orqali ochiq; send=true — botga ham."""
    data = await year_review.compute(session, user, year_review.YEAR)
    if data["empty"]:
        raise HTTPException(status_code=404, detail="Bu yil hali natija yo'q")
    ref = referral.link_for(user)
    share_card.SHARE_DIR.mkdir(parents=True, exist_ok=True)
    for old in share_card.SHARE_DIR.glob(f"year_{user.id}_*.png"):
        try:
            old.unlink()
        except OSError:
            pass
    name = f"year_{user.id}_{secrets.token_hex(8)}.png"
    path = share_card.SHARE_DIR / name
    year_review.render_card(data, ref, settings.bot_username, path)
    cap = year_review.caption(data, ref)
    rel = f"/api/share/{name}"
    origin = share_card.public_origin()

    sent = False
    bot = getattr(request.app.state, "bot", None)
    if body.send and bot:
        try:
            from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup

            kb = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="👥 Do'stlarga ulashish", url=referral.share_url(user))]]
            )
            await bot.send_photo(user.tg_id, FSInputFile(path), caption=cap, reply_markup=kb)
            sent = True
            await year_review.mark(session, user.id, "shared_at")  # do'stlarga forward uchun botga oldi
        except Exception as e:  # botni bloklagan / vaqtinchalik xato
            log.info("yil kartasi yuborilmadi (%s): %r", user.tg_id, e)
    return {
        "url": f"{origin}{rel}" if origin else rel,
        "path": rel,
        "sent": sent,
        "caption": cap,
        "ref_link": ref,
    }
