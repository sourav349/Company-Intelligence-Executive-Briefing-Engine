from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
DOCS_DIR = ROOT / "docs"
REPORTS_DIR = DOCS_DIR / "SAMPLE_REPORTS"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# Reset demo database for a clean reproducible demonstration run
DB_PATH = BACKEND_DIR / "data" / "signal_stack.db"
if DB_PATH.exists():
    DB_PATH.unlink()

sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, init_db
from app.models import Company, Competitor, IntelligenceSignal, InterviewQuestion, Source
from app.services.analyzer import monitor_and_analyze_company_sources
from app.services.brief_generator import generate_monday_brief
from app.services.crawler import extract_domain, normalize_url
from app.services.interview_engine import (
    generate_followup_question,
    generate_initial_questions,
    rebuild_company_profile_from_interview,
)
from app.services.internal_parser import analyze_internal_document
from app.services.ranker import score_and_explain_signal
from app.services.researcher import run_initial_research
from app.services.scheduler_service import execute_monthly_audit_job, execute_weekly_brief_job
from app.services.source_discovery import (
    discover_competitors_and_sources,
    reassess_signal_stack_on_context_change,
)

DEMO_COMPANIES = [
    {
        "name": "MeetUniversity",
        "website_url": "https://www.meetuniversity.com",
        "slug": "meetuniversity",
        "answers": [
            "Primary revenue comes from international university placement commissions, premium admissions counseling, and test-prep partner referrals.",
            "Undergraduate and postgraduate STEM/business applicants from India and South Asia targeting UK, US, Canada, and Australia.",
            "Students struggle with fragmented university admission requirements, opaque scholarship eligibility, and slow visa documentation guidance.",
            "Direct university counselor access, curated shortlisting, and end-to-end application tracking.",
            "Shiksha Study Abroad, Yocket, LeapScholar, IDP Education, LeverageEdu, ApplyBoard",
            "UK dependent visa restrictions, Canadian study permit caps, and rising interest in European English-taught programs.",
            "Sudden visa quota caps or post-study work permit changes in UK/Canada/Australia directly reduce lead-to-enrollment yield.",
            "Expand Germany and Ireland admission partnerships; automate AI-assisted SOP/shortlisting; lift counselor conversion rate by 25%.",
            "Counselors report rising student hesitation around high living costs and currency exchange risk.",
            "Which destination markets are gaining/losing student demand; what competitors are offering in zero-fee counseling; which visa policy changes need immediate messaging updates.",
        ],
    },
    {
        "name": "PostHog",
        "website_url": "https://posthog.com",
        "slug": "posthog",
        "answers": [
            "Usage-based cloud subscriptions across Product Analytics, Session Replay, Feature Flags, Experiments, and Data Warehouse.",
            "High-growth B2B SaaS and AI startups with engineering-led product teams (10 to 500 employees).",
            "Teams hate stitching together 5 separate tools (Amplitude + Hotjar + LaunchDarkly) with unpredictable enterprise sales gates.",
            "All-in-one developer platform, transparent usage pricing with generous free tier, and open-source self-hostable roots.",
            "Amplitude, Mixpanel, Statsig, LaunchDarkly, FullStory, Heap",
            "Shift toward AI product telemetry, LLM observability, and consolidation of dev-tool spend.",
            "Hyperscaler bundling or aggressive free-tier expansion by Amplitude/Statsig on feature flags and session replay.",
            "Grow AI engineering observability adoption, expand Data Warehouse syncs, and win mid-market engineering teams.",
            "Self-serve inbound conversion is strong, but multi-product expansion depends on fast SDK onboarding.",
            "Which competing analytics/flagging tools are changing pricing; what developers complain about in telemetry tools; emerging LLM observability needs.",
        ],
    },
    {
        "name": "Razorpay",
        "website_url": "https://razorpay.com",
        "slug": "razorpay",
        "answers": [
            "Payment gateway MDR/transaction fees, RazorpayX business banking, corporate cards, payroll, and POS offline payments.",
            "Digital-first D2C brands, SaaS platforms, and mid-market Indian enterprises with high UPI and recurring checkout volume.",
            "Merchants face checkout drop-offs, complex RBI compliance/KYC onboarding, and fragmented reconciliation across payouts and international payments.",
            "Developer-friendly APIs, high UPI/card success rates, and a unified suite spanning checkout, RazorpayX, and payroll.",
            "Cashfree Payments, PayU India, PhonePe Payment Gateway, Juspay, Stripe India, Payoneer",
            "RBI Payment Aggregator licensing rules, cross-border PA-CB approvals, and zero-MDR UPI economics pressure.",
            "Regulatory changes on payment aggregator settlement rules or rising competition from zero-fee UPI-first gateways.",
            "Scale cross-border international payments (MoneySaver/PA-CB), grow RazorpayX treasury/payroll adoption, and improve checkout conversion via AI.",
            "SMBs frequently ask about faster settlement cycles and transparent cross-border FX fees.",
            "Which RBI circular changes affect merchant onboarding; competitor gateway pricing or uptime incidents; merchant complaints on settlement delays.",
        ],
    },
]


async def main() -> None:
    init_db()
    db = SessionLocal()
    evidence_summary: dict[str, object] = {"companies": []}

    try:
        for spec in DEMO_COMPANIES:
            print(f"\n=== Processing {spec['name']} ({spec['website_url']}) ===")
            url = normalize_url(spec["website_url"])
            company = Company(name=spec["name"], website_url=url, domain=extract_domain(url), status="setup")
            db.add(company)
            db.commit()
            db.refresh(company)

            # 1. Initial Research
            research = await run_initial_research(company.name, company.website_url)
            company.industry = research.get("industry", "")
            company.summary = research.get("summary", "")
            company.initial_research_json = research
            company.status = "researched"
            db.commit()
            print(f"  [Research] Industry: {company.industry} | Verified facts: {len(research.get('verified_facts', []))}")

            # 2. 10-Question Adaptive Interview
            questions = await generate_initial_questions(db, company)
            for idx, q in enumerate(questions):
                q.answer_text = spec["answers"][idx]
                if idx == 0:
                    q.follow_up_question = await generate_followup_question(company, q, questions)
                    q.follow_up_answer = f"Confirmed primary focus for {company.name} core tier."
            db.commit()
            rebuild_company_profile_from_interview(db, company)
            print(f"  [Interview] Completed {len(questions)} tailored questions.")

            # 3. Signal Stack Build (Competitors + Sources)
            stack_res = await discover_competitors_and_sources(db, company, target_approved_min=20)
            print(f"  [Signal Stack] Competitors: {stack_res['competitors_count']} | Approved Sources: {stack_res['approved_sources_total']}")

            # 4. Internal Intelligence Upload (for MeetUniversity to showcase Category D)
            if spec["slug"] == "meetuniversity":
                sample_internal = (
                    "deal_id,outcome,segment,notes\n"
                    "MU-401,Closed Lost,UK Masters,Student chose LeapScholar due to faster turnaround on scholarship waiver review\n"
                    "MU-402,Closed Lost,Canada UG,Applicant hesitated on Canada GIC & living cost increase and switched to Germany inquiry\n"
                    "MU-403,Support Ticket,India UG,Request for real-time visa slot alert tracker and IELTS waiver university filter\n"
                    "MU-404,Sales Call,UK/Ireland,High inbound demand for Ireland 1-year Masters with post-study stayback clarity\n"
                )
                analysis, _ = await analyze_internal_document(company.name, company.industry, "meetuniversity_crm_notes.csv", sample_internal)
                for sig_spec in analysis.get("signals", []):
                    scores = score_and_explain_signal(
                        company=company,
                        source=None,
                        category="internal",
                        title=sig_spec["title"],
                        verified_summary=sig_spec["verified_fact"],
                        evidence_snippet=sig_spec["evidence_snippet"],
                        published_at="2026-12-01",
                        source_url="internal://upload/1/meetuniversity_crm_notes.csv",
                        verification_status="verified",
                        urgency=sig_spec.get("urgency", "high"),
                        sentiment_or_type=sig_spec.get("type", "threat"),
                    )
                    db.add(IntelligenceSignal(
                        company_id=company.id,
                        category="internal",
                        title=sig_spec["title"],
                        source_name="Internal: meetuniversity_crm_notes.csv",
                        source_url="internal://upload/1/meetuniversity_crm_notes.csv",
                        published_at="2026-12-01",
                        content_hash=f"internal-{sig_spec['title']}",
                        dedup_key=f"internal-{sig_spec['title']}",
                        verified_event_summary=sig_spec["verified_fact"],
                        evidence_snippet=sig_spec["evidence_snippet"],
                        verification_status="verified",
                        verification_notes="Extracted directly from uploaded CRM notes CSV.",
                        strategic_interpretation=sig_spec["strategic_interpretation"],
                        why_it_matters=sig_spec["why_it_matters"],
                        affected_business_area=sig_spec.get("affected_area", "Sales"),
                        sentiment_or_type=sig_spec.get("type", "threat"),
                        urgency=sig_spec.get("urgency", "high"),
                        recommended_action=sig_spec.get("recommended_action", ""),
                        **scores,
                    ))
                db.commit()

            # 5. Live Monitoring Crawl & Signal Extraction
            crawl_stats = await monitor_and_analyze_company_sources(db, company, max_sources=22)
            print(f"  [Crawler] Checked: {crawl_stats['sources_checked']} | Healthy: {crawl_stats['healthy_sources']} | New Signals: {crawl_stats['new_signals_created']} | Dups Skipped: {crawl_stats['duplicates_skipped']}")

            # 6. Generate Monday Morning Brief
            brief = await generate_monday_brief(db, company, trigger_type="manual")
            report_path = REPORTS_DIR / f"{spec['slug']}_monday_brief.md"
            report_path.write_text(brief.markdown_content, encoding="utf-8")
            print(f"  [Brief] Saved {report_path.name} ({brief.signal_count_used} signals used)")

            # 7. Stress Test: Context Change on MeetUniversity + Monthly Audit
            if spec["slug"] == "meetuniversity":
                old_prof = dict(company.profile_json or {})
                new_prof = {
                    **old_prof,
                    "growth_priorities": ["Germany and Ireland STEM postgraduate admissions", "AI visa readiness assistant"],
                    "priority_keywords": ["germany", "ireland", "aps certificate", "visa", "scholarship", "tuition free"],
                }
                company.profile_json = new_prof
                company.context_version += 1
                db.commit()
                reassessment = await reassess_signal_stack_on_context_change(
                    db, company, old_prof, new_prof,
                    reason="Strategic pivot toward Germany & Ireland STEM admissions due to UK/Canada visa caps",
                )
                print(f"  [Context Reassessment] Deprecated: {len(reassessment.deprecated_sources_json)} | Reprioritized: {len(reassessment.reprioritized_sources_json)} | New Recs: {len(reassessment.new_recommendations_json)}")

            # Collect verification metrics
            comps = db.query(Competitor).filter(Competitor.company_id == company.id).all()
            approved_srcs = db.query(Source).filter(Source.company_id == company.id, Source.approval_status == "approved").all()
            sigs = db.query(IntelligenceSignal).filter(IntelligenceSignal.company_id == company.id, IntelligenceSignal.is_duplicate == False).all()  # noqa: E712
            qs = db.query(InterviewQuestion).filter(InterviewQuestion.company_id == company.id).order_by(InterviewQuestion.question_number).all()

            evidence_summary["companies"].append({
                "id": company.id,
                "name": company.name,
                "domain": company.domain,
                "industry": company.industry,
                "interview_questions_count": len(qs),
                "sample_q1": qs[0].question_text if qs else "",
                "competitors_count": len(comps),
                "competitor_names": [c.name for c in comps],
                "approved_sources_count": len(approved_srcs),
                "signals_collected_count": len(sigs),
                "report_file": str(report_path.relative_to(ROOT)),
            })

        # Run Monthly Audit & Weekly Scheduler job verification
        audit_ids = await execute_monthly_audit_job(company_id=1, trigger_type="manual")
        weekly_ids = await execute_weekly_brief_job(company_id=1, trigger_type="scheduled_weekly")
        evidence_summary["monthly_audit_ids"] = audit_ids
        evidence_summary["weekly_job_brief_ids"] = weekly_ids
        evidence_summary["total_signals_across_demos"] = db.query(IntelligenceSignal).count()

        out_json = DOCS_DIR / "demo_verification_metrics.json"
        out_json.write_text(json.dumps(evidence_summary, indent=2), encoding="utf-8")
        print("\n=== DEMO COMPLETE ===")
        print(json.dumps(evidence_summary, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
