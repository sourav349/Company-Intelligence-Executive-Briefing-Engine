from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..config import runtime_llm_config
from ..database import get_db
from ..models import Company, JobRun, SchedulerSetting, SourceHealthAudit
from ..schemas import SettingsUpdate
from ..services.llm_router import llm_router
from ..services.scheduler_service import (
    execute_monthly_audit_job,
    execute_weekly_brief_job,
    get_scheduler_status,
    sync_scheduler_jobs,
)

router = APIRouter(prefix="/api", tags=["settings-and-jobs"])


def _get_or_create_global_setting(db: Session) -> SchedulerSetting:
    setting = db.query(SchedulerSetting).filter(SchedulerSetting.company_id == None).first()  # noqa: E711
    if not setting:
        setting = SchedulerSetting(company_id=None)
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return setting


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    setting = _get_or_create_global_setting(db)
    return {
        "scheduler": {
            "briefing_day": setting.briefing_day,
            "briefing_time": setting.briefing_time,
            "timezone": setting.timezone,
            "monitoring_frequency_hours": setting.monitoring_frequency_hours,
            "source_refresh_frequency_hours": setting.source_refresh_frequency_hours,
            "monthly_audit_day": setting.monthly_audit_day,
        },
        "llm": llm_router.active_provider_info(),
        "scheduler_runtime": get_scheduler_status(),
    }


@router.put("/settings")
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db)):
    setting = _get_or_create_global_setting(db)
    if payload.briefing_day is not None:
        setting.briefing_day = payload.briefing_day
    if payload.briefing_time is not None:
        setting.briefing_time = payload.briefing_time
    if payload.timezone is not None:
        setting.timezone = payload.timezone
    if payload.monitoring_frequency_hours is not None:
        setting.monitoring_frequency_hours = payload.monitoring_frequency_hours
    if payload.source_refresh_frequency_hours is not None:
        setting.source_refresh_frequency_hours = payload.source_refresh_frequency_hours
    if payload.monthly_audit_day is not None:
        setting.monthly_audit_day = payload.monthly_audit_day
    if payload.llm_provider is not None:
        setting.llm_provider = payload.llm_provider
        runtime_llm_config["llm_provider"] = payload.llm_provider
    if payload.llm_model is not None:
        setting.llm_model = payload.llm_model

    if payload.gemini_api_key is not None:
        runtime_llm_config["gemini_api_key"] = payload.gemini_api_key
    if payload.groq_api_key is not None:
        runtime_llm_config["groq_api_key"] = payload.groq_api_key
    if payload.openrouter_api_key is not None:
        runtime_llm_config["openrouter_api_key"] = payload.openrouter_api_key
    if payload.ollama_base_url is not None:
        runtime_llm_config["ollama_base_url"] = payload.ollama_base_url
    if payload.ollama_model is not None:
        runtime_llm_config["ollama_model"] = payload.ollama_model

    db.commit()
    db.refresh(setting)
    sync_scheduler_jobs(setting)
    return get_settings(db)


@router.post("/settings/test-llm")
async def test_llm_connection(provider: Optional[str] = Query(None)):
    return await llm_router.test_connection(provider)


@router.post("/jobs/weekly-brief")
async def run_weekly_brief_now(company_id: Optional[int] = Query(None)):
    brief_ids = await execute_weekly_brief_job(company_id=company_id, trigger_type="manual")
    return {"triggered": True, "brief_ids": brief_ids}


@router.post("/jobs/monthly-audit")
async def run_monthly_audit_now(company_id: Optional[int] = Query(None)):
    audit_ids = await execute_monthly_audit_job(company_id=company_id, trigger_type="manual")
    return {"triggered": True, "audit_ids": audit_ids}


@router.get("/jobs/runs")
def list_job_runs(company_id: Optional[int] = Query(None), limit: int = Query(40, ge=1, le=200), db: Session = Depends(get_db)):
    q = db.query(JobRun)
    if company_id is not None:
        q = q.filter(JobRun.company_id == company_id)
    rows = q.order_by(JobRun.started_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "company_id": r.company_id,
            "job_type": r.job_type,
            "status": r.status,
            "started_at": r.started_at,
            "finished_at": r.finished_at,
            "summary": r.summary,
            "error_message": r.error_message,
        }
        for r in rows
    ]


@router.get("/companies/{company_id}/audits")
def list_source_health_audits(company_id: int, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    audits = (
        db.query(SourceHealthAudit)
        .filter(SourceHealthAudit.company_id == company_id)
        .order_by(SourceHealthAudit.run_at.desc())
        .all()
    )
    return [
        {
            "id": a.id,
            "run_at": a.run_at,
            "trigger_type": a.trigger_type,
            "total_sources": a.total_sources,
            "healthy_count": a.healthy_count,
            "dead_urls": a.dead_urls_json,
            "duplicates": a.duplicates_json,
            "inactive_sources": a.inactive_sources_json,
            "declining_relevance": a.declining_relevance_json,
            "newly_discovered": a.newly_discovered_json,
            "recommended_additions": a.recommended_additions_json,
            "recommended_removals": a.recommended_removals_json,
            "summary_markdown": a.summary_markdown,
        }
        for a in audits
    ]
