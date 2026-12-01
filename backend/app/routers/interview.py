from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Company, InterviewQuestion
from ..schemas import FollowUpAnswerIn, InterviewAnswerIn, InterviewEditIn, InterviewQuestionOut
from ..services.interview_engine import (
    generate_followup_question,
    generate_initial_questions,
    rebuild_company_profile_from_interview,
)
from ..services.source_discovery import reassess_signal_stack_on_context_change

router = APIRouter(prefix="/api/companies/{company_id}/interview", tags=["interview"])


@router.post("/start", response_model=list[InterviewQuestionOut])
async def start_or_load_interview(company_id: int, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    questions = await generate_initial_questions(db, company)
    return questions


@router.get("", response_model=list[InterviewQuestionOut])
def list_interview_questions(company_id: int, db: Session = Depends(get_db)):
    return (
        db.query(InterviewQuestion)
        .filter(InterviewQuestion.company_id == company_id)
        .order_by(InterviewQuestion.question_number)
        .all()
    )


@router.post("/questions/{question_id}/answer")
async def answer_question(company_id: int, question_id: int, payload: InterviewAnswerIn, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    q = db.query(InterviewQuestion).filter(InterviewQuestion.id == question_id, InterviewQuestion.company_id == company_id).first()
    if not company or not q:
        raise HTTPException(status_code=404, detail="Company or question not found")

    q.answer_text = payload.answer_text.strip()
    q.is_skipped = payload.is_skipped
    q.answered_at = datetime.now(timezone.utc)

    if payload.generate_followup and not payload.is_skipped and not q.follow_up_question:
        all_qs = db.query(InterviewQuestion).filter(InterviewQuestion.company_id == company_id).all()
        q.follow_up_question = await generate_followup_question(company, q, all_qs)

    db.commit()
    db.refresh(q)
    profile = rebuild_company_profile_from_interview(db, company)

    return {
        "question": InterviewQuestionOut.model_validate(q),
        "profile": profile,
    }


@router.post("/questions/{question_id}/followup")
def answer_followup(company_id: int, question_id: int, payload: FollowUpAnswerIn, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    q = db.query(InterviewQuestion).filter(InterviewQuestion.id == question_id, InterviewQuestion.company_id == company_id).first()
    if not company or not q:
        raise HTTPException(status_code=404, detail="Company or question not found")

    q.follow_up_answer = payload.follow_up_answer.strip()
    q.follow_up_skipped = payload.follow_up_skipped
    db.commit()
    db.refresh(q)
    profile = rebuild_company_profile_from_interview(db, company)
    return {
        "question": InterviewQuestionOut.model_validate(q),
        "profile": profile,
    }


@router.put("/questions/{question_id}")
async def edit_interview_answer(company_id: int, question_id: int, payload: InterviewEditIn, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    q = db.query(InterviewQuestion).filter(InterviewQuestion.id == question_id, InterviewQuestion.company_id == company_id).first()
    if not company or not q:
        raise HTTPException(status_code=404, detail="Company or question not found")

    old_profile = dict(company.profile_json or {})
    if payload.answer_text is not None:
        q.answer_text = payload.answer_text.strip()
    if payload.is_skipped is not None:
        q.is_skipped = payload.is_skipped
    if payload.follow_up_answer is not None:
        q.follow_up_answer = payload.follow_up_answer.strip()
    if payload.follow_up_skipped is not None:
        q.follow_up_skipped = payload.follow_up_skipped
    q.is_edited = True
    q.answered_at = datetime.now(timezone.utc)
    company.context_version += 1
    db.commit()
    db.refresh(q)

    new_profile = rebuild_company_profile_from_interview(db, company)
    reassessment = None
    if payload.auto_reassess:
        reassessment = await reassess_signal_stack_on_context_change(
            db=db,
            company=company,
            old_context=old_profile,
            new_context=new_profile,
            reason=f"Edited interview Q{q.question_number} ({q.dimension})",
        )

    return {
        "question": InterviewQuestionOut.model_validate(q),
        "profile": new_profile,
        "reassessment": {
            "id": reassessment.id,
            "explanation_markdown": reassessment.explanation_markdown,
            "deprecated_sources": reassessment.deprecated_sources_json,
            "reprioritized_sources": reassessment.reprioritized_sources_json,
            "new_recommendations": reassessment.new_recommendations_json,
        } if reassessment else None,
    }
