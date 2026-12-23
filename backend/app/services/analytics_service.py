"""Real PostgreSQL-backed org/per-bot analytics, latency percentiles, and knowledge-gap clustering."""

import math
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import FAQ, ChatMessage, ChatSession, MessageFeedback, SupportHandoff
from app.schemas import (
    AnalyticsOverviewResponse,
    DailyVolumeItem,
    KnowledgeGapCluster,
    RecentActivityItem,
    TopFAQItem,
)
from app.services.retrieval_service import tokenize


def _percentile(sorted_vals: list[float], p: float) -> float | None:
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 2)
    return round(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f), 2)


def _range_start(range_key: str) -> tuple[datetime | None, int]:
    today = datetime.now(timezone.utc).date()
    if range_key == "30d":
        return datetime.combine(today - timedelta(days=29), datetime.min.time(), tzinfo=timezone.utc), 30
    if range_key == "90d":
        return datetime.combine(today - timedelta(days=89), datetime.min.time(), tzinfo=timezone.utc), 14
    if range_key == "all":
        return None, 14
    return datetime.combine(today - timedelta(days=6), datetime.min.time(), tzinfo=timezone.utc), 7


def detect_knowledge_gaps(
    db: Session,
    organization_id: uuid.UUID,
    *,
    chatbot_id: uuid.UUID | None = None,
    since: datetime | None = None,
    limit: int = 8,
) -> list[KnowledgeGapCluster]:
    filters = [
        ChatMessage.organization_id == organization_id,
        ChatMessage.role == "assistant",
        ChatMessage.is_fallback.is_(True),
    ]
    if chatbot_id is not None:
        filters.append(ChatMessage.chatbot_id == chatbot_id)
    if since is not None:
        filters.append(ChatMessage.created_at >= since)

    fb_msgs = list(
        db.execute(select(ChatMessage).where(*filters).order_by(ChatMessage.created_at.desc()).limit(250))
        .scalars()
        .all()
    )
    if not fb_msgs:
        return []

    clusters: dict[str, list[str]] = defaultdict(list)
    cluster_tokens: dict[str, Counter[str]] = defaultdict(Counter)

    for msg in fb_msgs:
        user_q = db.execute(
            select(ChatMessage.content)
            .where(
                ChatMessage.session_id == msg.session_id,
                ChatMessage.role == "user",
                ChatMessage.created_at <= msg.created_at,
            )
            .order_by(ChatMessage.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if not user_q:
            continue
        toks = msg.query_tokens if msg.query_tokens else tokenize(user_q)[1]
        if not toks:
            continue
        key = " ".join(sorted(set(toks))[:2])
        clusters[key].append(user_q)
        cluster_tokens[key].update(toks)

    ranked = sorted(clusters.items(), key=lambda kv: len(kv[1]), reverse=True)[:limit]
    results: list[KnowledgeGapCluster] = []
    for key, questions in ranked:
        uniq = list(dict.fromkeys(questions))[:3]
        top_kws = [w for w, _ in cluster_tokens[key].most_common(5)]
        results.append(
            KnowledgeGapCluster(
                topic_key=key,
                count=len(questions),
                sample_questions=uniq,
                suggested_question=uniq[0],
                suggested_keywords=top_kws,
            )
        )
    return results


def get_overview(
    db: Session,
    organization_id: uuid.UUID,
    *,
    chatbot_id: uuid.UUID | None = None,
    range_key: str = "7d",
    recent_limit: int = 10,
) -> AnalyticsOverviewResponse:
    since, bucket_days = _range_start(range_key)

    faq_filters = [FAQ.organization_id == organization_id]
    sess_filters = [ChatSession.organization_id == organization_id]
    msg_filters = [ChatMessage.organization_id == organization_id, ChatMessage.role == "assistant"]
    fb_filters = [MessageFeedback.organization_id == organization_id]
    ho_filters = [SupportHandoff.organization_id == organization_id, SupportHandoff.status.in_(("open", "in_progress"))]

    if chatbot_id is not None:
        faq_filters.append(FAQ.chatbot_id == chatbot_id)
        sess_filters.append(ChatSession.chatbot_id == chatbot_id)
        msg_filters.append(ChatMessage.chatbot_id == chatbot_id)
        fb_filters.append(MessageFeedback.chatbot_id == chatbot_id)
        ho_filters.append(SupportHandoff.chatbot_id == chatbot_id)

    if since is not None:
        sess_filters.append(ChatSession.created_at >= since)
        msg_filters.append(ChatMessage.created_at >= since)
        fb_filters.append(MessageFeedback.created_at >= since)

    total_faqs = int(db.execute(select(func.count(FAQ.id)).where(*faq_filters)).scalar_one())
    active_faqs = int(
        db.execute(select(func.count(FAQ.id)).where(*faq_filters, FAQ.status == "published", FAQ.is_active.is_(True))).scalar_one()
    )
    pending_review_count = int(
        db.execute(select(func.count(FAQ.id)).where(*faq_filters, FAQ.status == "pending_review")).scalar_one()
    )
    categories_count = int(db.execute(select(func.count(func.distinct(FAQ.category))).where(*faq_filters)).scalar_one())
    total_sessions = int(db.execute(select(func.count(ChatSession.id)).where(*sess_filters)).scalar_one())

    total_questions = int(db.execute(select(func.count(ChatMessage.id)).where(*msg_filters)).scalar_one())
    fallback_answers = int(
        db.execute(select(func.count(ChatMessage.id)).where(*msg_filters, ChatMessage.is_fallback.is_(True))).scalar_one()
    )
    clarification_answers = int(
        db.execute(
            select(func.count(ChatMessage.id)).where(*msg_filters, ChatMessage.match_type == "clarification")
        ).scalar_one()
    )
    supported_answers = total_questions - fallback_answers
    match_rate = round(supported_answers / total_questions, 4) if total_questions > 0 else 0.0
    fallback_rate = round(fallback_answers / total_questions, 4) if total_questions > 0 else 0.0

    # Latency avg + p95
    ret_vals = sorted(
        float(v)
        for v in db.execute(select(ChatMessage.retrieval_ms).where(*msg_filters, ChatMessage.retrieval_ms.is_not(None))).scalars().all()
    )
    tot_vals = sorted(
        float(v)
        for v in db.execute(select(ChatMessage.total_ms).where(*msg_filters, ChatMessage.total_ms.is_not(None))).scalars().all()
    )
    avg_retrieval = round(sum(ret_vals) / len(ret_vals), 2) if ret_vals else None
    avg_total = round(sum(tot_vals) / len(tot_vals), 2) if tot_vals else None

    # Feedback CSAT
    fb_pos = int(
        db.execute(select(func.count(MessageFeedback.id)).where(*fb_filters, MessageFeedback.rating == "positive")).scalar_one()
    )
    fb_neg = int(
        db.execute(select(func.count(MessageFeedback.id)).where(*fb_filters, MessageFeedback.rating == "negative")).scalar_one()
    )
    csat = round(fb_pos / (fb_pos + fb_neg), 4) if (fb_pos + fb_neg) > 0 else None
    open_handoffs = int(db.execute(select(func.count(SupportHandoff.id)).where(*ho_filters)).scalar_one())

    # Top matched FAQs
    top_rows = db.execute(
        select(ChatMessage.matched_faq_id, FAQ.question, FAQ.category, func.count(ChatMessage.id).label("hits"))
        .join(FAQ, FAQ.id == ChatMessage.matched_faq_id)
        .where(*msg_filters, ChatMessage.matched_faq_id.is_not(None))
        .group_by(ChatMessage.matched_faq_id, FAQ.question, FAQ.category)
        .order_by(func.count(ChatMessage.id).desc())
        .limit(6)
    ).all()
    top_faqs = [TopFAQItem(faq_id=r[0], question=r[1], category=r[2], hits=int(r[3])) for r in top_rows]

    # Recent activity
    assistant_rows = db.execute(
        select(ChatMessage, ChatSession.channel)
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .where(*msg_filters)
        .order_by(ChatMessage.created_at.desc())
        .limit(recent_limit)
    ).all()

    recent_activity: list[RecentActivityItem] = []
    for msg, channel in assistant_rows:
        user_q = db.execute(
            select(ChatMessage.content)
            .where(
                ChatMessage.session_id == msg.session_id,
                ChatMessage.role == "user",
                ChatMessage.created_at <= msg.created_at,
            )
            .order_by(ChatMessage.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        preview = msg.content if len(msg.content) <= 120 else msg.content[:117] + "..."
        recent_activity.append(
            RecentActivityItem(
                id=msg.id,
                session_id=msg.session_id,
                chatbot_id=msg.chatbot_id,
                channel=channel,
                question=user_q or "(unknown)",
                answer_preview=preview,
                is_fallback=msg.is_fallback,
                match_type=msg.match_type,
                match_score=msg.match_score,
                matched_faq_id=msg.matched_faq_id,
                matched_faq_question=msg.matched_faq_question or msg.matched_source_title,
                retrieval_ms=msg.retrieval_ms,
                total_ms=msg.total_ms,
                created_at=msg.created_at,
            )
        )

    # Daily volume buckets
    today = datetime.now(timezone.utc).date()
    vol_start = datetime.combine(today - timedelta(days=bucket_days - 1), datetime.min.time(), tzinfo=timezone.utc)
    day_expr = func.date(ChatMessage.created_at)
    vol_filters = [
        ChatMessage.organization_id == organization_id,
        ChatMessage.role == "assistant",
        ChatMessage.created_at >= vol_start,
    ]
    if chatbot_id is not None:
        vol_filters.append(ChatMessage.chatbot_id == chatbot_id)
    volume_rows = db.execute(
        select(day_expr.label("day"), ChatMessage.is_fallback, func.count(ChatMessage.id))
        .where(*vol_filters)
        .group_by(day_expr, ChatMessage.is_fallback)
    ).all()

    buckets: dict[str, dict[str, int]] = {
        (today - timedelta(days=i)).isoformat(): {"supported": 0, "fallback": 0}
        for i in range(bucket_days - 1, -1, -1)
    }
    for day_val, is_fallback, count in volume_rows:
        key = day_val.isoformat() if hasattr(day_val, "isoformat") else str(day_val)
        if key in buckets:
            buckets[key]["fallback" if is_fallback else "supported"] += int(count)

    daily_volume = [
        DailyVolumeItem(date=day, supported=vals["supported"], fallback=vals["fallback"])
        for day, vals in buckets.items()
    ]

    gaps = detect_knowledge_gaps(db, organization_id, chatbot_id=chatbot_id, since=since, limit=6)

    return AnalyticsOverviewResponse(
        total_faqs=total_faqs,
        active_faqs=active_faqs,
        pending_review_count=pending_review_count,
        categories_count=categories_count,
        total_sessions=total_sessions,
        total_questions=total_questions,
        supported_answers=supported_answers,
        fallback_answers=fallback_answers,
        clarification_answers=clarification_answers,
        match_rate=match_rate,
        fallback_rate=fallback_rate,
        avg_retrieval_ms=avg_retrieval,
        p95_retrieval_ms=_percentile(ret_vals, 0.95),
        avg_total_ms=avg_total,
        p95_total_ms=_percentile(tot_vals, 0.95),
        feedback_positive=fb_pos,
        feedback_negative=fb_neg,
        satisfaction_rate=csat,
        open_handoffs=open_handoffs,
        top_faqs=top_faqs,
        knowledge_gaps=gaps,
        recent_activity=recent_activity,
        daily_volume=daily_volume,
    )
