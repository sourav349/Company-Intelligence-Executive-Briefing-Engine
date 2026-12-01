from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class CompanyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    website_url: str = Field(..., min_length=3, max_length=500)


class CompanyProfileUpdate(BaseModel):
    industry: Optional[str] = None
    summary: Optional[str] = None
    profile_json: Optional[dict[str, Any]] = None
    change_note: str = "Updated company context"
    auto_reassess: bool = True


class CompanyOut(BaseModel):
    id: int
    name: str
    website_url: str
    domain: str
    industry: str
    summary: str
    status: str
    initial_research_json: dict[str, Any]
    profile_json: dict[str, Any]
    context_version: int
    last_context_change_summary: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class InterviewQuestionOut(BaseModel):
    id: int
    company_id: int
    question_number: int
    dimension: str
    question_text: str
    rationale: str
    answer_text: str
    is_skipped: bool
    is_edited: bool
    follow_up_question: str
    follow_up_answer: str
    follow_up_skipped: bool
    asked_at: Optional[datetime] = None
    answered_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class InterviewAnswerIn(BaseModel):
    answer_text: str = ""
    is_skipped: bool = False
    generate_followup: bool = True


class FollowUpAnswerIn(BaseModel):
    follow_up_answer: str = ""
    follow_up_skipped: bool = False


class InterviewEditIn(BaseModel):
    answer_text: Optional[str] = None
    is_skipped: Optional[bool] = None
    follow_up_answer: Optional[str] = None
    follow_up_skipped: Optional[bool] = None
    auto_reassess: bool = True


class CompetitorOut(BaseModel):
    id: int
    company_id: int
    name: str
    website_url: str
    competitor_type: str
    why_it_matters: str
    monitoring_focus: str
    status: str
    discovered_from: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SourceCreate(BaseModel):
    category: str = Field(..., pattern="^(customers|competitors|market|internal)$")
    name: str = Field(..., min_length=1, max_length=255)
    url: str = Field(..., min_length=3, max_length=1000)
    source_type: str = "webpage"
    reason_for_inclusion: str = Field(..., min_length=3)
    competitor_id: Optional[int] = None
    credibility_tier: str = "reputable_media"
    approval_status: str = "approved"


class SourceApprovalIn(BaseModel):
    approval_status: str = Field(..., pattern="^(approved|discovered|rejected|archived)$")


class SourceOut(BaseModel):
    id: int
    company_id: int
    competitor_id: Optional[int] = None
    category: str
    name: str
    url: str
    canonical_url: str
    source_type: str
    reason_for_inclusion: str
    specificity_score: float
    recency_score: float
    credibility_score: float
    credibility_tier: str
    approval_status: str
    health_status: str
    robots_allowed: bool
    last_http_status: Optional[int] = None
    last_checked_at: Optional[datetime] = None
    last_changed_at: Optional[datetime] = None
    consecutive_failures: int
    duplicate_of_id: Optional[int] = None
    relevance_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class CrawlSnapshotOut(BaseModel):
    id: int
    source_id: int
    url: str
    http_status: Optional[int] = None
    raw_title: str
    extracted_text_preview: str
    items_found: int
    new_items_count: int
    duplicates_skipped: int
    changed: bool
    error_message: str
    crawled_at: datetime

    model_config = {"from_attributes": True}


class IntelligenceSignalOut(BaseModel):
    id: int
    company_id: int
    source_id: Optional[int] = None
    competitor_id: Optional[int] = None
    category: str
    title: str
    source_name: str
    source_url: str
    published_at: str
    discovered_at: datetime
    verified_event_summary: str
    evidence_snippet: str
    verification_status: str
    verification_notes: str
    strategic_interpretation: str
    why_it_matters: str
    affected_business_area: str
    sentiment_or_type: str
    urgency: str
    recommended_action: str
    relevance_score: float
    business_impact_score: float
    urgency_score: float
    source_credibility_score: float
    recency_score: float
    novelty_score: float
    importance_score: float
    source_reliability: str
    source_reliability_score: float
    evidence_strength: str
    evidence_strength_score: float
    strategic_relevance: str
    strategic_relevance_score: float
    ranking_explanation: str
    is_duplicate: bool

    model_config = {"from_attributes": True}


class BriefActionOut(BaseModel):
    id: int
    brief_id: int
    action_text: str
    reason: str
    suggested_owner: str
    priority: str
    status: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class BriefActionUpdate(BaseModel):
    status: str = Field(..., pattern="^(pending|in_progress|done)$")


class MondayBriefOut(BaseModel):
    id: int
    company_id: int
    title: str
    period_start: str
    period_end: str
    generated_at: datetime
    trigger_type: str
    generation_mode: str
    delivery_status: str
    report_json: dict[str, Any]
    markdown_content: str
    email_html_content: str
    signal_count_used: int
    actions: list[BriefActionOut] = []

    model_config = {"from_attributes": True}


class SettingsUpdate(BaseModel):
    briefing_day: Optional[str] = None
    briefing_time: Optional[str] = None
    timezone: Optional[str] = None
    monitoring_frequency_hours: Optional[int] = None
    source_refresh_frequency_hours: Optional[int] = None
    monthly_audit_day: Optional[int] = None
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    gemini_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
