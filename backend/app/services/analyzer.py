from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..models import Company, CrawlSnapshot, IntelligenceSignal, Source
from .crawler import (
    CrawledItem,
    canonicalize_url,
    compute_hash,
    fetch_and_parse_source,
    jaccard_similarity,
    normalize_title_tokens,
)
from .llm_router import llm_router
from .ranker import score_and_explain_signal

logger = logging.getLogger(__name__)


async def monitor_and_analyze_company_sources(
    db: Session,
    company: Company,
    source_ids: list[int] | None = None,
    max_sources: int = 30,
) -> dict[str, Any]:
    """Crawl approved sources, deduplicate items, record snapshots, and create analyzed IntelligenceSignals."""
    query = db.query(Source).filter(
        Source.company_id == company.id,
        Source.approval_status == "approved",
        Source.category != "internal",
    )
    if source_ids:
        query = query.filter(Source.id.in_(source_ids))
    sources = query.order_by(Source.specificity_score.desc()).limit(max_sources).all()

    existing_signals = db.query(IntelligenceSignal).filter(IntelligenceSignal.company_id == company.id).all()
    existing_dedup_keys = {s.dedup_key for s in existing_signals if s.dedup_key}
    existing_title_sets = [(s.id, normalize_title_tokens(s.title)) for s in existing_signals if not s.is_duplicate]

    crawled_count = 0
    healthy_count = 0
    failed_count = 0
    new_signals_created = 0
    duplicates_skipped = 0

    for src in sources:
        crawled_count += 1
        outcome = await fetch_and_parse_source(src.url, source_type=src.source_type, max_items=6)
        now = datetime.now(timezone.utc)
        src.last_checked_at = now
        src.last_http_status = outcome.http_status
        src.robots_allowed = outcome.robots_allowed

        if not outcome.robots_allowed:
            src.health_status = "robots_blocked"
            src.consecutive_failures += 1
            failed_count += 1
            db.add(CrawlSnapshot(
                source_id=src.id,
                company_id=company.id,
                url=src.url,
                http_status=outcome.http_status,
                error_message=outcome.error_message,
            ))
            continue

        if not outcome.ok:
            src.consecutive_failures += 1
            src.health_status = "dead" if (outcome.http_status in {404, 410} or src.consecutive_failures >= 3) else "degraded"
            failed_count += 1
            db.add(CrawlSnapshot(
                source_id=src.id,
                company_id=company.id,
                url=src.url,
                http_status=outcome.http_status,
                error_message=outcome.error_message,
            ))
            continue

        healthy_count += 1
        src.health_status = "healthy"
        src.consecutive_failures = 0
        changed = outcome.content_hash != src.last_content_hash
        if changed:
            src.last_changed_at = now
            src.last_content_hash = outcome.content_hash

        # Record any autodiscovered RSS feeds as candidate sources
        for feed_url in outcome.discovered_feeds[:2]:
            canon_feed = canonicalize_url(feed_url)
            exists = db.query(Source).filter(Source.company_id == company.id, Source.canonical_url == canon_feed).first()
            if not exists:
                db.add(Source(
                    company_id=company.id,
                    competitor_id=src.competitor_id,
                    category=src.category,
                    name=f"Auto-discovered Feed ({src.name[:60]})",
                    url=feed_url,
                    canonical_url=canon_feed,
                    source_type="rss",
                    reason_for_inclusion=f"RSS/Atom feed discovered while crawling approved source {src.name}.",
                    specificity_score=src.specificity_score,
                    recency_score=92.0,
                    credibility_score=src.credibility_score,
                    credibility_tier=src.credibility_tier,
                    approval_status="discovered",
                ))

        # Filter new vs duplicate items
        fresh_items: list[CrawledItem] = []
        src_dups = 0
        for item in outcome.items:
            item_canon = canonicalize_url(item.url)
            dedup_key = compute_hash(f"{item_canon}::{item.title.lower().strip()}")[:32]
            if dedup_key in existing_dedup_keys:
                src_dups += 1
                duplicates_skipped += 1
                continue

            # Near-duplicate title check across existing signals
            cand_tokens = normalize_title_tokens(item.title)
            is_near_dup = any(jaccard_similarity(cand_tokens, tset) >= 0.72 for _, tset in existing_title_sets)
            if is_near_dup:
                src_dups += 1
                duplicates_skipped += 1
                continue

            fresh_items.append(item)
            existing_dedup_keys.add(dedup_key)
            existing_title_sets.append((0, cand_tokens))

        # Analyze fresh items (max 3 highest-signal items per source per crawl to keep feed sharp & relevant)
        analyzed = await _analyze_items_batch(company, src, fresh_items[:3])
        for item, analysis in zip(fresh_items[:3], analyzed):
            item_canon = canonicalize_url(item.url)
            dedup_key = compute_hash(f"{item_canon}::{item.title.lower().strip()}")[:32]
            verification_status = analysis.get("verification_status", "verified")
            if verification_status not in {"verified", "partially_verified", "unverified"}:
                verification_status = "verified"

            sentiment_type = analysis.get("sentiment_or_type", "neutral")
            if sentiment_type not in {"opportunity", "threat", "neutral"}:
                sentiment_type = "neutral"

            urgency = analysis.get("urgency", "medium")
            if urgency not in {"critical", "high", "medium", "low"}:
                urgency = "medium"

            verified_summary = analysis.get("verified_event_summary") or item.title
            evidence_snippet = analysis.get("evidence_snippet") or item.snippet or item.title

            scores = score_and_explain_signal(
                company=company,
                source=src,
                category=src.category,
                title=item.title,
                verified_summary=verified_summary,
                evidence_snippet=evidence_snippet,
                published_at=item.published_at,
                source_url=item.url,
                verification_status=verification_status,
                urgency=urgency,
                sentiment_or_type=sentiment_type,
                existing_signals_count=len(existing_signals) + new_signals_created,
            )

            sig = IntelligenceSignal(
                company_id=company.id,
                source_id=src.id,
                competitor_id=src.competitor_id,
                category=src.category,
                title=item.title[:480],
                source_name=item.source_label or src.name,
                source_url=item.url,
                published_at=item.published_at or now.strftime("%Y-%m-%d"),
                content_hash=compute_hash(item.full_text),
                dedup_key=dedup_key,
                verified_event_summary=verified_summary,
                evidence_snippet=evidence_snippet[:600],
                verification_status=verification_status,
                verification_notes=analysis.get("verification_notes", f"Directly crawled from {src.url} (HTTP {outcome.http_status})."),
                strategic_interpretation=analysis.get("strategic_interpretation", ""),
                why_it_matters=analysis.get("why_it_matters", ""),
                affected_business_area=analysis.get("affected_business_area", "Strategy"),
                sentiment_or_type=sentiment_type,
                urgency=urgency,
                recommended_action=analysis.get("recommended_action", ""),
                **scores,
            )
            db.add(sig)
            new_signals_created += 1

        db.add(CrawlSnapshot(
            source_id=src.id,
            company_id=company.id,
            url=src.url,
            http_status=outcome.http_status,
            content_hash=outcome.content_hash,
            raw_title=outcome.title,
            extracted_text_preview=outcome.text_preview[:500],
            items_found=len(outcome.items),
            new_items_count=min(len(fresh_items), 3),
            duplicates_skipped=src_dups,
            changed=changed,
        ))

    if new_signals_created > 0 and company.status != "active":
        company.status = "active"
    db.commit()

    return {
        "sources_checked": crawled_count,
        "healthy_sources": healthy_count,
        "failed_sources": failed_count,
        "new_signals_created": new_signals_created,
        "duplicates_skipped": duplicates_skipped,
    }


async def _analyze_items_batch(
    company: Company,
    source: Source,
    items: list[CrawledItem],
) -> list[dict[str, Any]]:
    if not items:
        return []

    profile = company.profile_json or {}
    system_prompt = (
        "You are an Intelligence Analysis Engine. For each crawled item below, produce a structured assessment.\n"
        "CRITICAL RULE: Strictly separate VERIFIED FACTS (what the source explicitly states, with verbatim evidence) "
        "from STRATEGIC INTERPRETATION (what it implies for the company). Never treat speculation as verified fact.\n"
        "Return strict JSON: {\"analyses\": [{\n"
        '  "verified_event_summary": "1-2 factual sentences of what happened according to the snippet",\n'
        '  "evidence_snippet": "verbatim excerpt from the crawled text",\n'
        '  "verification_status": "verified|partially_verified|unverified",\n'
        '  "verification_notes": "why verified or what needs corroboration",\n'
        '  "strategic_interpretation": "what this means strategically for the company",\n'
        '  "why_it_matters": "concrete business link to company priorities/customers",\n'
        '  "affected_business_area": "Product|Pricing|Marketing|Sales|Compliance|Customer Experience|Strategy",\n'
        '  "sentiment_or_type": "opportunity|threat|neutral",\n'
        '  "urgency": "critical|high|medium|low",\n'
        '  "recommended_action": "specific next step for the team"\n'
        "}]}"
    )

    items_text = "\n\n".join(
        f"Item {idx + 1}:\nTitle: {it.title}\nPublished: {it.published_at}\nURL: {it.url}\nText: {it.full_text[:900]}"
        for idx, it in enumerate(items)
    )
    user_prompt = (
        f"Company: {company.name} ({company.industry})\n"
        f"Priorities: {profile.get('growth_priorities', [])}\n"
        f"Differentiation: {profile.get('differentiation', '')}\n"
        f"Source Category: {source.category} | Source Name: {source.name} | Tier: {source.credibility_tier}\n\n"
        f"=== CRAWLED ITEMS ===\n{items_text}"
    )

    llm_data, _ = await llm_router.complete_json(system_prompt, user_prompt)
    if isinstance(llm_data, dict) and isinstance(llm_data.get("analyses"), list) and len(llm_data["analyses"]) == len(items):
        return llm_data["analyses"]

    # Deterministic structured analysis grounded strictly in crawled evidence
    return [_deterministic_item_analysis(company, source, it) for it in items]


def _deterministic_item_analysis(company: Company, source: Source, item: CrawledItem) -> dict[str, Any]:
    blob = f"{item.title} {item.snippet}".lower()

    # Classify opportunity vs threat vs neutral
    threat_terms = ("lawsuit", "ban", "restrict", "cap ", "complaint", "scam", "delay", "price cut", "free ", "launch", "funding", "raises", "acquire", "drop", "decline", "penalty", "rejection", "frustrated", "broken")
    opp_terms = ("demand", "growth", "partnership", "award", "unmet", "looking for", "alternative", "expansion", "new market", "record", "surge", "scholarship", "grant", "feature request")

    threat_hits = sum(1 for t in threat_terms if t in blob)
    opp_hits = sum(1 for o in opp_terms if o in blob)
    if source.category == "competitors" and any(w in blob for w in ("launch", "pricing", "raises", "funding", "feature", "partner")):
        sentiment_type = "threat"
    elif threat_hits > opp_hits:
        sentiment_type = "threat"
    elif opp_hits > 0:
        sentiment_type = "opportunity"
    else:
        sentiment_type = "neutral"

    # Urgency heuristic
    if any(w in blob for w in ("immediate", "ban", "urgent", "major", "critical", "effective immediately", "pricing change")):
        urgency = "high"
    elif source.category in {"competitors", "market"} and sentiment_type != "neutral":
        urgency = "medium"
    else:
        urgency = "low"

    # Affected area
    if any(w in blob for w in ("price", "pricing", "fee", "cost", "discount")):
        area = "Pricing & Packaging"
    elif any(w in blob for w in ("visa", "policy", "regulat", "compliance", "law", "government")):
        area = "Compliance & Market Access"
    elif any(w in blob for w in ("complaint", "support", "review", "delay", "experience")):
        area = "Customer Experience"
    elif any(w in blob for w in ("feature", "ai", "launch", "product", "platform")):
        area = "Product & Roadmap"
    else:
        area = "Competitive Strategy"

    # Verification status strictly tied to source tier & evidence
    if source.credibility_tier in {"primary_official", "internal_doc"}:
        ver_status = "verified"
        ver_note = f"Observed directly on primary source ({source.url})."
    elif source.credibility_tier == "reputable_media" and item.published_at:
        ver_status = "verified"
        ver_note = f"Published item retrieved with timestamp ({item.published_at}) from {source.name}."
    else:
        ver_status = "partially_verified"
        ver_note = f"Single community/index mention retrieved from {source.name}; corroborate if acting on major spend."

    cat_interp = {
        "customers": f"Customer discussion signal reveals live user expectations or friction around {company.industry} workflows.",
        "competitors": f"Competitive movement by a tracked player in {company.name}'s category may shift buyer benchmarks or win rates.",
        "market": f"External macro/regulatory development could alter demand, compliance, or partner dynamics for {company.name}.",
    }.get(source.category, "Signal captured for strategic awareness.")

    action_map = {
        "customers": f"Review verbatim user phrasing and test messaging or product fixes addressing this pain point.",
        "competitors": f"Update {company.name}'s competitive battlecard and verify whether positioning/pricing response is warranted.",
        "market": f"Assess exposure in {area} and brief relevant functional lead if policy impacts active segments.",
    }

    return {
        "verified_event_summary": f"{item.title}. Reported snippet: {item.snippet[:260]}",
        "evidence_snippet": item.snippet[:400] or item.title,
        "verification_status": ver_status,
        "verification_notes": ver_note,
        "strategic_interpretation": cat_interp,
        "why_it_matters": f"Directly affects {company.name}'s {area.lower()} within {company.industry}.",
        "affected_business_area": area,
        "sentiment_or_type": sentiment_type,
        "urgency": urgency,
        "recommended_action": action_map.get(source.category, "Monitor in next weekly review."),
    }
