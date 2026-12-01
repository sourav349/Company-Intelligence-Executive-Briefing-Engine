from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Competitor, IntelligenceSignal, Source
from ..schemas import IntelligenceSignalOut

router = APIRouter(prefix="/api/companies/{company_id}/signals", tags=["intelligence"])


@router.get("", response_model=list[IntelligenceSignalOut])
def list_signals(
    company_id: int,
    category: Optional[str] = Query(None),
    competitor_id: Optional[int] = Query(None),
    sentiment_or_type: Optional[str] = Query(None),
    verification_status: Optional[str] = Query(None),
    min_relevance: Optional[float] = Query(None),
    min_importance: Optional[float] = Query(None),
    date_from: Optional[str] = Query(None),
    sort_by: str = Query("importance", pattern="^(importance|recent)$"),
    include_duplicates: bool = Query(False),
    db: Session = Depends(get_db),
):
    q = db.query(IntelligenceSignal).filter(IntelligenceSignal.company_id == company_id)
    if not include_duplicates:
        q = q.filter(IntelligenceSignal.is_duplicate == False)  # noqa: E712
    if category:
        q = q.filter(IntelligenceSignal.category == category)
    if competitor_id is not None:
        q = q.filter(IntelligenceSignal.competitor_id == competitor_id)
    if sentiment_or_type:
        q = q.filter(IntelligenceSignal.sentiment_or_type == sentiment_or_type)
    if verification_status:
        q = q.filter(IntelligenceSignal.verification_status == verification_status)
    if min_relevance is not None:
        q = q.filter(IntelligenceSignal.relevance_score >= min_relevance)
    if min_importance is not None:
        q = q.filter(IntelligenceSignal.importance_score >= min_importance)
    if date_from:
        q = q.filter(IntelligenceSignal.published_at >= date_from)

    if sort_by == "recent":
        q = q.order_by(IntelligenceSignal.discovered_at.desc(), IntelligenceSignal.importance_score.desc())
    else:
        q = q.order_by(IntelligenceSignal.importance_score.desc(), IntelligenceSignal.discovered_at.desc())

    return q.limit(150).all()


@router.get("/stats")
def get_signal_stats(company_id: int, db: Session = Depends(get_db)):
    signals = db.query(IntelligenceSignal).filter(
        IntelligenceSignal.company_id == company_id,
        IntelligenceSignal.is_duplicate == False,  # noqa: E712
    ).all()
    sources = db.query(Source).filter(Source.company_id == company_id).all()
    competitors = db.query(Competitor).filter(Competitor.company_id == company_id).all()

    by_category = {"customers": 0, "competitors": 0, "market": 0, "internal": 0}
    by_type = {"opportunity": 0, "threat": 0, "neutral": 0}
    for s in signals:
        by_category[s.category] = by_category.get(s.category, 0) + 1
        by_type[s.sentiment_or_type] = by_type.get(s.sentiment_or_type, 0) + 1

    return {
        "total_signals": len(signals),
        "by_category": by_category,
        "by_type": by_type,
        "approved_sources": sum(1 for s in sources if s.approval_status == "approved"),
        "discovered_sources": sum(1 for s in sources if s.approval_status == "discovered"),
        "healthy_sources": sum(1 for s in sources if s.health_status == "healthy"),
        "competitors_tracked": len(competitors),
    }
