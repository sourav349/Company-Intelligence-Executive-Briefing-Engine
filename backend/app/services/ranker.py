from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import dateparser

from ..models import Company, IntelligenceSignal, Source


def _label_from_score(score: float, high_thresh: float = 75.0, med_thresh: float = 50.0, high_word: str = "high", med_word: str = "medium", low_word: str = "low") -> str:
    if score >= high_thresh:
        return high_word
    if score >= med_thresh:
        return med_word
    return low_word


def score_recency(published_at: str) -> float:
    if not published_at:
        return 55.0
    parsed = dateparser.parse(published_at)
    if not parsed:
        return 58.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    days_old = max(0.0, (now - parsed).total_seconds() / 86400.0)
    if days_old <= 2:
        return 96.0
    if days_old <= 7:
        return 88.0
    if days_old <= 14:
        return 78.0
    if days_old <= 30:
        return 66.0
    if days_old <= 90:
        return 48.0
    return 30.0


def score_and_explain_signal(
    company: Company,
    source: Source | None,
    category: str,
    title: str,
    verified_summary: str,
    evidence_snippet: str,
    published_at: str,
    source_url: str,
    verification_status: str,
    urgency: str,
    sentiment_or_type: str,
    existing_signals_count: int = 0,
) -> dict[str, Any]:
    """Compute the 6 ranking dimensions + separate reliability, evidence strength, and strategic relevance measures."""
    research = company.initial_research_json or {}
    profile = company.profile_json or {}

    company_terms = set(re.findall(
        r"[a-z0-9]{4,}",
        " ".join([
            company.name,
            company.industry or "",
            " ".join(str(k) for k in (research.get("problem_space_keywords") or [])),
            " ".join(str(k) for k in (profile.get("priority_keywords") or [])),
            " ".join(str(k) for k in (profile.get("growth_priorities") or [])),
            " ".join(str(k) for k in (profile.get("named_competitors") or [])),
        ]).lower(),
    ))
    signal_terms = set(re.findall(r"[a-z0-9]{4,}", f"{title} {verified_summary} {evidence_snippet}".lower()))
    overlap = len(company_terms & signal_terms)

    # 1. Relevance to the company (0-100)
    base_rel = 58.0 if category in {"competitors", "internal"} else 52.0
    relevance = min(98.0, base_rel + min(36.0, overlap * 7.5))
    if source and source.specificity_score:
        relevance = round(0.65 * relevance + 0.35 * source.specificity_score, 1)

    # 2. Urgency score (0-100)
    urgency_map = {"critical": 95.0, "high": 82.0, "medium": 60.0, "low": 35.0}
    urgency_score = urgency_map.get(urgency, 60.0)

    # 3. Business impact score (0-100)
    impact_base = 62.0
    if sentiment_or_type == "threat":
        impact_base += 14.0
    elif sentiment_or_type == "opportunity":
        impact_base += 10.0
    if category == "internal":
        impact_base += 10.0
    if any(w in f"{title} {verified_summary}".lower() for w in ("pricing", "launch", "regulation", "visa", "policy", "funding", "acquisition", "churn", "lost", "complaint", "ai")):
        impact_base += 12.0
    business_impact = round(min(97.0, 0.55 * impact_base + 0.45 * relevance), 1)

    # 4. Source credibility score (0-100)
    if source:
        cred_score = float(source.credibility_score)
    else:
        cred_score = 88.0 if category == "internal" else 70.0

    # 5. Recency score (0-100)
    recency = score_recency(published_at)

    # 6. Novelty score (0-100)
    novelty = max(45.0, round(92.0 - min(35.0, existing_signals_count * 2.5), 1))

    # Weighted composite importance score
    importance = round(
        0.26 * relevance
        + 0.24 * business_impact
        + 0.18 * urgency_score
        + 0.14 * cred_score
        + 0.10 * recency
        + 0.08 * novelty,
        1,
    )

    # Separate measure A: Source Reliability (independent of strategic relevance)
    source_reliability_score = round(cred_score, 1)
    source_reliability = _label_from_score(source_reliability_score, 80.0, 62.0)

    # Separate measure B: Evidence Strength (strictly factual proof: URL, verbatim quote, timestamp, verification)
    ev_score = 35.0
    if source_url and source_url.startswith(("http://", "https://", "internal://")):
        ev_score += 20.0
    if len((evidence_snippet or "").strip()) >= 60:
        ev_score += 20.0
    if published_at:
        ev_score += 10.0
    if verification_status == "verified":
        ev_score += 15.0
    elif verification_status == "partially_verified":
        ev_score += 7.0
    evidence_strength_score = round(min(98.0, ev_score), 1)
    evidence_strength = _label_from_score(evidence_strength_score, 78.0, 55.0, "strong", "moderate", "weak")

    # Separate measure C: Strategic Relevance
    strategic_relevance_score = round(0.6 * relevance + 0.4 * business_impact, 1)
    strategic_relevance = _label_from_score(strategic_relevance_score, 76.0, 54.0)

    explanation = (
        f"Importance {importance}/100 — driven by {strategic_relevance} strategic relevance ({relevance:.0f}), "
        f"{urgency} urgency ({urgency_score:.0f}), and business impact ({business_impact:.0f}). "
        f"Source reliability is {source_reliability} ({source_reliability_score:.0f}/100) while "
        f"evidence strength is {evidence_strength} ({evidence_strength_score:.0f}/100, status: {verification_status})."
    )

    return {
        "relevance_score": round(relevance, 1),
        "business_impact_score": round(business_impact, 1),
        "urgency_score": round(urgency_score, 1),
        "source_credibility_score": round(cred_score, 1),
        "recency_score": round(recency, 1),
        "novelty_score": round(novelty, 1),
        "importance_score": importance,
        "source_reliability": source_reliability,
        "source_reliability_score": source_reliability_score,
        "evidence_strength": evidence_strength,
        "evidence_strength_score": evidence_strength_score,
        "strategic_relevance": strategic_relevance,
        "strategic_relevance_score": strategic_relevance_score,
        "ranking_explanation": explanation,
    }
