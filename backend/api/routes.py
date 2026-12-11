import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    ClientError,
    Placement,
    Plan,
    Progress,
    User,
    UserWord,
    XpLog,
)
from services import roots as roots_svc
from db.session import get_session
from services.ai import generate_plan
from services.course import course_all_levels, start_lesson_for
from services.achievements import check_and_award, list_achievements
from services.ai import XP_BY_MINUTES
from services.league import leaderboard
from services import feedback as feedback_svc
from services import placement as placement_svc
from services import profile as profile_svc
from services.srs import GRADES, apply_grade, refresh_card, seed_user_words
from services.stats import (
    _today,
    completed_lesson_ids,
    profile_extras,
    user_stats,
)
from services.telegram_auth import get_current_user

router = APIRouter(prefix="/api")


def plan_to_dict(plan: Plan) -> dict:
    return {
        "level": plan.level,
        "level_reason": plan.level_reason,
        "target_level": plan.target_level,
        "target_date": plan.target_date,
        "daily_xp_goal": plan.daily_xp_goal,
        "daily_minutes": plan.daily_minutes,
        "focus_areas": json.loads(plan.focus_areas_json),
        "module_order": json.loads(plan.module_order_json),
        "weekly_schedule": json.loads(plan.weekly_schedule_json),
        "motivation": plan.motivation,
        # Daraja qaysi versiyadagi placement testi bilan aniqlangan.
        # Joriy versiyadan past bo'lsa — ilova bir martalik qayta test so'raydi.
        "placement_version": plan.placement_version or 0,
        "placement_current": placement_svc.PLACEMENT_VERSION,
        # K22.1: onboarding tugagach ilova shu darsni darhol ochadi
        "start_lesson": plan.start_lesson or "a0-01",
    }


async def latest_plan(session: AsyncSession, user_id: int) -> Plan | None:
    result = await session.execute(
        select(Plan).where(Plan.user_id == user_id).order_by(Plan.id.desc()).limit(1)
    )
    return result.scalar_one_or_none()


@router.get("/health")
async def health():
    return {"status": "ok", "app": "Arabiy"}


@router.get("/me")
async def me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    plan = await latest_plan(session, user.id)
    plan_order = json.loads(plan.module_order_json) if plan else None
    await seed_user_words(session, user.id)
    stats = await user_stats(session, user.id, plan_order)
    from services import billing, daily, first_day, writing

    w_text = writing.text_for(plan.level if plan else "A0")
    w_row = await writing.period_row(session, user.id, writing.period_key())

    return {
        "name": user.name,
        "has_plan": plan is not None,
        "plan": plan_to_dict(plan) if plan else None,
        "stats": stats,
        # K20.4 yangi foydalanuvchi: «Jamal bilan tanishing» kartasi (3 kun, ustoz bilan gaplashmagan)
        "intro_pending": await first_day.intro_pending(session, user),
        "intro_topic": first_day.INTRO_TOPIC,
        # K19.2 yozuv mashqi (2 kunda bir matn): bosh sahifa vazifasi
        "writing": {
            "period": writing.period_key(),
            "title": w_text["title_uz"],
            "kind": w_text["kind"],
            "done": bool(w_row and w_row.attempts > 0),
            "score": w_row.score if w_row else 0,
        },
        # VIP tarif (AI ustoz) — bosh sahifa kartasi va profil uchun
        "vip": billing.is_vip(user),
        "vip_days_left": billing.vip_days_left(user),
        "vip_price": billing.price_summary(user),  # K29: odamning haqiqiy narxi
        # Kunlik speaking savoli (bosh sahifa kartasi): bajarildimi, streak
        "daily": await daily.status(session, user.id),
        # K43 🎁 «Mening yilim»: hali ochmagan bo'lsa ilovada story bir marta o'zi ochiladi
        "year_pending": await _year_pending(session, user),
    }


async def _year_pending(session: AsyncSession, user: User) -> bool:
    from services import year_review
    from services.stats import _today

    try:
        return await year_review.pending(session, user, _today())
    except Exception:  # noqa: BLE001 — bosh sahifani hech qachon yiqitmasin
        return False


@router.get("/modules")
async def modules_list(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    plan = await latest_plan(session, user.id)
    level = plan.level if plan else "A0"
    done = await completed_lesson_ids(session, user.id)
    return course_all_levels(done, current_level=level)


SESSION_LIMIT = 20  # bitta takror sessiyasidagi maksimal kartalar


@router.get("/words/recent")
async def words_recent(
    days: int = 7,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """K22.4 «Yangi so'zlarim»: so'nggi N kunda kartotekaga qo'shilgan so'zlar, Toshkent kuni bo'yicha
    (yangi kun oldinda). Manba farqi yo'q — dars, AI ustoz, lug'at, o'zak: hammasi user_words."""
    from datetime import datetime, timedelta

    from services.stats import TASHKENT_OFFSET, _local_date, _today

    days = max(1, min(days, 30))
    since = datetime.combine(_today() - timedelta(days=days - 1), datetime.min.time()) - TASHKENT_OFFSET
    rows = (
        await session.execute(
            select(UserWord)
            .where(UserWord.user_id == user.id, UserWord.created_at >= since, UserWord.kind != "letter")
            .order_by(UserWord.created_at.desc(), UserWord.id.desc())
        )
    ).scalars().all()
    by_day: dict[str, list[dict]] = {}
    for w in rows:
        refresh_card(w)  # eskirgan tarjima bo'lsa yangilanadi (commit quyida)
        key = _local_date(w.created_at).isoformat() if w.created_at else _today().isoformat()
        by_day.setdefault(key, []).append(
            {"ar": w.ar, "translit": w.translit or "", "uz": w.uz or "", "audio": w.audio or "", "kind": w.card_type or w.kind or "word"}
        )
    if session.dirty:
        await session.commit()
    return {
        "days": [{"day": d, "words": ws} for d, ws in sorted(by_day.items(), reverse=True)],
        "total": len(rows),
    }


@router.get("/review")
async def review_cards(
    deck: str | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await seed_user_words(session, user.id)
    today = _today().isoformat()

    all_due = (
        (
            await session.execute(
                select(UserWord)
                .where(UserWord.user_id == user.id, UserWord.due_date <= today)
                .order_by(UserWord.due_date, UserWord.id)
            )
        )
        .scalars()
        .all()
    )

    # Deck bo'yicha soni (MSA / Hijoziy almashtirgich uchun)
    msa_due = sum(1 for w in all_due if w.deck != "hejazi")
    hejazi_due = sum(1 for w in all_due if w.deck == "hejazi")

    # Tanlangan deck bo'yicha filtrlash (bo'lmasa — hammasi)
    rows = all_due
    if deck in ("msa", "hejazi"):
        rows = [w for w in all_due if (w.deck == "hejazi") == (deck == "hejazi")]

    # Eskirgan tarjima/translit (kontent tuzatilgan) — joriy matn bilan yangilash
    if any([refresh_card(w) for w in rows[:SESSION_LIMIT]]):
        await session.commit()

    cards = [
        {
            "id": w.id,
            "ar": w.ar,
            "translit": w.translit,
            "uz": w.uz,
            "audio": w.audio,
            "kind": w.kind,
            "deck": w.deck,
        }
        for w in rows[:SESSION_LIMIT]
    ]
    return {
        "cards": cards,
        "total_due": len(rows),
        "msa_due": msa_due,
        "hejazi_due": hejazi_due,
    }


class ReviewAnswerBody(BaseModel):
    word_id: int
    grade: str


@router.post("/review/answer")
async def review_answer(
    body: ReviewAnswerBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if body.grade not in GRADES:
        raise HTTPException(status_code=422, detail="Noto'g'ri baho")

    word = (
        await session.execute(
            select(UserWord).where(
                UserWord.id == body.word_id, UserWord.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if word is None:
        raise HTTPException(status_code=404, detail="Karta topilmadi")

    # K28 pentest: XP faqat muddati kelgan karta uchun — ilgari bitta kartani cheksiz baholab XP yig'ilardi
    was_due = (word.due_date or "") <= _today().isoformat()
    apply_grade(word, body.grade)

    xp = 0
    if body.grade != "again" and was_due:
        xp = 1
        session.add(XpLog(user_id=user.id, amount=xp, source="review"))

    session.add(word)
    await session.commit()

    stats = await user_stats(session, user.id, None)
    new_badges = await check_and_award(session, user.id, stats["streak"])

    return {
        "xp": xp,
        "interval_days": word.interval_days,
        "due_date": word.due_date,
        "new_badges": new_badges,
    }


@router.get("/leaderboard")
async def leaderboard_route(
    period: str = "week",
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if period not in ("week", "month", "all"):
        period = "week"
    return await leaderboard(session, user.id, period)


# ──────────────── Daraja aniqlash testi (placement, AI'siz) ────────────────


@router.get("/placement/next")
async def placement_next(
    passed: str = "",
    user: User = Depends(get_current_user),
):
    """Keyingi bosqich savollari.

    `passed` — shu paytgacha bo'lgan natijalar, masalan "A0:1,A1:0".
    Bo'sh bo'lsa test boshidan (A0) beriladi.
    """
    results: dict[str, bool] = {}
    for part in filter(None, passed.split(",")):
        tier, _, ok = part.partition(":")
        if tier in placement_svc.TIERS:
            results[tier] = ok == "1"

    tier = placement_svc.next_tier(results)
    if tier is None:
        level = placement_svc.decide_level(results)
        return {
            "done": True,
            "level": level,
            "reason": placement_svc.level_reason(level, results),
        }
    return {
        "done": False,
        "tier": tier,
        "tier_title": placement_svc.tier_title(tier),
        "tier_index": placement_svc.TIERS.index(tier) + 1,
        "tier_count": len(placement_svc.TIERS),
        "pass_ratio": placement_svc.pass_ratio(),
        "items": placement_svc.tier_questions(tier),
    }


class PlacementFinish(BaseModel):
    """Test tugagach yakuniy natija — daraja saqlanadi."""

    results: dict[str, bool] = Field(default_factory=dict)


@router.post("/placement/finish")
async def placement_finish(
    body: PlacementFinish,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    results = {
        t: bool(v) for t, v in body.results.items() if t in placement_svc.TIERS
    }
    level = placement_svc.decide_level(results)
    reason = placement_svc.level_reason(level, results)
    start = start_lesson_for(level)

    plan = (
        await session.execute(
            select(Plan).where(Plan.user_id == user.id).order_by(Plan.id.desc()).limit(1)
        )
    ).scalar_one_or_none()

    if plan:
        plan.level = level
        plan.level_reason = reason
        plan.start_lesson = start
        plan.placement_version = placement_svc.PLACEMENT_VERSION
        session.add(plan)
        await session.commit()

    session.add(
        Placement(
            user_id=user.id,
            answers_json=json.dumps({"source": "placement_v2"}, ensure_ascii=False),
            test_json=json.dumps(results, ensure_ascii=False),
        )
    )
    await session.commit()

    return {
        "level": level,
        "reason": reason,
        "start_lesson": start,
        "saved": plan is not None,
    }


@router.get("/achievements")
async def achievements_route(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await list_achievements(session, user.id)


# ─────────────────────── Root Lab (o'zak-vazn) ───────────────────────


@router.get("/roots")
async def roots_list(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    seen = await roots_svc.seen_roots(session, user.id)
    items = roots_svc.roots_summary()
    for it in items:
        it["seen"] = it["root"] in seen
    return {"roots": items, "seen_count": len(seen), "total": len(items)}


@router.get("/roots/{root:path}")
async def root_detail(
    root: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    detail = roots_svc.root_detail(root)
    if detail is None:
        raise HTTPException(status_code=404, detail="O'zak topilmadi")
    await roots_svc.record_seen(session, user.id, root)
    return detail


class AddRootCardsBody(BaseModel):
    root: str


@router.post("/roots/add-to-srs")
async def add_root_to_srs(
    body: AddRootCardsBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """O'zak + uning so'zlarini SRS kartotekasiga qo'shadi (Root Lab'dan)."""
    detail = roots_svc.root_detail(body.root)
    if detail is None:
        raise HTTPException(status_code=404, detail="O'zak topilmadi")

    from services.stats import _today

    existing = set(
        (
            await session.execute(
                select(UserWord.ar).where(UserWord.user_id == user.id)
            )
        ).scalars()
    )
    today = _today().isoformat()
    added = 0

    # O'zak kartasi
    cognates = ", ".join(detail.get("uz_cognates", [])[:5])
    root_back = f"{detail['meaning_uz']} → {cognates}"
    if detail["root"] not in existing:
        session.add(
            UserWord(
                user_id=user.id, ar=detail["root"], uz=root_back,
                audio=detail.get("audio", ""), kind="root",
                card_type="root", deck="msa", due_date=today,
            )
        )
        existing.add(detail["root"])
        added += 1

    # Yasalgan so'zlar
    for d in detail.get("derived", []):
        if d["ar"] in existing:
            continue
        session.add(
            UserWord(
                user_id=user.id, ar=d["ar"], translit=d.get("uz_cognate", ""),
                uz=d["uz"], audio=d.get("audio", ""), kind="word",
                card_type="word", deck="msa", due_date=today,
            )
        )
        existing.add(d["ar"])
        added += 1

    await session.commit()
    return {"added": added}


@router.get("/profile")
async def profile_route(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    plan = await latest_plan(session, user.id)
    plan_order = json.loads(plan.module_order_json) if plan else None
    stats = await user_stats(session, user.id, plan_order)
    extras = await profile_extras(session, user.id)
    achievements = await list_achievements(session, user.id)

    # Imtihon statistikasi (Hanyu uslubidagi STATISTIKA bo'limi uchun)
    from sqlalchemy import func

    from db.models import ExamAttempt

    exam_rows = (
        await session.execute(
            select(ExamAttempt).where(
                ExamAttempt.user_id == user.id,
                ExamAttempt.finished_at.isnot(None),
            )
        )
    ).scalars().all()
    exams_passed = sum(1 for a in exam_rows if a.passed)
    best_exam = max((a.total_score for a in exam_rows), default=0)

    cards_total = (
        await session.execute(
            select(func.count()).select_from(UserWord).where(UserWord.user_id == user.id)
        )
    ).scalar_one()
    # "Joriy xatolar" — kamida bir marta adashilgan va hozir takrori kelganlar
    mistakes_now = (
        await session.execute(
            select(func.count()).select_from(UserWord).where(
                UserWord.user_id == user.id,
                UserWord.lapses > 0,
                UserWord.due_date <= _today().isoformat(),
            )
        )
    ).scalar_one()

    # Onboarding'dagi maqsad (sabab) — oxirgi placementdan
    goal = ""
    pl = (
        await session.execute(
            select(Placement).where(Placement.user_id == user.id).order_by(Placement.id.desc()).limit(1)
        )
    ).scalar_one_or_none()
    if pl:
        goal = json.loads(pl.answers_json or "{}").get("goal", "")

    from db.models import DrillResult, MockResult, TutorMistake

    mistakes_n = (
        await session.execute(
            select(func.count()).select_from(TutorMistake).where(TutorMistake.user_id == user.id)
        )
    ).scalar_one()
    mock_n, mock_best = (
        await session.execute(
            select(func.count(), func.coalesce(func.max(MockResult.score), 0)).where(
                MockResult.user_id == user.id
            )
        )
    ).one()
    drill_n, drill_best = (
        await session.execute(
            select(func.count(), func.coalesce(func.max(DrillResult.score), 0)).where(
                DrillResult.user_id == user.id
            )
        )
    ).one()

    from services import referral

    return {
        "name": user.name,
        "username": user.username,
        "referral": await referral.stats(session, user),
        "speaking": {
            "mistakes": mistakes_n,
            "mock_attempts": mock_n,
            "mock_best": mock_best,
            "drill_attempts": drill_n,
            "drill_best": drill_best,
        },
        "level": plan.level if plan else "A0",
        "target_level": plan.target_level if plan else "",
        "target_date": plan.target_date if plan else "",
        "daily_minutes": plan.daily_minutes if plan else 20,
        "daily_xp_goal": plan.daily_xp_goal if plan else 30,
        "goal": goal,
        "exams_passed": exams_passed,
        "best_exam": best_exam,
        "cards_total": cards_total,
        "mistakes_now": mistakes_now,
        "stats": stats,
        **extras,
        "achievements": achievements,
    }


@router.post("/settings/reset-plan")
async def reset_plan(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Rejani tozalash — foydalanuvchi onboardingdan qayta o'tadi.
    XP/streak/progress/SRS saqlanadi."""
    from sqlalchemy import delete

    await session.execute(delete(Plan).where(Plan.user_id == user.id))
    await session.execute(delete(Placement).where(Placement.user_id == user.id))
    await session.commit()
    return {"ok": True}


@router.get("/practice/weak")
async def practice_weak(
    v: int = 1,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Zaif so'zlar testi (K42: services/weak.py) — zaiflik bali, 3 kunlik dam, 3 xil savol.

    K33.2: v=2 — savollar javobsiz, ball serverda (services/quiz_run.py)."""
    import random as _random

    from services import blind_quiz, quiz_run, weak
    from services.stats import _today

    if v < 2:
        raise HTTPException(status_code=426, detail="Ilova yangilangan — Telegram'ni yopib qayta oching")

    cards = (
        await session.execute(
            select(UserWord).where(UserWord.user_id == user.id, UserWord.card_type.in_(["word", "phrase"]))
        )
    ).scalars().all()
    words, mode = weak.pick(list(cards), _today())
    if not words:
        return {"items": [], "reason": "kam_soz"}

    items = weak.build(words, list(cards), _random.Random())
    _random.shuffle(items)
    items = [i for i in items if blind_quiz.supported(i)]
    try:
        run = await quiz_run.create_run(session, user.id, "weak", "", items)
    except quiz_run.TooManyRuns:
        raise HTTPException(status_code=429, detail="Juda ko'p urinish — bir necha daqiqa kutib, qayta urinib ko'ring")
    return {
        "items": blind_quiz.public_items(quiz_run.items_of(run)),
        "run": {"id": run.id, "passage_offset": 0},
        "mode": mode,
    }


class WeakCompleteBody(BaseModel):
    run_id: int | None = None


WEAK_MAX_ITEMS = 10  # /practice/weak shuncha savol beradi
WEAK_XP_DAILY_CAP = 50  # K28 pentest: kuniga ~5 sessiya; ilgari `correct` cheksiz — million XP


@router.post("/practice/weak/complete")
async def practice_weak_complete(
    body: WeakCompleteBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    from services import quiz_run, xp_guard
    from services.srs import reset_words

    if body.run_id is None:  # eski mijoz: correct/total yuboradi
        raise HTTPException(status_code=426, detail="Ilova yangilangan — Telegram'ni yopib qayta oching")
    run = await quiz_run.get_run(session, user.id, body.run_id, "weak")
    if run is None:
        raise HTTPException(status_code=409, detail="Urinish topilmadi yoki allaqachon yakunlangan")
    graded = await quiz_run.finish(session, run)  # K33.2: ball qulflangan javoblardan
    xp = await xp_guard.capped(session, user.id, "practice:weak", max(1, graded["correct"]), WEAK_XP_DAILY_CAP)
    session.add(XpLog(user_id=user.id, amount=xp, source="practice:weak"))
    await session.commit()
    await reset_words(session, user.id, graded["wrong_words"])
    await _mark_weak_ok(session, user.id, run)
    return {"xp_earned": xp, "correct": graded["correct"], "total": graded["total"]}


async def _mark_weak_ok(session: AsyncSession, user_id: int, run) -> None:
    """K42: to'g'ri topilgan so'z — 3 kun dam (`weak_ok`) va zaiflik bali pasayadi (`weak_wins`)."""
    import json as _json

    from services import quiz_run
    from services.stats import _today

    answers = _json.loads(run.answers_json or "{}")
    ok_words = [
        it.get("srs_word")
        for i, it in enumerate(quiz_run.items_of(run))
        if it.get("srs_word") and answers.get(str(i), {}).get("ok")
    ]
    if not ok_words:
        return
    rows = (
        await session.execute(select(UserWord).where(UserWord.user_id == user_id, UserWord.ar.in_(ok_words)))
    ).scalars().all()
    today = _today().isoformat()
    for w in rows:
        w.weak_ok = today
        w.weak_wins = (w.weak_wins or 0) + 1
    await session.commit()


class FeedbackBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    context: str = Field(default="", max_length=64)


FEEDBACK_DAILY_LIMIT = 15  # bir o'quvchidan sutkada (admin spam himoyasi)


@router.post("/feedback")
async def submit_feedback(
    body: FeedbackBody,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Ilova ichidan yuborilgan fikr — saqlanadi va adminga yetkaziladi."""
    from datetime import timedelta

    from db.models import Feedback, utcnow

    # K28 pentest: limit yo'q edi — skript adminni minglab xabar bilan to'ldira olardi
    sent_today = (
        await session.execute(
            select(func.count(Feedback.id)).where(
                Feedback.user_id == user.id,
                Feedback.source == "app",
                Feedback.created_at >= utcnow() - timedelta(days=1),
            )
        )
    ).scalar_one()
    if sent_today >= FEEDBACK_DAILY_LIMIT:
        return {"ok": True, "limited": True}
    fb = await feedback_svc.save(
        session, user.id, body.text.strip(), source="app", context=body.context
    )
    await feedback_svc.notify_admin(
        getattr(request.app.state, "bot", None), fb, user
    )
    return {"ok": True}


class IssueBody(BaseModel):
    kind: str = Field(max_length=16)
    context: str = Field(default="", max_length=64)
    label: str = Field(default="", max_length=64)
    ex_type: str = Field(default="", max_length=16)
    q: str = Field(default="", max_length=600)
    q_ar: str = Field(default="", max_length=300)
    options: list[str] = Field(default_factory=list, max_length=8)
    answer: str = Field(default="", max_length=300)
    given: str = Field(default="", max_length=300)
    audio: str = Field(default="", max_length=120)
    comment: str = Field(default="", max_length=600)


@router.post("/report-issue")
async def report_issue(
    body: IssueBody,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """K26 «Xatolik bormi?» — test savoli ostidagi xabar: savol surati adminga (#F, «✅ Tuzatildi» tugmasi)."""
    from datetime import timedelta

    from db.models import Feedback, utcnow

    if body.kind not in feedback_svc.ISSUE_KINDS:
        raise HTTPException(status_code=400, detail="Noma'lum tur")
    since = utcnow() - timedelta(days=1)
    recent = (
        await session.execute(
            select(Feedback.text).where(
                Feedback.user_id == user.id, Feedback.source == "issue", Feedback.created_at >= since
            )
        )
    ).scalars().all()
    given = body.given.strip()
    if not given and body.answer.strip():
        # K27: eski klient javobni yubormasa — yozma mashqda rad etilgan javob jurnalidan (#F70) olamiz
        from db.models import AnswerLog

        given = (
            await session.execute(
                select(AnswerLog.given)
                .where(
                    AnswerLog.user_id == user.id,
                    AnswerLog.expected == body.answer.strip()[:200],
                    AnswerLog.created_at >= utcnow() - timedelta(hours=3),
                )
                .order_by(AnswerLog.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none() or ""
    text = feedback_svc.issue_text(
        body.kind,
        label=body.label.strip(),
        ex_type=body.ex_type.strip(),
        q=body.q.strip(),
        q_ar=body.q_ar.strip(),
        options=[o.strip()[:300] for o in body.options],
        answer=body.answer.strip(),
        given=given,
        audio=body.audio.strip(),
        comment=body.comment.strip(),
    )
    if text in recent:
        return {"ok": True, "duplicate": True}  # shu savol bo'yicha allaqachon yuborilgan
    if len(recent) >= feedback_svc.ISSUE_DAILY_LIMIT:
        return {"ok": True, "limited": True}
    fb = await feedback_svc.save(session, user.id, text, source="issue", context=body.context or body.label)
    await feedback_svc.notify_admin(getattr(request.app.state, "bot", None), fb, user)
    return {"ok": True}


class NotifyBody(BaseModel):
    key: str = Field(max_length=16)
    on: bool


@router.get("/settings/notifications")
async def get_notifications(user: User = Depends(get_current_user)):
    """K26 bildirishnoma sozlamalari — qaysi bot xabarlari kelsin."""
    from services import notify_prefs

    return notify_prefs.public(user)


@router.post("/settings/notifications")
async def set_notification(
    body: NotifyBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    from services import notify_prefs

    try:
        notify_prefs.set_pref(user, body.key, body.on)
    except ValueError:
        raise HTTPException(status_code=400, detail="Noma'lum bildirishnoma turi")
    session.add(user)
    await session.commit()
    return notify_prefs.public(user)


class ClientErrorBody(BaseModel):
    message: str = Field(max_length=2000)
    context: str = Field(default="", max_length=128)


CLIENT_ERROR_DAILY_CAP = 50  # K37: bir o'quvchidan sutkada — buzilgan klient (yoki spam) bazani shishirmasin
_client_errors: dict[int, tuple[str, int]] = {}


@router.post("/client-error")
async def report_client_error(
    body: ClientErrorBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Player/ilovadagi JS xatosini backend logiga yozadi."""
    from services.quota import take_daily

    msg = (body.message or "").strip()
    if not msg:
        return {"ok": False}
    if not take_daily(_client_errors, user.id, CLIENT_ERROR_DAILY_CAP):
        return {"ok": False, "limited": True}
    session.add(
        ClientError(user_id=user.id, message=msg[:2000], context=body.context[:128])
    )
    await session.commit()
    print(f"⚠️ CLIENT-ERROR [{body.context}] user={user.tg_id}: {msg[:200]}")
    return {"ok": True}


class GoalBody(BaseModel):
    daily_minutes: int = Field(ge=1, le=240)


@router.post("/settings/goal")
async def update_goal(
    body: GoalBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    plan = await latest_plan(session, user.id)
    if plan is None:
        raise HTTPException(status_code=400, detail="Reja topilmadi")

    plan.daily_minutes = body.daily_minutes
    plan.daily_xp_goal = XP_BY_MINUTES.get(body.daily_minutes, 30)
    session.add(plan)
    await session.commit()

    return {
        "daily_minutes": plan.daily_minutes,
        "daily_xp_goal": plan.daily_xp_goal,
    }


class NameBody(BaseModel):
    name: str = Field(max_length=100)


@router.post("/settings/name")
async def update_name(
    body: NameBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Foydalanuvchi o'z ismini o'zgartiradi (sertifikat va reytingda ko'rinadi)."""
    name, error = profile_svc.validate_name(body.name)
    if error:
        raise HTTPException(status_code=400, detail=error)

    user.name = name
    session.add(user)
    await session.commit()
    return {"name": user.name}


class OnboardingBody(BaseModel):
    name: str = Field(max_length=64)
    goal: str
    self_level: str
    target: str
    duration: str
    focus: list[str]
    daily_minutes: int
    test: dict = Field(default_factory=dict)


ONBOARDING_AI_DAILY_CAP = 3
_onboarding_ai: dict[int, tuple[str, int]] = {}


@router.post("/onboarding")
async def onboarding(
    body: OnboardingBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    # HIMOYA: rejasi bor foydalanuvchi onboardingga qaytmasligi kerak.
    # (Ilgari server bir lahza javob bermasa ilova onboardingni ko'rsatardi —
    # shunda yangi reja yozilib, daraja va boshlash nuqtasi nolga tushardi.)
    # Haqiqiy qayta-onboarding /settings/reset-plan orqali bo'ladi — u avval
    # rejani o'chiradi, shuning uchun bu yerga kelganda reja bo'lmaydi.
    existing = await latest_plan(session, user.id)
    if existing is not None:
        return {"ai_used": False, "plan": plan_to_dict(existing), "kept": True}

    answers = body.model_dump(exclude={"test"})

    # Foydalanuvchi kiritgan ismni saqlaymiz
    if body.name.strip():
        user.name = body.name.strip()
        session.add(user)

    session.add(
        Placement(
            user_id=user.id,
            answers_json=json.dumps(answers, ensure_ascii=False),
            test_json=json.dumps(body.test, ensure_ascii=False),
        )
    )

    # K37: reset-plan + onboarding aylanmasi har safar AI chaqirardi — kuniga ONBOARDING_AI_DAILY_CAP tadan keyin
    # reja AI'siz (qoidaviy) tuziladi; o'quvchi farqni deyarli sezmaydi, xarajat cheksiz o'smaydi
    from services.quota import take_daily

    use_ai = take_daily(_onboarding_ai, user.id, ONBOARDING_AI_DAILY_CAP)
    generated, ai_used, usage = await generate_plan(answers, body.test, use_ai=use_ai)
    if usage:
        from services import ai_usage

        ai_usage.record(session, "onboarding", usage, user.id)

    plan = Plan(
        user_id=user.id,
        level=generated.level,
        level_reason=generated.level_reason,
        target_level=generated.target_level,
        target_date=generated.target_date,
        daily_xp_goal=generated.daily_xp_goal,
        daily_minutes=generated.daily_minutes,
        focus_areas_json=json.dumps(generated.focus_areas, ensure_ascii=False),
        module_order_json=json.dumps(generated.module_order, ensure_ascii=False),
        weekly_schedule_json=json.dumps(
            [d.model_dump() for d in generated.weekly_schedule], ensure_ascii=False
        ),
        motivation=generated.motivation,
        start_lesson=start_lesson_for(generated.level),
    )
    session.add(plan)
    await session.commit()

    return {"ai_used": ai_used, "plan": plan_to_dict(plan)}


# ─────────────────── Ma'lumotnoma: grammatika va lug'at ───────────────────


@router.get("/reference/stats")
async def reference_stats_route(user: User = Depends(get_current_user)):
    from services.reference import reference_stats

    return reference_stats()


@router.get("/reference/grammar")
async def reference_grammar(
    q: str = "",
    level: str = "",
    user: User = Depends(get_current_user),
):
    """Butun kurs bo'ylab grammatika qoidalari (qidiruv + daraja filtri)."""
    from services.reference import search_grammar

    return search_grammar(q[:100], level[:4].upper())


@router.get("/reference/vocab")
async def reference_vocab(
    q: str = "",
    level: str = "",
    offset: int = 0,
    user: User = Depends(get_current_user),
):
    """Butun kurs lug'ati — arabcha, transliteratsiya, o'zbekcha yoki o'zak bo'yicha."""
    from services.reference import search_vocab

    return search_vocab(q[:100], level[:4].upper(), limit=60, offset=max(0, offset))


# ──────────────────────── Lug'at bo'limi (K16) ────────────────────────


async def _known_words(session: AsyncSession, user_id: int) -> set[str]:
    """SRS kartotekasidagi so'zlar — «o'rganilgan» deb hisoblanadi."""
    rows = await session.execute(
        select(UserWord.ar).where(UserWord.user_id == user_id)
    )
    return set(rows.scalars())


def _norm(s: str) -> str:
    from services.reference import normalize

    return normalize(s)


async def _learn_words(
    session: AsyncSession, user_id: int, words: list[str]
) -> int:
    """Lug'at so'zlarini SRS kartotekasiga qo'shadi — takrorlanmaydi."""
    from services.vocab import word_by_ar

    known = await _known_words(session, user_id)
    today = _today().isoformat()
    added = 0
    for ar in words[:100]:
        w = word_by_ar(ar)
        if not w or w["ar"] in known:
            continue
        known.add(w["ar"])
        session.add(
            UserWord(
                user_id=user_id,
                ar=w["ar"],
                translit=w.get("translit", ""),
                uz=w.get("uz", ""),
                audio=w.get("audio", ""),
                kind="word",
                card_type="word",
                deck="msa",
                due_date=today,
            )
        )
        added += 1
    if added:
        await session.commit()
    return added


@router.get("/vocab/stats")
async def vocab_stats(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Daraja kesimidagi hajm va foydalanuvchining o'zlashtirgani."""
    from services.vocab import all_words, stats

    known = {_norm(a) for a in await _known_words(session, user.id)}
    learned = {lv: 0 for lv in ("A0", "A1", "A2", "B1", "B2")}
    for w in all_words():
        if _norm(w["ar"]) in known and w["level"] in learned:
            learned[w["level"]] += 1

    data = stats()
    for row in data["levels"]:
        row["learned"] = learned.get(row["level"], 0)
    data["learned"] = sum(learned.values())
    return data


@router.get("/vocab/search")
async def vocab_search(
    q: str = "",
    level: str = "",
    theme: str = "",
    pos: str = "",
    offset: int = 0,
    user: User = Depends(get_current_user),
):
    from services.vocab import search

    return search(
        q[:100],
        level[:4].upper(),
        theme[:40],
        pos[:12],
        limit=60,
        offset=max(0, offset),
    )


@router.get("/vocab/themes")
async def vocab_themes(level: str = "", user: User = Depends(get_current_user)):
    from services.vocab import theme_list

    return {"items": theme_list(level[:4].upper())}


@router.get("/vocab/daily")
async def vocab_daily(
    level: str = "",
    n: int = 20,
    theme: str = "",
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Kunlik to'plam — hali o'rganilmagan so'zlardan, chastota tartibida."""
    from services.vocab import daily_set

    known = await _known_words(session, user.id)
    items = daily_set(known, level[:4].upper(), max(1, min(n, 50)))
    if theme:
        items = [w for w in items if w.get("theme") == theme[:40]]
    return {"items": items}


@router.get("/vocab/quiz")
async def vocab_quiz(
    level: str = "",
    theme: str = "",
    n: int = 20,
    user: User = Depends(get_current_user),
):
    """Lug'at imtihoni — daraja (va ixtiyoriy mavzu) kesimida."""
    from services.vocab_test import build_quiz

    return build_quiz(level[:4].upper(), theme[:40], n)


class QuizResultBody(BaseModel):
    level: str = Field(default="", max_length=4)
    correct: int = Field(default=0, ge=0, le=10_000)
    total: int = Field(default=0, ge=0, le=10_000)
    wrong_words: list[str] = Field(default_factory=list, max_length=60)


VOCAB_QUIZ_XP_DAILY_CAP = 100  # K28 pentest: ilgari `correct` cheksiz — bir so'rovda million XP


@router.post("/vocab/quiz/submit")
async def vocab_quiz_submit(
    body: QuizResultBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Natijani baholaydi: XP beradi, bilinmagan so'zlarni kartotekaga qo'shadi."""
    from services import xp_guard
    from services.vocab_test import MAX_COUNT, score

    correct, total = xp_guard.clamp(body.correct, body.total, MAX_COUNT) if body.total else (0, 0)
    result = score(correct, total)
    # K33.2: bu eski endpoint natijani mijozdan oladi va hech bir ekran uni ishlatmaydi (lug'at sessiyasi —
    # api/lugat.py, serverda baholanadi) — soxta raqamga XP berish yo'li ochiq qolmasin: XP yo'q.
    xp = 0

    added = await _learn_words(session, user.id, body.wrong_words)
    return {**result, "xp_earned": xp, "added_to_review": added}


class LearnBody(BaseModel):
    words: list[str] = Field(default_factory=list, max_length=100)


@router.post("/vocab/learn")
async def vocab_learn(
    body: LearnBody,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Tanlangan so'zlarni SRS kartotekasiga qo'shadi (takrorlanmaydi)."""
    added = await _learn_words(session, user.id, body.words)
    return {"added": added}
