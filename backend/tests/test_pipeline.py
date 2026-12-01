from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

# Use isolated test DB
TEST_DB = Path("/tmp/signal_stack_test.db")
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["LLM_PROVIDER"] = "fallback"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal, init_db
from app.main import app
from app.models import Company, IntelligenceSignal, Source
from app.services.crawler import canonicalize_url, jaccard_similarity, normalize_title_tokens
from app.services.ranker import score_and_explain_signal


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


def test_health_and_company_setup(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    c1 = client.post("/api/companies", json={"name": "MeetUniversity", "website_url": "https://www.meetuniversity.com"})
    assert c1.status_code == 200
    comp1 = c1.json()
    assert comp1["domain"] == "meetuniversity.com"

    c2 = client.post("/api/companies", json={"name": "PostHog", "website_url": "https://posthog.com"})
    assert c2.status_code == 200
    comp2 = c2.json()
    assert comp2["domain"] == "posthog.com"

    # Seed distinct research contexts so interview generation test runs deterministically offline
    db = SessionLocal()
    try:
        m1 = db.query(Company).filter(Company.id == comp1["id"]).first()
        m1.industry = "International Higher Education & Study Abroad EdTech"
        m1.summary = "Connects prospective international students with global universities."
        m1.initial_research_json = {
            "industry": m1.industry,
            "products_services": ["University Discovery Platform", "Admissions Counseling"],
            "customer_segments": ["International Students", "Partner Universities"],
            "problem_space_keywords": ["study abroad", "university", "admission", "scholarship", "visa"],
            "verified_facts": [{"fact": "MeetUniversity connects students with universities.", "source_url": "https://www.meetuniversity.com", "evidence_snippet": "Study abroad platform"}],
            "assumptions": [{"assumption": "Revenue comes from university placement commissions.", "basis": "EdTech norm", "needs_verification": "Confirm in interview"}],
        }
        m2 = db.query(Company).filter(Company.id == comp2["id"]).first()
        m2.industry = "Developer Tools & Product Analytics SaaS"
        m2.summary = "Open-source product analytics, session replay, and feature flags for engineers."
        m2.initial_research_json = {
            "industry": m2.industry,
            "products_services": ["Product Analytics", "Session Replay", "Feature Flags"],
            "customer_segments": ["Software Engineers", "Startup Product Teams"],
            "problem_space_keywords": ["analytics", "telemetry", "feature flags", "session replay"],
            "verified_facts": [{"fact": "PostHog provides open-source product analytics.", "source_url": "https://posthog.com", "evidence_snippet": "Product OS for developers"}],
            "assumptions": [{"assumption": "Usage-based pricing drives expansion.", "basis": "SaaS model", "needs_verification": "Confirm in interview"}],
        }
        db.commit()
    finally:
        db.close()

    # Verify adaptive interview generates 10 distinct questions per company
    q1 = client.post(f"/api/companies/{comp1['id']}/interview/start").json()
    q2 = client.post(f"/api/companies/{comp2['id']}/interview/start").json()
    assert len(q1) == 10
    assert len(q2) == 10
    assert q1[0]["question_text"] != q2[0]["question_text"]
    assert "MeetUniversity" in q1[0]["question_text"]
    assert "PostHog" in q2[0]["question_text"]

    # Answer Q1 and check follow-up + profile update, skip Q2 as confidential
    ans = client.post(
        f"/api/companies/{comp1['id']}/interview/questions/{q1[0]['id']}/answer",
        json={"answer_text": "University placement fees and test prep partnerships.", "is_skipped": False, "generate_followup": True},
    )
    assert ans.status_code == 200
    assert ans.json()["question"]["follow_up_question"] != ""

    skip = client.post(
        f"/api/companies/{comp1['id']}/interview/questions/{q1[1]['id']}/answer",
        json={"answer_text": "", "is_skipped": True, "generate_followup": True},
    )
    assert skip.status_code == 200
    assert skip.json()["question"]["is_skipped"] is True
    assert "highest_value_segments" in skip.json()["profile"]["confidential_skips"]


def test_url_canonicalization_and_deduplication():
    u1 = canonicalize_url("https://www.Example.com/blog/post/?utm_source=twitter&utm_medium=social")
    u2 = canonicalize_url("http://example.com/blog/post")
    assert u1 == u2

    t1 = normalize_title_tokens("UK announces new graduate visa rules for international students")
    t2 = normalize_title_tokens("UK announces new graduate visa rules for international students!")
    assert jaccard_similarity(t1, t2) >= 0.85


def test_internal_upload_csv_and_xlsx_and_brief(client: TestClient):
    companies = client.get("/api/companies").json()
    mu = next(c for c in companies if c["name"] == "MeetUniversity")
    cid = mu["id"]

    # Upload CSV CRM/lost-deal export
    csv_data = (
        "deal_id,stage,notes\n"
        "D-101,Closed Lost,Student complained visa fee transparency was unclear and pricing felt too expensive\n"
        "D-102,Closed Lost,Switched to competitor due to missing scholarship calculator feature\n"
        "D-103,Support Escalation,Risk of refund escalation after 5 day delay in counselor response\n"
    ).encode("utf-8")

    up_csv = client.post(
        f"/api/companies/{cid}/internal/upload",
        files={"file": ("crm_lost_deals.csv", io.BytesIO(csv_data), "text/csv")},
    )
    assert up_csv.status_code == 200
    assert up_csv.json()["signals_created"] >= 2

    # Upload Excel workbook
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ticket_id", "feedback"])
    ws.append(["T-9", "Feature request: need automated UK CAS document checklist integration"])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    xlsx_buf.seek(0)

    up_xlsx = client.post(
        f"/api/companies/{cid}/internal/upload",
        files={"file": ("support_feedback.xlsx", xlsx_buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_xlsx.status_code == 200
    assert up_xlsx.json()["row_or_page_count"] == 1

    # Add manual sources (and verify duplicate URL prevention)
    s1 = client.post(
        f"/api/companies/{cid}/sources",
        json={
            "category": "market",
            "name": "UKCISA Student News",
            "url": "https://www.ukcisa.org.uk/Information--Advice",
            "source_type": "regulatory",
            "reason_for_inclusion": "Authoritative UK international student visa policy guidance.",
        },
    )
    assert s1.status_code == 200

    dup = client.post(
        f"/api/companies/{cid}/sources",
        json={
            "category": "market",
            "name": "Duplicate UKCISA",
            "url": "http://ukcisa.org.uk/Information--Advice?utm_source=test",
            "source_type": "regulatory",
            "reason_for_inclusion": "Duplicate test",
        },
    )
    assert dup.status_code == 409

    # Generate Monday Brief and test action tracking
    brief_res = client.post(f"/api/companies/{cid}/briefs/generate")
    assert brief_res.status_code == 200
    brief = brief_res.json()
    assert len(brief["report_json"]["source_appendix"]) >= 1
    assert "1. Executive Summary" in brief["markdown_content"]
    assert "10. Source Appendix" in brief["markdown_content"]

    if brief["actions"]:
        act_id = brief["actions"][0]["id"]
        patch = client.patch(f"/api/companies/{cid}/briefs/actions/{act_id}", json={"status": "done"})
        assert patch.status_code == 200
        assert patch.json()["status"] == "done"


def test_ranker_separate_measures():
    db = SessionLocal()
    try:
        company = db.query(Company).first()
        src = Source(
            company_id=company.id,
            category="market",
            name="Community Post",
            url="https://reddit.com/r/studyAbroad",
            canonical_url="https://reddit.com/r/studyAbroad",
            reason_for_inclusion="Test",
            specificity_score=90.0,
            credibility_score=55.0,
            credibility_tier="community_ugc",
        )
        scores = score_and_explain_signal(
            company=company,
            source=src,
            category="market",
            title="New visa policy impacts university admissions",
            verified_summary="Visa cap changes affect prospective student enrollment.",
            evidence_snippet="Official announcement cites a 15% cap on postgraduate dependent visas.",
            published_at="2026-11-30",
            source_url="https://reddit.com/r/studyAbroad/123",
            verification_status="partially_verified",
            urgency="high",
            sentiment_or_type="threat",
        )
        # Strategic relevance is high while source reliability remains medium/low (not conflated!)
        assert scores["strategic_relevance"] in {"high", "medium"}
        assert scores["source_reliability"] == "low"
        assert scores["evidence_strength"] in {"moderate", "strong"}
        assert "Importance" in scores["ranking_explanation"]
    finally:
        db.close()
