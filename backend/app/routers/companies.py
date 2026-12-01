from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Company, ContextReassessment
from ..schemas import CompanyCreate, CompanyOut, CompanyProfileUpdate
from ..services.crawler import extract_domain, normalize_url
from ..services.researcher import run_initial_research
from ..services.source_discovery import reassess_signal_stack_on_context_change

router = APIRouter(prefix="/api/companies", tags=["companies"])


@router.get("", response_model=list[CompanyOut])
def list_companies(db: Session = Depends(get_db)):
    return db.query(Company).order_by(Company.created_at.desc()).all()


@router.post("", response_model=CompanyOut)
async def create_company(payload: CompanyCreate, db: Session = Depends(get_db)):
    url = normalize_url(payload.website_url)
    domain = extract_domain(url)
    company = Company(
        name=payload.name.strip(),
        website_url=url,
        domain=domain,
        status="setup",
    )
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


@router.get("/{company_id}", response_model=CompanyOut)
def get_company(company_id: int, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@router.delete("/{company_id}")
def delete_company(company_id: int, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    db.delete(company)
    db.commit()
    return {"deleted": True, "company_id": company_id}


@router.post("/{company_id}/research", response_model=CompanyOut)
async def perform_initial_research(company_id: int, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    research = await run_initial_research(company.name, company.website_url)
    company.industry = research.get("industry", "")
    company.summary = research.get("summary", "")
    company.initial_research_json = research
    if not company.profile_json:
        company.profile_json = {
            "company_name": company.name,
            "website_url": company.website_url,
            "industry": company.industry,
            "primary_business_lines": research.get("products_services", []),
            "highest_value_segments": research.get("customer_segments", []),
            "differentiation": research.get("value_proposition", ""),
            "geography": research.get("geography", ""),
            "priority_keywords": research.get("problem_space_keywords", []),
        }
    if company.status == "setup":
        company.status = "researched"
    db.commit()
    db.refresh(company)
    return company


@router.put("/{company_id}/profile")
async def update_company_profile(company_id: int, payload: CompanyProfileUpdate, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    old_profile = dict(company.profile_json or {})
    if payload.industry is not None:
        company.industry = payload.industry
    if payload.summary is not None:
        company.summary = payload.summary
    if payload.profile_json is not None:
        company.profile_json = {**old_profile, **payload.profile_json}

    company.context_version += 1
    db.commit()
    db.refresh(company)

    reassessment = None
    if payload.auto_reassess:
        reassessment = await reassess_signal_stack_on_context_change(
            db=db,
            company=company,
            old_context=old_profile,
            new_context=company.profile_json or {},
            reason=payload.change_note,
        )

    return {
        "company": CompanyOut.model_validate(company),
        "reassessment": {
            "id": reassessment.id,
            "explanation_markdown": reassessment.explanation_markdown,
            "deprecated_sources": reassessment.deprecated_sources_json,
            "reprioritized_sources": reassessment.reprioritized_sources_json,
            "new_recommendations": reassessment.new_recommendations_json,
        } if reassessment else None,
    }


@router.get("/{company_id}/reassessments")
def list_reassessments(company_id: int, db: Session = Depends(get_db)):
    rows = (
        db.query(ContextReassessment)
        .filter(ContextReassessment.company_id == company_id)
        .order_by(ContextReassessment.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "triggered_by": r.triggered_by,
            "deprecated_sources": r.deprecated_sources_json,
            "reprioritized_sources": r.reprioritized_sources_json,
            "new_recommendations": r.new_recommendations_json,
            "explanation_markdown": r.explanation_markdown,
            "created_at": r.created_at,
        }
        for r in rows
    ]
