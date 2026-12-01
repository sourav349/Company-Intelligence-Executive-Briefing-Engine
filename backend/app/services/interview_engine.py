from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..models import Company, InterviewQuestion
from .llm_router import llm_router

logger = logging.getLogger(__name__)

DIMENSIONS = [
    ("revenue_lines", "Primary business lines & revenue streams"),
    ("highest_value_segments", "Highest-value customer segments (ICP)"),
    ("customer_problems", "Current customer problems & unmet needs"),
    ("differentiation", "Why customers choose you over alternatives"),
    ("competitors", "Important competitors & substitutes"),
    ("market_changes", "Major industry, regulatory & market shifts"),
    ("material_risks", "Developments that could materially affect the business"),
    ("growth_priorities", "Growth priorities over the next 6–12 months"),
    ("internal_context", "Internal business signals that should guide decisions"),
    ("founder_decisions", "Key decisions this intelligence system must help you make"),
]


async def generate_initial_questions(db: Session, company: Company) -> list[InterviewQuestion]:
    """Generate 10 tailored interview questions grounded in initial research (never identical across companies)."""
    existing = (
        db.query(InterviewQuestion)
        .filter(InterviewQuestion.company_id == company.id)
        .order_by(InterviewQuestion.question_number)
        .all()
    )
    if existing:
        return existing

    research = company.initial_research_json or {}
    industry = company.industry or research.get("industry") or "Technology"
    products = research.get("products_services") or []
    segments = research.get("customer_segments") or []
    assumptions = research.get("assumptions") or []
    facts = research.get("verified_facts") or []

    system_prompt = (
        "You are an executive strategy interviewer onboarding a founder onto Signal Stack. "
        "Generate EXACTLY 10 deeply specific, company-tailored interview questions based on the company's "
        "initial research below. Never ask generic boilerplate questions — reference the company's actual "
        "products, segments, geography, and unverified assumptions from the research.\n"
        "Cover these 10 dimensions in order (1..10): "
        "1) revenue_lines, 2) highest_value_segments, 3) customer_problems, 4) differentiation, "
        "5) competitors, 6) market_changes, 7) material_risks, 8) growth_priorities, "
        "9) internal_context, 10) founder_decisions.\n"
        "Return strict JSON: {\"questions\": [{\"question_number\": 1, \"dimension\": \"revenue_lines\", "
        "\"question_text\": \"...\", \"rationale\": \"why this matters for Signal Stack\"}]}"
    )

    user_prompt = (
        f"Company: {company.name} ({company.website_url})\n"
        f"Industry: {industry}\n"
        f"Summary: {company.summary}\n"
        f"Observed Products/Services: {products}\n"
        f"Observed Customer Segments: {segments}\n"
        f"Verified Facts: {[f.get('fact') for f in facts[:5]]}\n"
        f"Unverified Assumptions to probe: {[a.get('assumption') for a in assumptions[:4]]}"
    )

    llm_data, _mode = await llm_router.complete_json(system_prompt, user_prompt)
    items: list[dict[str, Any]] = []
    if isinstance(llm_data, dict) and isinstance(llm_data.get("questions"), list) and len(llm_data["questions"]) >= 10:
        items = llm_data["questions"][:10]
    else:
        items = _build_company_tailored_questions(company, research)

    created: list[InterviewQuestion] = []
    for idx, q in enumerate(items, start=1):
        dim_default = DIMENSIONS[idx - 1][0]
        row = InterviewQuestion(
            company_id=company.id,
            question_number=idx,
            dimension=q.get("dimension") or dim_default,
            question_text=q["question_text"],
            rationale=q.get("rationale") or DIMENSIONS[idx - 1][1],
        )
        db.add(row)
        created.append(row)

    db.commit()
    for row in created:
        db.refresh(row)
    return created


def _build_company_tailored_questions(company: Company, research: dict[str, Any]) -> list[dict[str, str]]:
    """Construct 10 questions dynamically parameterized by the company's actual crawled facts & domain."""
    name = company.name
    ind = company.industry or research.get("industry") or "your industry"
    prods = research.get("products_services") or [f"{name}'s core offering"]
    segs = research.get("customer_segments") or ["your target buyers"]
    kws = research.get("problem_space_keywords") or [ind.split()[0].lower()]
    prod_str = "; ".join(str(p)[:65] for p in prods[:2])
    seg_str = "; ".join(str(s)[:65] for s in segs[:2])
    kw_str = ", ".join(kws[:4])
    assumptions = research.get("assumptions") or []
    assumption_note = assumptions[0].get("assumption", "")[:110] if assumptions else f"public positioning on {company.domain}"

    return [
        {
            "dimension": "revenue_lines",
            "question_text": f"On {company.domain}, {name} highlights offerings around ({prod_str}). Which specific business lines or monetization streams drive the majority of your revenue today—and which are still experimental?",
            "rationale": f"Grounds Signal Stack weights in {name}'s actual unit economics rather than public marketing copy.",
        },
        {
            "dimension": "highest_value_segments",
            "question_text": f"Your public pages reference segments like ({seg_str}). Within {ind}, which exact customer profile delivers the highest lifetime value or fastest conversion for {name}?",
            "rationale": "Focuses Customer Signal Stack discovery on high-value buyer communities instead of noisy general traffic.",
        },
        {
            "dimension": "customer_problems",
            "question_text": f"When prospects in {ind} first come to {name} (around themes like {kw_str}), what urgent problem or broken workflow are they trying to solve that alternatives fail to address?",
            "rationale": "Defines the exact customer pain-point vocabulary to monitor across Reddit, forums, and review sites.",
        },
        {
            "dimension": "differentiation",
            "question_text": f"Given our initial observation ({assumption_note}), what are the top 2–3 reasons customers ultimately choose {name} over status-quo workarounds or competing solutions?",
            "rationale": "Identifies moat pillars so competitor tracking flags threats to your real differentiation.",
        },
        {
            "dimension": "competitors",
            "question_text": f"Who are the 3–6 direct competitors, regional players, or substitute tools you most frequently see in deals or evaluations against {name}?",
            "rationale": "Seeds and validates the 5–10 competitor profiles tracked by the Competitor Signal Stack.",
        },
        {
            "dimension": "market_changes",
            "question_text": f"Across {ind}, what regulatory, pricing, AI, or ecosystem shifts over the past 12 months are changing how {name}'s customers buy or operate?",
            "rationale": "Separates material market developments from generic industry news in Market Intelligence.",
        },
        {
            "dimension": "material_risks",
            "question_text": f"What external development—such as a policy change, platform dependency, competitor price war, or demand shift—could materially hurt {name}'s pipeline in the next 2 quarters?",
            "rationale": "Calibrates urgency and threat-alerting thresholds in the Intelligence Analysis Engine.",
        },
        {
            "dimension": "growth_priorities",
            "question_text": f"Over the next 6–12 months, what are {name}'s top 2–3 strategic priorities (e.g., new geographies, enterprise upmarket move, new product launch, retention)?",
            "rationale": "Drives strategic relevance scoring in Intelligence Ranking and Monday Morning Brief recommendations.",
        },
        {
            "dimension": "internal_context",
            "question_text": f"What internal realities—such as recurring sales objections, support bottlenecks, or partner constraints—should {name}'s intelligence system weigh when recommending actions? (Skip if confidential.)",
            "rationale": "Connects external market signals with internal operational constraints.",
        },
        {
            "dimension": "founder_decisions",
            "question_text": f"If you read {name}'s Monday Morning Brief every week, what 2–3 recurring executive decisions should it directly help you make faster or better?",
            "rationale": "Aligns Section 8 (Recommended Actions) of the Monday Brief to real founder decision-making.",
        },
    ]


async def generate_followup_question(
    company: Company,
    question: InterviewQuestion,
    previous_qa: list[InterviewQuestion],
) -> str:
    """Generate one contextual follow-up probe based on the founder's answer and prior interview context."""
    if question.is_skipped or len((question.answer_text or "").strip()) < 8:
        return ""

    prior_summary = "\n".join(
        f"Q{q.question_number} ({q.dimension}): {q.answer_text[:180]}"
        for q in previous_qa
        if q.id != question.id and q.answer_text and not q.is_skipped
    )

    system_prompt = (
        "You are conducting an adaptive executive interview. Based on the founder's answer to the current question "
        "and previous answers (to avoid repeating already-covered topics), generate ONE sharp, concise follow-up "
        "question that uncovers concrete monitoring targets (specific segments, geographies, pricing triggers, or "
        "competitor names). If the answer is already comprehensive and specific, return an empty string \"\".\n"
        'Return strict JSON: {"follow_up_question": "..."}'
    )
    user_prompt = (
        f"Company: {company.name} ({company.industry})\n"
        f"Previous answers:\n{prior_summary or 'None yet'}\n\n"
        f"Current Question ({question.dimension}): {question.question_text}\n"
        f"Founder's Answer: {question.answer_text}"
    )

    llm_data, _ = await llm_router.complete_json(system_prompt, user_prompt)
    if isinstance(llm_data, dict) and isinstance(llm_data.get("follow_up_question"), str):
        return llm_data["follow_up_question"].strip()

    # Deterministic contextual follow-up tailored by dimension & answer content
    ans = question.answer_text.strip()
    dim = question.dimension
    if len(ans) > 260:
        return ""  # Already detailed
    followup_map = {
        "revenue_lines": f"Which specific customer tier or geography contributes the fastest-growing share of that revenue for {company.name}?",
        "highest_value_segments": "What common trigger event usually prompts that high-value segment to start looking for a solution?",
        "customer_problems": "Where do these customers publicly complain or ask for help about this problem before finding you?",
        "differentiation": "On the flip side, in deals you lose, what is the #1 reason prospects cite for choosing another option?",
        "competitors": "Are there any newer AI-native startups or DIY workarounds quietly eating into your mid-funnel deals?",
        "market_changes": "Which specific countries, regulators, or industry bodies should we prioritize in weekly market checks?",
        "material_risks": "What early warning indicator would tell you 60–90 days ahead that this risk is materializing?",
        "growth_priorities": "Which single metric will tell you in 6 months whether that top priority is succeeding?",
        "internal_context": "Do you have CRM exports, support logs, or call notes you plan to upload into Internal Intelligence?",
        "founder_decisions": "Who on your leadership team owns acting on pricing, product, or competitive threats each week?",
    }
    return followup_map.get(dim, f"Can you share one concrete example or metric that illustrates this for {company.name}?")


def rebuild_company_profile_from_interview(db: Session, company: Company) -> dict[str, Any]:
    """Synthesize structured Company Intelligence Profile from initial research + all interview Q&As."""
    questions = (
        db.query(InterviewQuestion)
        .filter(InterviewQuestion.company_id == company.id)
        .order_by(InterviewQuestion.question_number)
        .all()
    )
    research = company.initial_research_json or {}
    existing_profile = dict(company.profile_json or {})

    dim_answers: dict[str, str] = {}
    confidential_skips: list[str] = []
    for q in questions:
        if q.is_skipped:
            confidential_skips.append(q.dimension)
            continue
        combined = (q.answer_text or "").strip()
        if q.follow_up_answer and not q.follow_up_skipped:
            combined = f"{combined} [Follow-up detail: {q.follow_up_answer.strip()}]".strip()
        if combined:
            dim_answers[q.dimension] = combined

    def _split_list(text: str) -> list[str]:
        if not text:
            return []
        parts = [p.strip(" -•\t") for p in re.split(r"[\n,;]+", text) if len(p.strip()) > 2]
        return parts[:8]

    # Extract priority keywords from answered dimensions
    all_answer_blob = " ".join(dim_answers.values()).lower()
    extra_kws = re.findall(r"[a-z]{4,}", all_answer_blob)
    stop = {"that", "this", "with", "from", "have", "they", "their", "about", "which", "more", "most", "follow", "detail"}
    freq: dict[str, int] = {}
    for w in extra_kws:
        if w not in stop:
            freq[w] = freq.get(w, 0) + 1
    top_ans_kws = [k for k, _ in sorted(freq.items(), key=lambda x: -x[1])[:10]]

    named_competitors = _split_list(dim_answers.get("competitors", ""))
    profile = {
        **existing_profile,
        "company_name": company.name,
        "website_url": company.website_url,
        "industry": company.industry or research.get("industry", ""),
        "primary_business_lines": _split_list(dim_answers.get("revenue_lines", "")) or research.get("products_services", []),
        "highest_value_segments": _split_list(dim_answers.get("highest_value_segments", "")) or research.get("customer_segments", []),
        "customer_problems": [dim_answers["customer_problems"]] if "customer_problems" in dim_answers else existing_profile.get("customer_problems", []),
        "differentiation": dim_answers.get("differentiation") or research.get("value_proposition", ""),
        "named_competitors": named_competitors,
        "market_changes": [dim_answers["market_changes"]] if "market_changes" in dim_answers else existing_profile.get("market_changes", []),
        "material_risks": [dim_answers["material_risks"]] if "material_risks" in dim_answers else existing_profile.get("material_risks", []),
        "growth_priorities": _split_list(dim_answers.get("growth_priorities", "")) or existing_profile.get("growth_priorities", []),
        "internal_context": dim_answers.get("internal_context", existing_profile.get("internal_context", "")),
        "founder_decisions": _split_list(dim_answers.get("founder_decisions", "")) or existing_profile.get("founder_decisions", []),
        "priority_keywords": list(dict.fromkeys(top_ans_kws + (research.get("problem_space_keywords") or [])))[:15],
        "confidential_skips": confidential_skips,
        "interview_completion": f"{sum(1 for q in questions if q.answer_text or q.is_skipped)}/{len(questions)}",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    company.profile_json = profile
    if sum(1 for q in questions if q.answer_text or q.is_skipped) >= len(questions) and company.status in {"setup", "researched"}:
        company.status = "interviewed"
    db.commit()
    db.refresh(company)
    return profile
