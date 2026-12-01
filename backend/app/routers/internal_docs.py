from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import UPLOADS_DIR
from ..database import get_db
from ..models import Company, IntelligenceSignal, InternalDocument, Source
from ..services.crawler import compute_hash
from ..services.internal_parser import analyze_internal_document, extract_text_from_upload
from ..services.ranker import score_and_explain_signal

router = APIRouter(prefix="/api/companies/{company_id}/internal", tags=["internal"])


@router.get("")
def list_internal_documents(company_id: int, db: Session = Depends(get_db)):
    docs = (
        db.query(InternalDocument)
        .filter(InternalDocument.company_id == company_id)
        .order_by(InternalDocument.uploaded_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "file_type": d.file_type,
            "file_size": d.file_size,
            "row_or_page_count": d.row_or_page_count,
            "extracted_summary": d.extracted_summary_json,
            "uploaded_at": d.uploaded_at,
        }
        for d in docs
    ]


@router.post("/upload")
async def upload_internal_document(
    company_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    filename = file.filename or "internal_upload.txt"
    saved_path = UPLOADS_DIR / f"company_{company_id}_{int(datetime.now(timezone.utc).timestamp())}_{filename}"
    saved_path.write_bytes(raw_bytes)

    file_type, extracted_text, item_count = extract_text_from_upload(filename, raw_bytes)
    if not extracted_text.strip():
        raise HTTPException(status_code=400, detail="Could not extract readable text from uploaded file")

    analysis, mode = await analyze_internal_document(company.name, company.industry, filename, extracted_text)

    internal_url = f"internal://upload/{company_id}/{filename}"
    src = db.query(Source).filter(Source.company_id == company_id, Source.canonical_url == internal_url).first()
    if not src:
        src = Source(
            company_id=company_id,
            category="internal",
            name=f"Internal Upload: {filename}",
            url=internal_url,
            canonical_url=internal_url,
            source_type="internal_upload",
            reason_for_inclusion=f"Proprietary internal business context uploaded by {company.name} ({file_type.upper()}, {item_count} rows/pages).",
            specificity_score=96.0,
            recency_score=95.0,
            credibility_score=96.0,
            credibility_tier="internal_doc",
            approval_status="approved",
            health_status="healthy",
            last_checked_at=datetime.now(timezone.utc),
        )
        db.add(src)
        db.flush()

    doc = InternalDocument(
        company_id=company_id,
        source_id=src.id,
        filename=filename,
        file_type=file_type,
        file_size=len(raw_bytes),
        row_or_page_count=item_count,
        extracted_summary_json={**analysis, "generation_mode": mode},
    )
    db.add(doc)
    db.flush()

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    created_signals = 0
    for sig_spec in analysis.get("signals") or []:
        title = sig_spec.get("title") or f"Internal Insight ({filename})"
        verified_fact = sig_spec.get("verified_fact") or title
        evidence = sig_spec.get("evidence_snippet") or extracted_text[:300]
        sentiment_type = sig_spec.get("type", "neutral")
        if sentiment_type not in {"opportunity", "threat", "neutral"}:
            sentiment_type = "neutral"
        urgency = sig_spec.get("urgency", "medium")
        if urgency not in {"critical", "high", "medium", "low"}:
            urgency = "medium"

        dedup = compute_hash(f"{internal_url}::{title}")[:32]
        if db.query(IntelligenceSignal).filter(IntelligenceSignal.company_id == company_id, IntelligenceSignal.dedup_key == dedup).first():
            continue

        scores = score_and_explain_signal(
            company=company,
            source=src,
            category="internal",
            title=title,
            verified_summary=verified_fact,
            evidence_snippet=evidence,
            published_at=now_str,
            source_url=internal_url,
            verification_status="verified",
            urgency=urgency,
            sentiment_or_type=sentiment_type,
        )
        sig = IntelligenceSignal(
            company_id=company_id,
            source_id=src.id,
            category="internal",
            title=title[:480],
            source_name=f"Internal: {filename}",
            source_url=internal_url,
            published_at=now_str,
            content_hash=compute_hash(evidence),
            dedup_key=dedup,
            verified_event_summary=verified_fact,
            evidence_snippet=evidence[:600],
            verification_status="verified",
            verification_notes=f"Extracted directly from uploaded internal file {filename}.",
            strategic_interpretation=sig_spec.get("strategic_interpretation", ""),
            why_it_matters=sig_spec.get("why_it_matters", ""),
            affected_business_area=sig_spec.get("affected_area", "Sales & Retention"),
            sentiment_or_type=sentiment_type,
            urgency=urgency,
            recommended_action=sig_spec.get("recommended_action", ""),
            **scores,
        )
        db.add(sig)
        created_signals += 1

    db.commit()
    db.refresh(doc)
    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "row_or_page_count": doc.row_or_page_count,
        "extracted_summary": doc.extracted_summary_json,
        "signals_created": created_signals,
    }
