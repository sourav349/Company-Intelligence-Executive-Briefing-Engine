from __future__ import annotations

import asyncio
import logging
import re
from typing import Any
from urllib.parse import quote_plus, urlparse

from sqlalchemy.orm import Session

from ..models import Company, Competitor, ContextReassessment, Source
from .crawler import (
    canonicalize_url,
    extract_domain,
    fetch_and_parse_source,
    normalize_url,
    search_public_web,
)
from .llm_router import llm_router

logger = logging.getLogger(__name__)


def _bing_news_rss(query: str) -> str:
    return f"https://www.bing.com/news/search?q={quote_plus(query)}&format=rss"


def _hn_search_api(query: str) -> str:
    return f"https://hn.algolia.com/api/v1/search_by_date?query={quote_plus(query)}&tags=story"


def _stackexchange_api(query: str, site: str = "stackoverflow") -> str:
    return f"https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=activity&q={quote_plus(query)}&site={site}"


def _pick_stackexchange_site(industry: str) -> str:
    low = industry.lower()
    if any(w in low for w in ("education", "university", "edtech", "study")):
        return "academia"
    if any(w in low for w in ("fintech", "payment", "finance", "bank")):
        return "money"
    if any(w in low for w in ("developer", "software", "saas", "analytics", "ai")):
        return "stackoverflow"
    return "workplace"


_BLOCKED_OR_NOISE_DOMAINS = {
    "reddit.com", "news.google.com", "google.com", "bing.com", "duckduckgo.com",
    "linkedin.com", "facebook.com", "instagram.com", "twitter.com", "x.com",
    "f6s.com", "crunchbase.com", "pitchbook.com", "tracxn.com", "zoominfo.com",
    "g2.com", "capterra.com", "trustpilot.com", "quora.com", "glassdoor.com",
    "indeed.com", "alternativeto.net", "softwaresuggest.com", "getapp.com",
    "softwareadvice.com", "wikipedia.org", "youtube.com",
}


def _is_noisy_domain(dom: str) -> bool:
    return any(dom == b or dom.endswith("." + b) for b in _BLOCKED_OR_NOISE_DOMAINS)


def _extract_profile_terms(company: Company) -> dict[str, Any]:
    research = company.initial_research_json or {}
    profile = company.profile_json or {}
    keywords = list(dict.fromkeys(
        (research.get("problem_space_keywords") or [])
        + (profile.get("priority_keywords") or [])
    ))
    industry = company.industry or research.get("industry") or "Technology"
    products = profile.get("primary_business_lines") or research.get("products_services") or []
    segments = profile.get("highest_value_segments") or research.get("customer_segments") or []
    problems = profile.get("customer_problems") or []
    competitors_mentioned = profile.get("named_competitors") or []
    growth_priorities = profile.get("growth_priorities") or []
    market_changes = profile.get("market_changes") or []
    geography = profile.get("geography") or research.get("geography") or ""

    return {
        "name": company.name,
        "domain": company.domain,
        "industry": industry,
        "summary": company.summary or research.get("summary") or "",
        "products": products,
        "segments": segments,
        "problems": problems,
        "competitors_mentioned": competitors_mentioned,
        "growth_priorities": growth_priorities,
        "market_changes": market_changes,
        "geography": geography,
        "keywords": keywords[:14],
    }


async def discover_competitors_and_sources(
    db: Session,
    company: Company,
    target_approved_min: int = 20,
) -> dict[str, Any]:
    """Dynamically discover 5-10 competitors and build a >=20-source Signal Stack across all categories."""
    ctx = _extract_profile_terms(company)
    company_domain = company.domain

    # 1. Dynamic web discovery for competitors & customer discussions
    ind_short = ctx["industry"].split("&")[0].strip()
    kw_pair = " ".join(ctx["keywords"][:2]) if ctx["keywords"] else company.name
    comp_queries = [
        f'{company.name} alternatives competitors',
        f'{ind_short} top platforms {kw_pair}',
    ]
    cust_queries = [
        f'{ind_short} customer complaints challenges {kw_pair}',
        f'{company.name} reviews student OR user experience',
    ]
    market_queries = [
        f'{ind_short} regulation policy update {ctx["geography"]}',
    ]

    comp_search_hits, cust_search_hits, mkt_search_hits = await asyncio.gather(
        asyncio.to_thread(search_public_web, comp_queries[0], 8),
        asyncio.to_thread(search_public_web, cust_queries[0], 8),
        asyncio.to_thread(search_public_web, market_queries[0], 6),
    )
    comp_search_hits2 = await asyncio.to_thread(search_public_web, comp_queries[1], 8)
    all_comp_hits = comp_search_hits + comp_search_hits2

    # 2. Ask LLM to identify 6-8 real competitors/substitutes + tailored customer/market/competitor queries & URLs
    system_prompt = (
        "You are a strategic competitive intelligence architect. Based on the company profile and live web search "
        "results provided, identify 6 to 8 real competitors or substitutes (never invent fake companies; prefer real "
        "domains seen in the search results or well-known real entities in that exact market). Also design specific "
        "customer problem search topics and market/regulatory intelligence topics tailored to THIS company.\n"
        "Return strict JSON:\n"
        "{\n"
        '  "competitors": [\n'
        '    {"name": "...", "website_url": "https://...", "competitor_type": "direct|substitute|emerging", '
        '"why_it_matters": "specific reason tied to company positioning", "monitoring_focus": "pricing, launches, reviews"}\n'
        "  ],\n"
        '  "customer_problem_queries": [\n'
        '    {"topic": "short label", "query": "search query focusing on customer pain/unmet needs", "reason": "why monitor this"}\n'
        "  ],\n"
        '  "market_queries": [\n'
        '    {"topic": "short label", "query": "regulatory/policy/industry shift query", "reason": "why monitor this"}\n'
        "  ]\n"
        "}"
    )

    search_digest = "\n".join(
        f"- {h['title']} | {h['url']} | {h['snippet'][:180]}" for h in all_comp_hits[:12]
    )
    user_prompt = (
        f"Company Profile:\n{ctx}\n\n"
        f"Live Competitor Search Results:\n{search_digest or 'No search results available; infer real category alternatives carefully.'}\n\n"
        f"Live Customer Search Results:\n" + "\n".join(f"- {h['title']} | {h['url']}" for h in cust_search_hits[:6])
    )

    llm_plan, mode = await llm_router.complete_json(system_prompt, user_prompt)

    competitors_spec: list[dict[str, str]] = []
    customer_queries_spec: list[dict[str, str]] = []
    market_queries_spec: list[dict[str, str]] = []

    if isinstance(llm_plan, dict):
        competitors_spec = llm_plan.get("competitors") or []
        customer_queries_spec = llm_plan.get("customer_problem_queries") or []
        market_queries_spec = llm_plan.get("market_queries") or []

    # Fallback / supplement from live search hits if LLM returned < 5 competitors or is unavailable
    if len(competitors_spec) < 5:
        competitors_spec = _derive_competitors_from_search(
            company=company,
            ctx=ctx,
            existing=competitors_spec,
            search_hits=all_comp_hits,
        )

    if not customer_queries_spec:
        kws = ctx["keywords"][:4] or [ctx["industry"]]
        customer_queries_spec = [
            {
                "topic": f"Customer pain points: {' '.join(kws[:2])}",
                "query": f"{' '.join(kws[:3])} complaints OR problems OR frustrated",
                "reason": f"Tracks real customer language, recurring frustrations, and unmet needs in {ctx['industry']}.",
            },
            {
                "topic": f"Alternatives & switching intent around {company.name}",
                "query": f"{company.name} alternative OR vs OR review",
                "reason": "Captures why buyers compare alternatives and where switching friction occurs.",
            },
            {
                "topic": f"Buyer questions & expectations in {ctx['industry']}",
                "query": f"best {' '.join(kws[:2])} recommendation reddit",
                "reason": "Monitors community buying criteria and emerging user expectations.",
            },
        ]

    if not market_queries_spec:
        ind_short = ctx["industry"].split("&")[0].strip()
        market_queries_spec = [
            {
                "topic": f"{ind_short} regulatory & policy shifts",
                "query": f"{ind_short} regulation policy compliance changes",
                "reason": f"Detects regulatory or compliance shifts that materially impact {company.name}'s market.",
            },
            {
                "topic": f"{ind_short} funding, M&A & consolidation",
                "query": f"{ind_short} acquisition partnership funding expansion",
                "reason": "Tracks competitive consolidation and ecosystem partnerships affecting market structure.",
            },
            {
                "topic": f"{ind_short} AI & technology disruption",
                "query": f"{ind_short} AI automation market trend 2026",
                "reason": "Monitors technology shifts creating new product opportunities or substitute threats.",
            },
        ]

    # 3. Persist Competitors (5-10 profiles, deduplicated by domain/name)
    existing_comps = db.query(Competitor).filter(Competitor.company_id == company.id).all()
    existing_comp_names = {c.name.lower() for c in existing_comps}
    created_comps: list[Competitor] = list(existing_comps)

    for spec in competitors_spec[:10]:
        cname = (spec.get("name") or "").strip()
        curl = (spec.get("website_url") or "").strip()
        if not cname or cname.lower() in existing_comp_names:
            continue
        if curl and extract_domain(curl) == company_domain:
            continue
        comp = Competitor(
            company_id=company.id,
            name=cname[:180],
            website_url=normalize_url(curl) if curl else "",
            competitor_type=spec.get("competitor_type", "direct") if spec.get("competitor_type") in {"direct", "substitute", "emerging"} else "direct",
            why_it_matters=spec.get("why_it_matters") or f"Competes for {company.name}'s target customer budget and problem space.",
            monitoring_focus=spec.get("monitoring_focus") or "Product launches, pricing changes, positioning, customer reviews",
            discovered_from=mode if mode != "deterministic_fallback" else "live_web_search",
        )
        db.add(comp)
        db.flush()
        created_comps.append(comp)
        existing_comp_names.add(cname.lower())

    # 4. Build Sources across Customers, Competitors, Market (with >=20 approved + extra discovered!)
    candidate_sources: list[dict[str, Any]] = []

    # 4A. Company's own discovered feeds / blog (useful baseline & market comparison)
    for feed_url in (company.initial_research_json or {}).get("discovered_feeds", [])[:2]:
        candidate_sources.append({
            "category": "market",
            "name": f"{company.name} Official Feed",
            "url": feed_url,
            "source_type": "rss",
            "reason_for_inclusion": f"Baseline official announcements feed from {company.name} for positioning diffing.",
            "specificity": 88, "recency": 85, "credibility": 95, "tier": "primary_official",
            "approval": "approved",
        })

    # 4B. Customer Sources (Bing News customer problem feeds, StackExchange Q&A API, HN API, Discovered threads)
    kw_primary = " ".join(ctx["keywords"][:2]) if ctx["keywords"] else company.name
    se_site = _stackexchange_api(kw_primary, _pick_stackexchange_site(ctx["industry"]))
    candidate_sources.append({
        "category": "customers",
        "name": f"StackExchange Community Q&A ({_pick_stackexchange_site(ctx['industry'])}): {kw_primary}",
        "url": se_site,
        "source_type": "forum_search",
        "reason_for_inclusion": f"Captures real user/buyer questions and unmet needs around {kw_primary} in {_pick_stackexchange_site(ctx['industry'])}.",
        "specificity": 88, "recency": 90, "credibility": 82, "tier": "community_ugc",
        "approval": "approved",
    })

    for cq in customer_queries_spec[:4]:
        q = cq["query"]
        candidate_sources.append({
            "category": "customers",
            "name": f"Customer Pain & Sentiment Feed: {cq['topic'][:80]}",
            "url": _bing_news_rss(q),
            "source_type": "rss",
            "reason_for_inclusion": cq["reason"],
            "specificity": 88, "recency": 92, "credibility": 80, "tier": "reputable_media",
            "approval": "approved",
        })

    # Add real crawlable community/article URLs returned by live search (skipping robots-disallowed aggregators)
    for hit in cust_search_hits[:6]:
        dom = extract_domain(hit["url"])
        if dom == company_domain or _is_noisy_domain(dom):
            continue
        candidate_sources.append({
            "category": "customers",
            "name": f"Customer Discourse ({dom}): {hit['title'][:75]}",
            "url": hit["url"],
            "source_type": "forum_search",
            "reason_for_inclusion": f"Public discussion/guide addressing user problems relevant to {company.name}.",
            "specificity": 85, "recency": 80, "credibility": 78, "tier": "community_ugc",
            "approval": "approved",
        })

    # Hacker News practitioner discussions
    candidate_sources.append({
        "category": "customers",
        "name": f"Hacker News Discussions: {kw_primary}",
        "url": _hn_search_api(kw_primary),
        "source_type": "forum_search",
        "reason_for_inclusion": f"Captures candid practitioner & buyer pain points around {kw_primary} on Hacker News.",
        "specificity": 82, "recency": 90, "credibility": 78, "tier": "community_ugc",
        "approval": "approved",
    })

    # 4C. Competitor Sources (Competitor official websites + Bing News competitor feeds + HN/community discussions)
    for idx, comp in enumerate(created_comps[:8]):
        if comp.website_url:
            candidate_sources.append({
                "category": "competitors",
                "competitor_id": comp.id,
                "name": f"{comp.name} — Official Website & Positioning",
                "url": comp.website_url,
                "source_type": "competitor_site",
                "reason_for_inclusion": f"Direct monitoring of {comp.name}'s positioning, pricing, and product messaging. {comp.why_it_matters}",
                "specificity": 94, "recency": 82, "credibility": 94, "tier": "primary_official",
                "approval": "approved",
            })
        # Bing News RSS tracking this specific competitor's launches, pricing, partnerships
        candidate_sources.append({
            "category": "competitors",
            "competitor_id": comp.id,
            "name": f"{comp.name} — Launches, Pricing & News Feed",
            "url": _bing_news_rss(f'"{comp.name}" launch OR pricing OR partnership OR funding OR review'),
            "source_type": "rss",
            "reason_for_inclusion": f"Tracks {comp.name}'s external announcements, pricing updates, and expansion signals.",
            "specificity": 89, "recency": 92, "credibility": 82, "tier": "reputable_media",
            "approval": "approved",
        })
        if idx < 3:
            candidate_sources.append({
                "category": "competitors",
                "competitor_id": comp.id,
                "name": f"{comp.name} — Practitioner / Tech Discussion (HN)",
                "url": _hn_search_api(comp.name),
                "source_type": "forum_search",
                "reason_for_inclusion": f"Captures unfiltered user reviews, comparisons, and switching discussions for {comp.name}.",
                "specificity": 84, "recency": 86, "credibility": 76, "tier": "community_ugc",
                "approval": "approved" if idx < 2 else "discovered",
            })

    # 4D. Market & Regulatory Sources
    for mq in market_queries_spec[:4]:
        candidate_sources.append({
            "category": "market",
            "name": f"Market Intel (News RSS): {mq['topic'][:80]}",
            "url": _bing_news_rss(mq["query"]),
            "source_type": "rss",
            "reason_for_inclusion": mq["reason"],
            "specificity": 86, "recency": 94, "credibility": 84, "tier": "reputable_media",
            "approval": "approved",
        })
        candidate_sources.append({
            "category": "market",
            "name": f"Market Intel (HN Industry Watch): {mq['topic'][:70]}",
            "url": _hn_search_api(mq["topic"]),
            "source_type": "forum_search",
            "reason_for_inclusion": f"{mq['reason']} Practitioner & technology shift lens.",
            "specificity": 80, "recency": 88, "credibility": 78, "tier": "community_ugc",
            "approval": "approved",
        })

    for hit in mkt_search_hits[:5]:
        dom = extract_domain(hit["url"])
        if dom == company_domain or _is_noisy_domain(dom):
            continue
        candidate_sources.append({
            "category": "market",
            "name": f"Market/Policy Source ({dom}): {hit['title'][:70]}",
            "url": hit["url"],
            "source_type": "regulatory",
            "reason_for_inclusion": f"Discovered regulatory/industry source relevant to {ctx['industry']}.",
            "specificity": 84, "recency": 80, "credibility": 85, "tier": "reputable_media",
            "approval": "approved" if len([s for s in candidate_sources if s["approval"] == "approved"]) < target_approved_min else "discovered",
        })

    # 5. Deduplicate & Save Sources
    existing_sources = db.query(Source).filter(Source.company_id == company.id).all()
    existing_canon = {s.canonical_url for s in existing_sources}
    added_approved = sum(1 for s in existing_sources if s.approval_status == "approved")
    added_total = 0

    for spec in candidate_sources:
        norm_url = normalize_url(spec["url"])
        canon = canonicalize_url(norm_url)
        if canon in existing_canon:
            continue
        approval = spec["approval"]
        if approval == "discovered" and added_approved < target_approved_min:
            approval = "approved"

        src = Source(
            company_id=company.id,
            competitor_id=spec.get("competitor_id"),
            category=spec["category"],
            name=spec["name"][:250],
            url=norm_url,
            canonical_url=canon,
            source_type=spec["source_type"],
            reason_for_inclusion=spec["reason_for_inclusion"],
            specificity_score=float(spec["specificity"]),
            recency_score=float(spec["recency"]),
            credibility_score=float(spec["credibility"]),
            credibility_tier=spec["tier"],
            approval_status=approval,
            health_status="unchecked",
        )
        db.add(src)
        existing_canon.add(canon)
        added_total += 1
        if approval == "approved":
            added_approved += 1

    db.commit()

    return {
        "competitors_count": len(created_comps),
        "sources_added": added_total,
        "approved_sources_total": added_approved,
        "generation_mode": mode,
    }


def _derive_competitors_from_search(
    company: Company,
    ctx: dict[str, Any],
    existing: list[dict[str, str]],
    search_hits: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Derive real competitor candidates from live search hits & user-named competitors without hardcoding."""
    results = list(existing)
    seen_names = {c.get("name", "").lower() for c in results}
    seen_domains = {extract_domain(c["website_url"]) for c in results if c.get("website_url")}
    seen_domains.add(company.domain)

    # First honor any competitors the founder named in the interview (dynamically resolve their official website)
    for named in ctx.get("competitors_mentioned", []):
        clean = named.strip()
        if clean and clean.lower() not in seen_names:
            resolved_url = ""
            hits = search_public_web(f"{clean} official website", 3)
            for h in hits:
                u = h.get("url", "")
                if not u:
                    continue
                d = extract_domain(u)
                if d and not _is_noisy_domain(d) and d != company.domain:
                    p = urlparse(normalize_url(u))
                    resolved_url = f"{p.scheme}://{p.netloc}"
                    break
            results.append({
                "name": clean,
                "website_url": resolved_url,
                "competitor_type": "direct",
                "why_it_matters": f"Explicitly identified by {company.name} leadership as a primary competitor/alternative.",
                "monitoring_focus": "Pricing, product launches, market expansion, customer sentiment",
            })
            seen_names.add(clean.lower())
            if resolved_url:
                seen_domains.add(extract_domain(resolved_url))

    # Aggregator domains to skip as direct competitor sites (though we still inspect titles)
    aggregator_domains = {
        "g2.com", "capterra.com", "trustpilot.com", "reddit.com", "quora.com", "linkedin.com",
        "youtube.com", "wikipedia.org", "medium.com", "forbes.com", "techcrunch.com",
        "crunchbase.com", "glassdoor.com", "indeed.com", "alternativeto.net", "producthunt.com",
        "getapp.com", "softwareadvice.com", "tracxn.com", "pitchbook.com",
    }

    for hit in search_hits:
        url = hit.get("url", "")
        if not url:
            continue
        dom = extract_domain(url)
        if not dom or dom in seen_domains or _is_noisy_domain(dom):
            continue
        if any(dom == agg or dom.endswith("." + agg) for agg in aggregator_domains):
            continue
        brand = dom.split(".")[0].replace("-", " ").title()
        if len(brand) < 2 or brand.lower() in seen_names or brand.lower() == company.name.lower():
            continue
        parsed = urlparse(normalize_url(url))
        root_site = f"{parsed.scheme}://{parsed.netloc}"
        results.append({
            "name": brand,
            "website_url": root_site,
            "competitor_type": "direct",
            "why_it_matters": f"Appears in live search for {company.name} alternatives/category ({hit['title'][:90]}).",
            "monitoring_focus": "Product positioning, pricing, customer acquisition messaging",
        })
        seen_names.add(brand.lower())
        seen_domains.add(dom)
        if len(results) >= 8:
            break

    # Extract capitalized competitor-like names from snippets if we still need >= 5
    if len(results) < 5:
        stop_caps = {"The", "This", "That", "Best", "Top", "Alternative", "Alternatives", "Review", "Reviews", "Compare", "Free", "Online", "Global", "India", "United", "States", company.name}
        for hit in search_hits:
            for cand in re.findall(r"\b([A-Z][a-zA-Z0-9]{2,18}(?:\s+[A-Z][a-zA-Z0-9]{2,15})?)\b", f"{hit['title']} {hit['snippet']}"):
                if cand in stop_caps or cand.lower() in seen_names:
                    continue
                results.append({
                    "name": cand,
                    "website_url": "",
                    "competitor_type": "substitute",
                    "why_it_matters": f"Mentioned alongside {company.name} in category comparison search results.",
                    "monitoring_focus": "Category mentions, feature comparison, pricing shifts",
                })
                seen_names.add(cand.lower())
                if len(results) >= 6:
                    break
            if len(results) >= 6:
                break

    return results


async def reassess_signal_stack_on_context_change(
    db: Session,
    company: Company,
    old_context: dict[str, Any],
    new_context: dict[str, Any],
    reason: str = "Company context updated",
) -> ContextReassessment:
    """Re-evaluate existing sources against updated context, mark stale ones, recommend new ones, and log diff."""
    sources = db.query(Source).filter(Source.company_id == company.id, Source.category != "internal").all()
    new_blob = str(new_context).lower()
    new_tokens = set(re.findall(r"[a-z]{4,}", new_blob))
    old_tokens = set(re.findall(r"[a-z]{4,}", str(old_context).lower()))
    added_tokens = new_tokens - old_tokens

    deprecated_sources: list[dict[str, Any]] = []
    reprioritized_sources: list[dict[str, Any]] = []

    for src in sources:
        src_tokens = set(re.findall(r"[a-z]{4,}", f"{src.name} {src.reason_for_inclusion}".lower()))
        overlap_new = len(src_tokens & new_tokens)
        overlap_added = len(src_tokens & added_tokens)

        if src.health_status == "dead" or (overlap_new <= 1 and src.specificity_score < 85):
            src.relevance_status = "declining"
            src.specificity_score = max(35.0, round(src.specificity_score - 20.0, 1))
            deprecated_sources.append({
                "source_id": src.id,
                "name": src.name,
                "url": src.url,
                "reason": "Low overlap with updated strategic priorities/context or degraded health.",
            })
        elif overlap_added > 0:
            src.relevance_status = "relevant"
            old_spec = src.specificity_score
            src.specificity_score = min(98.0, round(src.specificity_score + 6.0, 1))
            reprioritized_sources.append({
                "source_id": src.id,
                "name": src.name,
                "old_specificity": old_spec,
                "new_specificity": src.specificity_score,
                "reason": "Boosted because source aligns with newly added business context terms.",
            })

    # Discover new recommendations aligned with updated context
    focus_terms = list(added_tokens)[:5] or (new_context.get("growth_priorities") or [company.industry])[:2]
    query = f"{company.name} {' '.join(str(x) for x in focus_terms[:3])}"
    new_hits = await asyncio.to_thread(search_public_web, query, 5)
    new_recommendations: list[dict[str, Any]] = []

    existing_canon = {s.canonical_url for s in sources}
    # Always add a targeted Bing News RSS for the shifted strategic focus
    pivot_rss = _bing_news_rss(query)
    if canonicalize_url(pivot_rss) not in existing_canon:
        new_src = Source(
            company_id=company.id,
            category="market",
            name=f"Pivot Watch RSS: {' '.join(str(x) for x in focus_terms[:3])[:70]}",
            url=pivot_rss,
            canonical_url=canonicalize_url(pivot_rss),
            source_type="rss",
            reason_for_inclusion=f"Added automatically after context change ({reason}) to track new strategic focus.",
            specificity_score=92.0,
            recency_score=94.0,
            credibility_score=84.0,
            credibility_tier="reputable_media",
            approval_status="discovered",
            health_status="unchecked",
        )
        db.add(new_src)
        existing_canon.add(new_src.canonical_url)
        new_recommendations.append({"name": new_src.name, "url": new_src.url, "category": "market", "reason": new_src.reason_for_inclusion})

    for hit in new_hits[:3]:
        canon = canonicalize_url(hit["url"])
        if canon in existing_canon or extract_domain(hit["url"]) == company.domain:
            continue
        new_src = Source(
            company_id=company.id,
            category="customers" if "reddit" in canon or "forum" in canon else "market",
            name=f"Context-Recommended: {hit['title'][:80]}",
            url=normalize_url(hit["url"]),
            canonical_url=canon,
            source_type="webpage",
            reason_for_inclusion=f"Recommended following context update: {reason}.",
            specificity_score=87.0,
            recency_score=82.0,
            credibility_score=78.0,
            credibility_tier="reputable_media",
            approval_status="discovered",
            health_status="unchecked",
        )
        db.add(new_src)
        existing_canon.add(canon)
        new_recommendations.append({"name": new_src.name, "url": new_src.url, "category": new_src.category, "reason": new_src.reason_for_inclusion})

    explanation = (
        f"### Signal Stack Reassessment (Context v{company.context_version})\n"
        f"- **Trigger:** {reason}\n"
        f"- **New/Shifted Focus Terms:** {', '.join(sorted(added_tokens)[:10]) or 'Profile refinements'}\n"
        f"- **Sources Flagged as Declining/Stale:** {len(deprecated_sources)}\n"
        f"- **Sources Reprioritized Upward:** {len(reprioritized_sources)}\n"
        f"- **New Sources Discovered for Approval:** {len(new_recommendations)}\n"
    )

    company.last_context_change_summary = explanation
    record = ContextReassessment(
        company_id=company.id,
        triggered_by=reason,
        old_context_summary=str(old_context)[:1500],
        new_context_summary=str(new_context)[:1500],
        deprecated_sources_json=deprecated_sources,
        reprioritized_sources_json=reprioritized_sources,
        new_recommendations_json=new_recommendations,
        explanation_markdown=explanation,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record
