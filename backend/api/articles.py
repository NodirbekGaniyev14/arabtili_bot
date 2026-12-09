"""K41: 📰 Maqolalar API — ro'yxat, maqola, javoblarni tekshirish (XP maqola uchun bir marta)."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Plan, User, XpLog
from db.session import get_session
from services import articles
from services.telegram_auth import get_current_user

router = APIRouter(prefix="/api/v2/articles")


async def _level(session: AsyncSession, user_id: int) -> str:
    plan = (
        await session.execute(
            select(Plan.level).where(Plan.user_id == user_id).order_by(Plan.id.desc()).limit(1)
        )
    ).scalar_one_or_none()
    lv = (plan or "A0").upper()
    return lv if lv in articles.LEVELS else "A0"


async def _done_ids(session: AsyncSession, user_id: int) -> set[str]:
    rows = (
        await session.execute(
            select(XpLog.source).where(
                XpLog.user_id == user_id, XpLog.source.like(articles.SOURCE + "%"), XpLog.amount > 0
            )
        )
    ).scalars()
    return {s[len(articles.SOURCE):] for s in rows}


@router.get("")
async def list_articles(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Hamma darajalar (o'quvchi o'z darajasidan boshqasini ham o'qiy oladi) + o'qilganlari."""
    done = await _done_ids(session, user.id)
    return {
        "level": await _level(session, user.id),
        "levels": [
            {
                "level": lv,
                "articles": [{**articles.card({**a, "level": lv}), "done": a["id"] in done} for a in articles.load_level(lv)],
            }
            for lv in articles.LEVELS
        ],
    }


@router.get("/{article_id}")
async def get_article(article_id: str, user: User = Depends(get_current_user)):
    a = articles.get(article_id[:16])
    if not a:
        raise HTTPException(status_code=404, detail="Maqola topilmadi")
    return articles.public(a)


class CheckBody(BaseModel):
    answers: list[str] = Field(max_length=10)


@router.post("/{article_id}/check")
async def check_article(
    article_id: str,
    body: CheckBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Savollar serverda baholanadi. XP — maqola uchun faqat bir marta (birinchi muvaffaqiyatli urinish)."""
    a = articles.get(article_id[:16])
    if not a:
        raise HTTPException(status_code=404, detail="Maqola topilmadi")
    r = articles.grade(a, [s[:200] for s in body.answers])
    xp = articles.xp_for(r["correct"])
    if xp > 0 and a["id"] in await _done_ids(session, user.id):
        xp = 0
    if xp > 0:
        session.add(XpLog(user_id=user.id, amount=xp, source=f"{articles.SOURCE}{a['id']}"))
        await session.commit()
    return {**r, "xp": xp}
