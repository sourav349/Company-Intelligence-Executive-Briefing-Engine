from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Company, Competitor, CrawlSnapshot, Source
from ..schemas import CompetitorOut, CrawlSnapshotOut, SourceApprovalIn, SourceCreate, SourceOut
from ..services.analyzer import monitor_and_analyze_company_sources
from ..services.crawler import canonicalize_url, normalize_url
from ..services.source_discovery import discover_competitors_and_sources

router = APIRouter(prefix="/api/companies/{company_id}", tags=["sources"])


@router.post("/signal-stack/build")
async def build_signal_stack(company_id: int, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    result = await discover_competitors_and_sources(db, company, target_approved_min=20)
    return result


@router.get("/competitors", response_model=list[CompetitorOut])
def list_competitors(company_id: int, db: Session = Depends(get_db)):
    return db.query(Competitor).filter(Competitor.company_id == company_id).order_by(Competitor.id).all()


@router.get("/sources", response_model=list[SourceOut])
def list_sources(
    company_id: int,
    category: Optional[str] = Query(None),
    approval_status: Optional[str] = Query(None),
    health_status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Source).filter(Source.company_id == company_id)
    if category:
        q = q.filter(Source.category == category)
    if approval_status:
        q = q.filter(Source.approval_status == approval_status)
    if health_status:
        q = q.filter(Source.health_status == health_status)
    return q.order_by(Source.category, Source.specificity_score.desc(), Source.id).all()


@router.post("/sources", response_model=SourceOut)
def add_source(company_id: int, payload: SourceCreate, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    norm = normalize_url(payload.url)
    canon = canonicalize_url(norm)
    existing = db.query(Source).filter(Source.company_id == company_id, Source.canonical_url == canon).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Duplicate source URL already exists as '{existing.name}' (id={existing.id})")

    cred_map = {"primary_official": 94.0, "reputable_media": 82.0, "community_ugc": 72.0, "search_index": 70.0, "internal_doc": 95.0}
    src = Source(
        company_id=company_id,
        competitor_id=payload.competitor_id,
        category=payload.category,
        name=payload.name.strip(),
        url=norm,
        canonical_url=canon,
        source_type=payload.source_type,
        reason_for_inclusion=payload.reason_for_inclusion.strip(),
        specificity_score=85.0,
        recency_score=85.0,
        credibility_score=cred_map.get(payload.credibility_tier, 78.0),
        credibility_tier=payload.credibility_tier,
        approval_status=payload.approval_status,
    )
    db.add(src)
    db.commit()
    db.refresh(src)
    return src


@router.patch("/sources/{source_id}/approval", response_model=SourceOut)
def update_source_approval(company_id: int, source_id: int, payload: SourceApprovalIn, db: Session = Depends(get_db)):
    src = db.query(Source).filter(Source.id == source_id, Source.company_id == company_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Source not found")
    src.approval_status = payload.approval_status
    db.commit()
    db.refresh(src)
    return src


@router.delete("/sources/{source_id}")
def delete_source(company_id: int, source_id: int, db: Session = Depends(get_db)):
    src = db.query(Source).filter(Source.id == source_id, Source.company_id == company_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Source not found")
    db.delete(src)
    db.commit()
    return {"deleted": True, "source_id": source_id}


@router.post("/monitor")
async def trigger_source_monitoring(
    company_id: int,
    source_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    ids = [source_id] if source_id else None
    stats = await monitor_and_analyze_company_sources(db, company, source_ids=ids, max_sources=25)
    return stats


@router.get("/snapshots", response_model=list[CrawlSnapshotOut])
def list_crawl_snapshots(
    company_id: int,
    source_id: Optional[int] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(CrawlSnapshot).filter(CrawlSnapshot.company_id == company_id)
    if source_id:
        q = q.filter(CrawlSnapshot.source_id == source_id)
    return q.order_by(CrawlSnapshot.crawled_at.desc()).limit(limit).all()
