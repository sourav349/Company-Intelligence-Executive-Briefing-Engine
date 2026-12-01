from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import (
    Company,
    CrawlSnapshot,
    JobRun,
    SchedulerSetting,
    Source,
    SourceHealthAudit,
)
from .analyzer import monitor_and_analyze_company_sources
from .brief_generator import generate_monday_brief
from .crawler import canonicalize_url, fetch_and_parse_source

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(timezone="UTC")


async def run_monthly_source_health_audit(
    db: Session,
    company: Company,
    trigger_type: str = "manual",
) -> SourceHealthAudit:
    """Audit all sources for dead URLs, duplicates, inactivity, declining relevance, and recommend changes."""
    sources = db.query(Source).filter(Source.company_id == company.id, Source.category != "internal").all()

    dead_urls: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    inactive_sources: list[dict[str, Any]] = []
    declining_relevance: list[dict[str, Any]] = []
    newly_discovered: list[dict[str, Any]] = []
    recommended_additions: list[dict[str, Any]] = []
    recommended_removals: list[dict[str, Any]] = []

    seen_canon: dict[str, Source] = {}
    healthy_count = 0
    now = datetime.now(timezone.utc)

    for src in sources:
        # 1. Duplicate check by canonical URL
        canon = src.canonical_url or canonicalize_url(src.url)
        if canon in seen_canon:
            orig = seen_canon[canon]
            src.duplicate_of_id = orig.id
            duplicates.append({
                "source_id": src.id,
                "name": src.name,
                "url": src.url,
                "duplicate_of_id": orig.id,
                "duplicate_of_name": orig.name,
            })
            recommended_removals.append({
                "source_id": src.id,
                "name": src.name,
                "reason": f"Duplicate canonical URL of source #{orig.id} ({orig.name}).",
            })
        else:
            seen_canon[canon] = src

        # 2. Newly discovered pending approval
        if src.approval_status == "discovered":
            newly_discovered.append({
                "source_id": src.id,
                "name": src.name,
                "url": src.url,
                "category": src.category,
                "reason": src.reason_for_inclusion,
            })
            recommended_additions.append({
                "source_id": src.id,
                "name": src.name,
                "url": src.url,
                "category": src.category,
                "reason": f"Discovered candidate with specificity {src.specificity_score:.0f}/100 awaiting approval.",
            })
            continue

        if src.approval_status != "approved":
            continue

        # 3. Live health check on approved source
        outcome = await fetch_and_parse_source(src.url, source_type=src.source_type, max_items=2)
        src.last_checked_at = now
        src.last_http_status = outcome.http_status
        src.robots_allowed = outcome.robots_allowed

        if not outcome.robots_allowed:
            src.health_status = "robots_blocked"
            dead_urls.append({
                "source_id": src.id,
                "name": src.name,
                "url": src.url,
                "http_status": outcome.http_status,
                "error": "Blocked by robots.txt",
            })
            recommended_removals.append({
                "source_id": src.id,
                "name": src.name,
                "reason": "Disallowed by site robots.txt; remove or replace with permitted RSS/news feed.",
            })
        elif not outcome.ok:
            src.consecutive_failures += 1
            src.health_status = "dead" if (outcome.http_status in {404, 410} or src.consecutive_failures >= 2) else "degraded"
            dead_urls.append({
                "source_id": src.id,
                "name": src.name,
                "url": src.url,
                "http_status": outcome.http_status,
                "error": outcome.error_message,
            })
            if src.health_status == "dead":
                recommended_removals.append({
                    "source_id": src.id,
                    "name": src.name,
                    "reason": f"Dead/unreachable URL ({outcome.error_message}).",
                })
        else:
            src.health_status = "healthy"
            src.consecutive_failures = 0
            healthy_count += 1

        # 4. Inactivity check (no changes / no recent snapshot hits)
        if src.last_changed_at:
            last_ch = src.last_changed_at if src.last_changed_at.tzinfo else src.last_changed_at.replace(tzinfo=timezone.utc)
            if (now - last_ch) > timedelta(days=45):
                inactive_sources.append({
                    "source_id": src.id,
                    "name": src.name,
                    "url": src.url,
                    "last_changed_at": last_ch.isoformat(),
                })

        # 5. Declining relevance check
        if src.relevance_status in {"declining", "stale"} or src.specificity_score < 60:
            declining_relevance.append({
                "source_id": src.id,
                "name": src.name,
                "specificity_score": src.specificity_score,
                "relevance_status": src.relevance_status,
            })
            recommended_removals.append({
                "source_id": src.id,
                "name": src.name,
                "reason": f"Declining relevance (specificity {src.specificity_score:.0f}/100, status={src.relevance_status}).",
            })

    summary_md = "\n".join([
        f"### Monthly Signal Stack Audit — {company.name}",
        f"- **Run Date:** {now.strftime('%Y-%m-%d %H:%M UTC')} (`{trigger_type}`)",
        f"- **Total External Sources:** {len(sources)} | **Healthy Approved:** {healthy_count}",
        f"- **Dead / Blocked URLs:** {len(dead_urls)}",
        f"- **Duplicates Detected:** {len(duplicates)}",
        f"- **Inactive Sources (>45d unchanged):** {len(inactive_sources)}",
        f"- **Declining Relevance:** {len(declining_relevance)}",
        f"- **Newly Discovered Candidates:** {len(newly_discovered)}",
        f"- **Recommended Additions:** {len(recommended_additions)} | **Recommended Removals:** {len(recommended_removals)}",
    ])

    audit = SourceHealthAudit(
        company_id=company.id,
        trigger_type=trigger_type,
        total_sources=len(sources),
        healthy_count=healthy_count,
        dead_urls_json=dead_urls,
        duplicates_json=duplicates,
        inactive_sources_json=inactive_sources,
        declining_relevance_json=declining_relevance,
        newly_discovered_json=newly_discovered,
        recommended_additions_json=recommended_additions,
        recommended_removals_json=recommended_removals,
        summary_markdown=summary_md,
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)
    return audit


async def execute_weekly_brief_job(company_id: int | None = None, trigger_type: str = "scheduled_weekly") -> list[int]:
    """Scheduled/manual end-to-end Weekly Intelligence Brief pipeline with explicit failure logging."""
    db = SessionLocal()
    brief_ids: list[int] = []
    try:
        q = db.query(Company)
        if company_id is not None:
            q = q.filter(Company.id == company_id)
        companies = q.all()

        for company in companies:
            run = JobRun(company_id=company.id, job_type="weekly_brief", status="running")
            db.add(run)
            db.commit()
            db.refresh(run)
            try:
                crawl_stats = await monitor_and_analyze_company_sources(db, company)
                brief = await generate_monday_brief(db, company, trigger_type=trigger_type)
                brief_ids.append(brief.id)
                run.status = "success"
                run.finished_at = datetime.now(timezone.utc)
                run.summary = (
                    f"Checked {crawl_stats['sources_checked']} sources, created {crawl_stats['new_signals_created']} "
                    f"signals, generated Brief #{brief.id}."
                )
                db.commit()
            except Exception as exc:
                logger.exception("Weekly brief job failed for company %s", company.id)
                run.status = "failed"
                run.finished_at = datetime.now(timezone.utc)
                run.error_message = str(exc)
                db.commit()
    finally:
        db.close()
    return brief_ids


async def execute_monthly_audit_job(company_id: int | None = None, trigger_type: str = "scheduled_monthly") -> list[int]:
    """Scheduled/manual Monthly Signal Stack Audit with explicit failure logging."""
    db = SessionLocal()
    audit_ids: list[int] = []
    try:
        q = db.query(Company)
        if company_id is not None:
            q = q.filter(Company.id == company_id)
        companies = q.all()

        for company in companies:
            run = JobRun(company_id=company.id, job_type="monthly_audit", status="running")
            db.add(run)
            db.commit()
            db.refresh(run)
            try:
                audit = await run_monthly_source_health_audit(db, company, trigger_type=trigger_type)
                audit_ids.append(audit.id)
                run.status = "success"
                run.finished_at = datetime.now(timezone.utc)
                run.summary = (
                    f"Audited {audit.total_sources} sources: {audit.healthy_count} healthy, "
                    f"{len(audit.dead_urls_json)} dead/blocked, {len(audit.duplicates_json)} duplicates."
                )
                db.commit()
            except Exception as exc:
                logger.exception("Monthly audit job failed for company %s", company.id)
                run.status = "failed"
                run.finished_at = datetime.now(timezone.utc)
                run.error_message = str(exc)
                db.commit()
    finally:
        db.close()
    return audit_ids


async def execute_monitoring_cycle_job() -> None:
    """Periodic source monitoring across active companies."""
    db = SessionLocal()
    try:
        companies = db.query(Company).all()
        for company in companies:
            run = JobRun(company_id=company.id, job_type="source_monitoring", status="running")
            db.add(run)
            db.commit()
            db.refresh(run)
            try:
                stats = await monitor_and_analyze_company_sources(db, company, max_sources=15)
                run.status = "success"
                run.finished_at = datetime.now(timezone.utc)
                run.summary = f"Checked {stats['sources_checked']} sources, +{stats['new_signals_created']} signals."
                db.commit()
            except Exception as exc:
                run.status = "failed"
                run.finished_at = datetime.now(timezone.utc)
                run.error_message = str(exc)
                db.commit()
    finally:
        db.close()


def sync_scheduler_jobs(setting: SchedulerSetting) -> None:
    """Configure or reschedule APScheduler jobs from database settings."""
    hour, minute = 7, 0
    try:
        parts = (setting.briefing_time or "07:00").split(":")
        hour = max(0, min(23, int(parts[0])))
        minute = max(0, min(59, int(parts[1]))) if len(parts) > 1 else 0
    except ValueError:
        pass

    day_map = {"mon": "mon", "tue": "tue", "wed": "wed", "thu": "thu", "fri": "fri", "sat": "sat", "sun": "sun"}
    dow = day_map.get((setting.briefing_day or "mon").lower()[:3], "mon")
    tz = setting.timezone or "UTC"

    try:
        scheduler.add_job(
            execute_weekly_brief_job,
            CronTrigger(day_of_week=dow, hour=hour, minute=minute, timezone=tz),
            id="weekly_intelligence_brief",
            replace_existing=True,
        )
    except Exception:
        scheduler.add_job(
            execute_weekly_brief_job,
            CronTrigger(day_of_week=dow, hour=hour, minute=minute, timezone="UTC"),
            id="weekly_intelligence_brief",
            replace_existing=True,
        )

    audit_day = max(1, min(28, int(setting.monthly_audit_day or 1)))
    scheduler.add_job(
        execute_monthly_audit_job,
        CronTrigger(day=audit_day, hour=hour, minute=minute, timezone="UTC"),
        id="monthly_signal_stack_audit",
        replace_existing=True,
    )

    mon_hours = max(1, int(setting.monitoring_frequency_hours or 24))
    scheduler.add_job(
        execute_monitoring_cycle_job,
        IntervalTrigger(hours=mon_hours),
        id="periodic_source_monitoring",
        replace_existing=True,
    )


def get_scheduler_status() -> dict[str, Any]:
    jobs = []
    for job in scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
            "trigger": str(job.trigger),
        })
    return {"running": scheduler.running, "jobs": jobs}
