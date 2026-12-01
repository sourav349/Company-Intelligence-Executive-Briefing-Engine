from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import BriefAction, Company, MondayBrief
from ..schemas import BriefActionOut, BriefActionUpdate, MondayBriefOut
from ..services.brief_generator import generate_monday_brief

router = APIRouter(prefix="/api/companies/{company_id}/briefs", tags=["briefs"])


@router.get("", response_model=list[MondayBriefOut])
def list_briefs(company_id: int, db: Session = Depends(get_db)):
    return (
        db.query(MondayBrief)
        .filter(MondayBrief.company_id == company_id)
        .order_by(MondayBrief.generated_at.desc())
        .all()
    )


@router.post("/generate", response_model=MondayBriefOut)
async def trigger_brief_generation(company_id: int, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    brief = await generate_monday_brief(db, company, trigger_type="manual")
    return brief


@router.get("/{brief_id}", response_model=MondayBriefOut)
def get_brief(company_id: int, brief_id: int, db: Session = Depends(get_db)):
    brief = db.query(MondayBrief).filter(MondayBrief.id == brief_id, MondayBrief.company_id == company_id).first()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief


@router.get("/{brief_id}/export/markdown", response_class=PlainTextResponse)
def export_brief_markdown(company_id: int, brief_id: int, db: Session = Depends(get_db)):
    brief = db.query(MondayBrief).filter(MondayBrief.id == brief_id, MondayBrief.company_id == company_id).first()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief.markdown_content


@router.get("/{brief_id}/export/email", response_class=HTMLResponse)
def export_brief_email_html(company_id: int, brief_id: int, db: Session = Depends(get_db)):
    brief = db.query(MondayBrief).filter(MondayBrief.id == brief_id, MondayBrief.company_id == company_id).first()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief.email_html_content


@router.patch("/actions/{action_id}", response_model=BriefActionOut)
def update_action_status(company_id: int, action_id: int, payload: BriefActionUpdate, db: Session = Depends(get_db)):
    act = db.query(BriefAction).filter(BriefAction.id == action_id, BriefAction.company_id == company_id).first()
    if not act:
        raise HTTPException(status_code=404, detail="Action item not found")
    act.status = payload.status
    db.commit()
    db.refresh(act)
    return act
