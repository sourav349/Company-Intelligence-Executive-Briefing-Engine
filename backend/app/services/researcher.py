from __future__ import annotations

import asyncio
import logging
import re
from typing import Any
from urllib.parse import quote_plus, urlparse

from .crawler import (
    extract_domain,
    fetch_and_parse_source,
    normalize_url,
    search_public_web,
)
from .llm_router import llm_router

logger = logging.getLogger(__name__)

_SUBPAGE_HINTS = ("about", "product", "solution", "service", "pricing", "feature", "platform", "customer", "student", "universit", "faq", "company")


async def run_initial_research(company_name: str, website_url: str) -> dict[str, Any]:
    root_url = normalize_url(website_url)
    domain = extract_domain(root_url)

    # 1. Crawl homepage
    home = await fetch_and_parse_source(root_url, source_type="webpage", max_items=10)
    pages_crawled = [{
        "url": home.url,
        "http_status": home.http_status,
        "title": home.title,
        "ok": home.ok,
        "error": home.error_message,
    }]

    collected_corpus: list[dict[str, str]] = []
    if home.ok and home.full_text:
        collected_corpus.append({
            "url": home.url,
            "title": home.title,
            "text": home.full_text[:4500],
        })

    # 2. Pick up to 3 high-value internal subpages on the same domain
    candidate_subpages: list[str] = []
    for link in home.discovered_links:
        if extract_domain(link) != domain:
            continue
        path = urlparse(link).path.lower()
        if any(hint in path for hint in _SUBPAGE_HINTS) and link not in candidate_subpages and link != home.url:
            candidate_subpages.append(link)
        if len(candidate_subpages) >= 3:
            break

    for sub_url in candidate_subpages:
        sub = await fetch_and_parse_source(sub_url, source_type="webpage", max_items=5)
        pages_crawled.append({
            "url": sub.url,
            "http_status": sub.http_status,
            "title": sub.title,
            "ok": sub.ok,
            "error": sub.error_message,
        })
        if sub.ok and sub.full_text:
            collected_corpus.append({
                "url": sub.url,
                "title": sub.title,
                "text": sub.full_text[:2500],
            })

    # 3. Free public web search for external context
    web_hits = await asyncio.to_thread(search_public_web, f'"{company_name}" {domain}', 6)
    news_rss_url = f"https://www.bing.com/news/search?q={quote_plus(company_name)}&format=rss"
    news_outcome = await fetch_and_parse_source(news_rss_url, source_type="rss", max_items=4)

    external_context = []
    for hit in web_hits:
        external_context.append({
            "url": hit["url"],
            "title": hit["title"],
            "snippet": hit["snippet"],
        })
    if news_outcome.ok:
        for item in news_outcome.items[:4]:
            external_context.append({
                "url": item.url,
                "title": item.title,
                "snippet": item.snippet,
            })

    # 4. Synthesize structured initial research via LLM (or deterministic NLP fallback)
    system_prompt = (
        "You are an expert company intelligence analyst. Analyze ONLY the crawled website pages "
        "and public search snippets provided below. Never invent facts, numbers, or funding rounds. "
        "Explicitly separate VERIFIED FACTS (directly supported by an evidence snippet & source URL from the input) "
        "from ASSUMPTIONS / HYPOTHESES that still need founder verification in the interview. "
        "Return strict JSON matching this schema:\n"
        "{\n"
        '  "industry": "string",\n'
        '  "summary": "2-3 sentence factual overview",\n'
        '  "products_services": ["..."],\n'
        '  "customer_segments": ["..."],\n'
        '  "positioning": "string",\n'
        '  "value_proposition": "string",\n'
        '  "geography": "string",\n'
        '  "problem_space_keywords": ["keyword1", "keyword2", "..."],\n'
        '  "verified_facts": [{"fact": "...", "source_url": "...", "evidence_snippet": "..."}],\n'
        '  "assumptions": [{"assumption": "...", "basis": "...", "needs_verification": "..."}]\n'
        "}"
    )

    corpus_text = "\n\n".join(
        f"[PAGE URL]: {p['url']}\n[TITLE]: {p['title']}\n[CONTENT]: {p['text']}"
        for p in collected_corpus
    )
    ext_text = "\n".join(
        f"- {e['title']} ({e['url']}): {e['snippet']}" for e in external_context[:8]
    )
    user_prompt = (
        f"Company Name: {company_name}\nWebsite: {root_url}\nDomain: {domain}\n\n"
        f"=== CRAWLED WEBSITE CONTENT ===\n{corpus_text or 'Website could not be extracted; rely carefully on external snippets and flag gaps.'}\n\n"
        f"=== PUBLIC WEB CONTEXT ===\n{ext_text or 'No external web hits returned.'}"
    )

    llm_data, mode = await llm_router.complete_json(system_prompt, user_prompt)
    if isinstance(llm_data, dict) and llm_data.get("summary"):
        llm_data["pages_crawled"] = pages_crawled
        llm_data["external_hits"] = external_context[:8]
        llm_data["discovered_feeds"] = home.discovered_feeds
        llm_data["generation_mode"] = mode
        return llm_data

    # Deterministic NLP extraction fallback (100% grounded in crawled text & snippets)
    return _deterministic_research_extract(
        company_name=company_name,
        root_url=root_url,
        domain=domain,
        collected_corpus=collected_corpus,
        external_context=external_context,
        pages_crawled=pages_crawled,
        discovered_feeds=home.discovered_feeds,
    )


def _deterministic_research_extract(
    company_name: str,
    root_url: str,
    domain: str,
    collected_corpus: list[dict[str, str]],
    external_context: list[dict[str, str]],
    pages_crawled: list[dict[str, Any]],
    discovered_feeds: list[str],
) -> dict[str, Any]:
    all_text = "\n".join(p["text"] for p in collected_corpus)
    ext_text = "\n".join(f"{e['title']} {e['snippet']}" for e in external_context)
    combined = f"{all_text}\n{ext_text}".strip()
    lower = combined.lower()

    # Infer industry cleanly from actual extracted vocabulary
    industry_rules = [
        ("International Higher Education & Study Abroad EdTech", ["university", "study abroad", "admission", "scholarship", "campus", "counselor", "ielts", "visa", "courses", "degree"]),
        ("Developer Tools & Software Engineering SaaS", ["api", "sdk", "developer", "issue tracking", "sprint", "deploy", "workflow", "github", "analytics", "telemetry"]),
        ("Fintech & Payments Infrastructure", ["payment", "checkout", "upi", "merchant", "settlement", "ledger", "invoice", "banking", "fintech"]),
        ("Climate & Carbon Accounting SaaS", ["carbon", "emissions", "esg", "net zero", "sustainability", "climate", "scope 1", "scope 3"]),
        ("Healthcare & Clinical Technology", ["patient", "clinic", "ehr", "telehealth", "diagnosis", "healthcare", "medical"]),
        ("B2B SaaS & Enterprise Software", ["platform", "enterprise", "saas", "dashboard", "automation", "crm", "customers"]),
    ]
    detected_industry = "Technology & Digital Services"
    best_hits = 0
    for ind_name, kws in industry_rules:
        hits = sum(1 for kw in kws if kw in lower)
        if hits > best_hits:
            best_hits = hits
            detected_industry = ind_name

    # Extract sentences for verified facts
    verified_facts: list[dict[str, str]] = []
    for page in collected_corpus:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", page["text"]) if 45 <= len(s.strip()) <= 260]
        for sent in sentences[:3]:
            verified_facts.append({
                "fact": sent,
                "source_url": page["url"],
                "evidence_snippet": sent,
            })
            if len(verified_facts) >= 6:
                break
        if len(verified_facts) >= 6:
            break

    for ext in external_context[:3]:
        if ext.get("snippet"):
            verified_facts.append({
                "fact": f"External reference ({ext['title'][:80]}): {ext['snippet'][:200]}",
                "source_url": ext["url"],
                "evidence_snippet": ext["snippet"][:240],
            })

    if not verified_facts:
        verified_facts.append({
            "fact": f"{company_name} operates web property {root_url}, though automated text extraction returned limited copy.",
            "source_url": root_url,
            "evidence_snippet": pages_crawled[0].get("title", domain) if pages_crawled else domain,
        })

    # Extract frequent meaningful terms as problem-space keywords
    tokens = re.findall(r"[a-zA-Z]{4,}", lower)
    stop = {
        "that", "this", "with", "from", "your", "have", "more", "about", "will", "their", "what", "when",
        "where", "which", "they", "been", "were", "also", "into", "over", "such", "than", "only", "some",
        "most", "make", "best", "help", "find", "home", "page", "menu", "privacy", "terms", "cookie",
        "cookies", "rights", "reserved", "http", "https", "www", "com", company_name.lower(),
    }
    freq: dict[str, int] = {}
    for t in tokens:
        if t not in stop:
            freq[t] = freq.get(t, 0) + 1
    top_keywords = [k for k, _ in sorted(freq.items(), key=lambda x: -x[1])[:12]]

    first_summary_sents = [f["fact"] for f in verified_facts[:2]]
    summary = " ".join(first_summary_sents) if first_summary_sents else f"{company_name} ({root_url}) operates in {detected_industry}."

    # Extract product/segment hints from clean natural-language lines (skip ASCII art / code)
    products = []
    segments = []
    for page in collected_corpus:
        for line in page["text"].splitlines():
            clean = line.strip()
            alpha_chars = sum(1 for c in clean if c.isalpha())
            if 18 < len(clean) < 110 and alpha_chars >= 14 and not clean.startswith(("-", "|", "$", "#", "/", "\\")):
                if any(w in clean.lower() for w in ["platform", "tool", "solution", "service", "app", "counsel", "search", "connect", "analytics", "api", "payment", "gateway"]):
                    if clean not in products and len(products) < 5:
                        products.append(clean)
                if any(w in clean.lower() for w in ["student", "universit", "team", "developer", "business", "enterprise", "founder", "merchant", "customer", "institution"]):
                    if clean not in segments and len(segments) < 5:
                        segments.append(clean)

    assumptions = [
        {
            "assumption": f"Primary revenue model and highest-margin customer segment within {detected_industry} are not fully explicit from public pages.",
            "basis": "Public marketing pages rarely disclose unit economics or revenue mix.",
            "needs_verification": "Confirm primary revenue streams and highest-value ICP in the founder interview.",
        },
        {
            "assumption": f"Core growth bottlenecks likely center on customer acquisition cost, conversion, and differentiation against category alternatives in {detected_industry}.",
            "basis": f"Inferred from {domain} public positioning and standard {detected_industry} dynamics.",
            "needs_verification": "Validate top 6–12 month growth priorities and lost-deal reasons with founder.",
        },
        {
            "assumption": "Internal customer objections and support friction may diverge from public messaging.",
            "basis": "External pages reflect marketing positioning rather than internal CRM/support logs.",
            "needs_verification": "Upload internal feedback/CRM exports and confirm key decisions needed.",
        },
    ]

    return {
        "industry": detected_industry,
        "summary": summary[:600],
        "products_services": products or [f"Core {company_name} platform/services on {domain}"],
        "customer_segments": segments or [f"Primary buyers and users in {detected_industry}"],
        "positioning": verified_facts[0]["fact"][:220] if verified_facts else f"{company_name} digital offering",
        "value_proposition": verified_facts[1]["fact"][:220] if len(verified_facts) > 1 else summary[:220],
        "geography": "Global / Online (verify primary regions in interview)",
        "problem_space_keywords": top_keywords or [company_name.lower(), detected_industry.split()[0].lower()],
        "verified_facts": verified_facts,
        "assumptions": assumptions,
        "pages_crawled": pages_crawled,
        "external_hits": external_context[:8],
        "discovered_feeds": discovered_feeds,
        "generation_mode": "deterministic_fallback",
    }
