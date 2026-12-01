from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    website_url = Column(String(500), nullable=False)
    domain = Column(String(255), nullable=False, index=True)
    industry = Column(String(200), default="")
    summary = Column(Text, default="")
    status = Column(String(50), default="setup")  # setup | researched | interviewed | active

    initial_research_json = Column(JSON, default=dict)
    profile_json = Column(JSON, default=dict)
    context_version = Column(Integer, default=1)
    last_context_change_summary = Column(Text, default="")

    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    questions = relationship("InterviewQuestion", back_populates="company", cascade="all, delete-orphan", order_by="InterviewQuestion.question_number")
    competitors = relationship("Competitor", back_populates="company", cascade="all, delete-orphan")
    sources = relationship("Source", back_populates="company", cascade="all, delete-orphan")
    signals = relationship("IntelligenceSignal", back_populates="company", cascade="all, delete-orphan")
    internal_docs = relationship("InternalDocument", back_populates="company", cascade="all, delete-orphan")
    briefs = relationship("MondayBrief", back_populates="company", cascade="all, delete-orphan")
    audits = relationship("SourceHealthAudit", back_populates="company", cascade="all, delete-orphan")
    reassessments = relationship("ContextReassessment", back_populates="company", cascade="all, delete-orphan")


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    question_number = Column(Integer, nullable=False)
    dimension = Column(String(100), nullable=False)
    question_text = Column(Text, nullable=False)
    rationale = Column(Text, default="")
    answer_text = Column(Text, default="")
    is_skipped = Column(Boolean, default=False)
    is_edited = Column(Boolean, default=False)

    follow_up_question = Column(Text, default="")
    follow_up_answer = Column(Text, default="")
    follow_up_skipped = Column(Boolean, default=False)

    asked_at = Column(DateTime(timezone=True), default=utcnow)
    answered_at = Column(DateTime(timezone=True), nullable=True)

    company = relationship("Company", back_populates="questions")


class Competitor(Base):
    __tablename__ = "competitors"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    website_url = Column(String(500), default="")
    competitor_type = Column(String(50), default="direct")  # direct | substitute | emerging
    why_it_matters = Column(Text, nullable=False)
    monitoring_focus = Column(Text, default="")
    status = Column(String(50), default="active")  # active | archived
    discovered_from = Column(String(255), default="research")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    company = relationship("Company", back_populates="competitors")
    sources = relationship("Source", back_populates="competitor")


class Source(Base):
    __tablename__ = "sources"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    competitor_id = Column(Integer, ForeignKey("competitors.id", ondelete="SET NULL"), nullable=True)

    category = Column(String(50), nullable=False, index=True)  # customers | competitors | market | internal
    name = Column(String(255), nullable=False)
    url = Column(String(1000), nullable=False)
    canonical_url = Column(String(1000), nullable=False, index=True)
    source_type = Column(String(50), default="webpage")  # rss | webpage | forum_search | news_search | review_site | regulatory | competitor_site | internal_upload

    reason_for_inclusion = Column(Text, nullable=False)
    specificity_score = Column(Float, default=75.0)
    recency_score = Column(Float, default=75.0)
    credibility_score = Column(Float, default=75.0)
    credibility_tier = Column(String(50), default="reputable_media")  # primary_official | reputable_media | community_ugc | search_index | internal_doc

    approval_status = Column(String(50), default="approved")  # approved | discovered | rejected | archived
    health_status = Column(String(50), default="unchecked")  # healthy | degraded | dead | robots_blocked | unchecked
    robots_allowed = Column(Boolean, default=True)
    last_http_status = Column(Integer, nullable=True)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    last_changed_at = Column(DateTime(timezone=True), nullable=True)
    last_content_hash = Column(String(128), default="")
    consecutive_failures = Column(Integer, default=0)
    duplicate_of_id = Column(Integer, ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    relevance_status = Column(String(50), default="relevant")  # relevant | declining | stale

    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    company = relationship("Company", back_populates="sources")
    competitor = relationship("Competitor", back_populates="sources")
    snapshots = relationship("CrawlSnapshot", back_populates="source", cascade="all, delete-orphan")


class CrawlSnapshot(Base):
    __tablename__ = "crawl_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    url = Column(String(1000), nullable=False)
    http_status = Column(Integer, nullable=True)
    content_hash = Column(String(128), default="")
    raw_title = Column(String(500), default="")
    extracted_text_preview = Column(Text, default="")
    items_found = Column(Integer, default=0)
    new_items_count = Column(Integer, default=0)
    duplicates_skipped = Column(Integer, default=0)
    changed = Column(Boolean, default=False)
    error_message = Column(Text, default="")
    crawled_at = Column(DateTime(timezone=True), default=utcnow)

    source = relationship("Source", back_populates="snapshots")


class IntelligenceSignal(Base):
    __tablename__ = "intelligence_signals"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    competitor_id = Column(Integer, ForeignKey("competitors.id", ondelete="SET NULL"), nullable=True)

    category = Column(String(50), nullable=False, index=True)  # customers | competitors | market | internal
    title = Column(String(500), nullable=False)
    source_name = Column(String(255), nullable=False)
    source_url = Column(String(1000), nullable=False)
    published_at = Column(String(100), default="")
    discovered_at = Column(DateTime(timezone=True), default=utcnow)
    content_hash = Column(String(128), index=True)
    dedup_key = Column(String(255), index=True)

    # Evidence vs Interpretation (Strict Separation)
    verified_event_summary = Column(Text, nullable=False)
    evidence_snippet = Column(Text, nullable=False)
    verification_status = Column(String(50), default="verified")  # verified | partially_verified | unverified
    verification_notes = Column(Text, default="")

    strategic_interpretation = Column(Text, nullable=False)
    why_it_matters = Column(Text, nullable=False)
    affected_business_area = Column(String(150), default="Strategy")
    sentiment_or_type = Column(String(50), default="neutral")  # opportunity | threat | neutral
    urgency = Column(String(50), default="medium")  # critical | high | medium | low
    recommended_action = Column(Text, default="")

    # 6 Ranking Dimensions + Separate Measures
    relevance_score = Column(Float, default=50.0)
    business_impact_score = Column(Float, default=50.0)
    urgency_score = Column(Float, default=50.0)
    source_credibility_score = Column(Float, default=50.0)
    recency_score = Column(Float, default=50.0)
    novelty_score = Column(Float, default=50.0)
    importance_score = Column(Float, default=50.0, index=True)

    source_reliability = Column(String(50), default="medium")  # high | medium | low
    source_reliability_score = Column(Float, default=60.0)
    evidence_strength = Column(String(50), default="moderate")  # strong | moderate | weak
    evidence_strength_score = Column(Float, default=60.0)
    strategic_relevance = Column(String(50), default="medium")  # high | medium | low
    strategic_relevance_score = Column(Float, default=60.0)
    ranking_explanation = Column(Text, default="")

    is_duplicate = Column(Boolean, default=False)
    duplicate_of_signal_id = Column(Integer, ForeignKey("intelligence_signals.id", ondelete="SET NULL"), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utcnow)

    company = relationship("Company", back_populates="signals")


class InternalDocument(Base):
    __tablename__ = "internal_documents"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    file_size = Column(Integer, default=0)
    row_or_page_count = Column(Integer, default=0)
    extracted_summary_json = Column(JSON, default=dict)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow)

    company = relationship("Company", back_populates="internal_docs")


class MondayBrief(Base):
    __tablename__ = "monday_briefs"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(300), nullable=False)
    period_start = Column(String(50), default="")
    period_end = Column(String(50), default="")
    generated_at = Column(DateTime(timezone=True), default=utcnow)
    trigger_type = Column(String(50), default="manual")  # manual | scheduled_weekly
    generation_mode = Column(String(100), default="deterministic_fallback")
    delivery_status = Column(String(50), default="ready")  # ready | delivered

    report_json = Column(JSON, default=dict)
    markdown_content = Column(Text, default="")
    email_html_content = Column(Text, default="")
    signal_count_used = Column(Integer, default=0)

    company = relationship("Company", back_populates="briefs")
    actions = relationship("BriefAction", back_populates="brief", cascade="all, delete-orphan")


class BriefAction(Base):
    __tablename__ = "brief_actions"

    id = Column(Integer, primary_key=True, index=True)
    brief_id = Column(Integer, ForeignKey("monday_briefs.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    action_text = Column(Text, nullable=False)
    reason = Column(Text, default="")
    suggested_owner = Column(String(150), default="Founder / Leadership")
    priority = Column(String(50), default="medium")
    status = Column(String(50), default="pending")  # pending | in_progress | done
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    brief = relationship("MondayBrief", back_populates="actions")


class SourceHealthAudit(Base):
    __tablename__ = "source_health_audits"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    run_at = Column(DateTime(timezone=True), default=utcnow)
    trigger_type = Column(String(50), default="manual")  # manual | scheduled_monthly
    total_sources = Column(Integer, default=0)
    healthy_count = Column(Integer, default=0)

    dead_urls_json = Column(JSON, default=list)
    duplicates_json = Column(JSON, default=list)
    inactive_sources_json = Column(JSON, default=list)
    declining_relevance_json = Column(JSON, default=list)
    newly_discovered_json = Column(JSON, default=list)
    recommended_additions_json = Column(JSON, default=list)
    recommended_removals_json = Column(JSON, default=list)
    summary_markdown = Column(Text, default="")

    company = relationship("Company", back_populates="audits")


class ContextReassessment(Base):
    __tablename__ = "context_reassessments"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    triggered_by = Column(String(100), default="profile_update")
    old_context_summary = Column(Text, default="")
    new_context_summary = Column(Text, default="")
    deprecated_sources_json = Column(JSON, default=list)
    reprioritized_sources_json = Column(JSON, default=list)
    new_recommendations_json = Column(JSON, default=list)
    explanation_markdown = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    company = relationship("Company", back_populates="reassessments")


class SchedulerSetting(Base):
    __tablename__ = "scheduler_settings"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True)
    briefing_day = Column(String(20), default="mon")  # mon..sun
    briefing_time = Column(String(10), default="07:00")  # HH:MM
    timezone = Column(String(100), default="UTC")
    monitoring_frequency_hours = Column(Integer, default=24)
    source_refresh_frequency_hours = Column(Integer, default=168)
    monthly_audit_day = Column(Integer, default=1)  # 1..28
    llm_provider = Column(String(50), default="auto")
    llm_model = Column(String(150), default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class JobRun(Base):
    __tablename__ = "job_runs"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True)
    job_type = Column(String(100), nullable=False)  # weekly_brief | monthly_audit | source_monitoring
    status = Column(String(50), default="running")  # running | success | failed
    started_at = Column(DateTime(timezone=True), default=utcnow)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    summary = Column(Text, default="")
    error_message = Column(Text, default="")
