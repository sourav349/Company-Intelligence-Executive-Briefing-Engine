from __future__ import annotations

import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..models import BriefAction, Company, IntelligenceSignal, InternalDocument, MondayBrief
from .llm_router import llm_router

logger = logging.getLogger(__name__)


async def generate_monday_brief(
    db: Session,
    company: Company,
    trigger_type: str = "manual",
) -> MondayBrief:
    """Generate the 10-section Monday Morning Intelligence Brief strictly from verified/collected signals."""
    now = datetime.now(timezone.utc)
    period_start = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    period_end = now.strftime("%Y-%m-%d")

    signals = (
        db.query(IntelligenceSignal)
        .filter(IntelligenceSignal.company_id == company.id, IntelligenceSignal.is_duplicate == False)  # noqa: E712
        .order_by(IntelligenceSignal.importance_score.desc(), IntelligenceSignal.discovered_at.desc())
        .all()
    )
    internal_docs = db.query(InternalDocument).filter(InternalDocument.company_id == company.id).all()

    top_signals = signals[:25]
    signal_digest = [
        {
            "id": s.id,
            "category": s.category,
            "title": s.title,
            "source_name": s.source_name,
            "source_url": s.source_url,
            "published_at": s.published_at,
            "discovered_at": s.discovered_at.strftime("%Y-%m-%d") if s.discovered_at else period_end,
            "verified_event_summary": s.verified_event_summary,
            "evidence_snippet": s.evidence_snippet,
            "verification_status": s.verification_status,
            "strategic_interpretation": s.strategic_interpretation,
            "why_it_matters": s.why_it_matters,
            "affected_business_area": s.affected_business_area,
            "sentiment_or_type": s.sentiment_or_type,
            "urgency": s.urgency,
            "recommended_action": s.recommended_action,
            "importance_score": s.importance_score,
            "source_reliability": s.source_reliability,
            "evidence_strength": s.evidence_strength,
            "strategic_relevance": s.strategic_relevance,
        }
        for s in top_signals
    ]

    llm_report: dict[str, Any] | None = None
    mode = "deterministic_fallback"

    if signal_digest:
        system_prompt = (
            "You are generating an executive-level Monday Morning Intelligence Brief for a founder/CEO. "
            "STRICT GROUNDING RULE: Use ONLY the collected signals provided below. Never invent events, numbers, "
            "or news. If a category has no meaningful developments in the input, explicitly state 'No meaningful "
            "developments recorded in this category during the monitoring window.' Separate verified facts/evidence "
            "from strategic interpretation. Cite source_url for every item.\n"
            "Return strict JSON matching all 10 required sections:\n"
            "{\n"
            '  "executive_summary": [{"headline": "...", "fact": "...", "implication": "...", "source_url": "...", "importance_score": 85}],\n'
            '  "customer_signals": {"summary": "...", "items": [{"theme": "...", "evidence": "...", "sentiment": "...", "source_url": "..."}]},\n'
            '  "competitor_intelligence": {"summary": "...", "items": [{"competitor_or_title": "...", "what_changed": "...", "evidence": "...", "why_it_matters": "...", "implication": "...", "source_url": "..."}]},\n'
            '  "market_intelligence": {"summary": "...", "items": [{"development": "...", "category_type": "regulatory|industry|economic|technology", "material_impact": "...", "source_url": "..."}]},\n'
            '  "internal_business_intelligence": {"summary": "...", "items": [{"insight": "...", "evidence": "...", "source_url": "..."}]},\n'
            '  "opportunities_identified": [{"opportunity": "...", "evidence": "...", "impact": "...", "next_step": "...", "priority": "high|medium|low", "source_url": "..."}],\n'
            '  "risks_and_threats": [{"risk": "...", "evidence": "...", "possible_impact": "...", "urgency": "critical|high|medium|low", "source_url": "..."}],\n'
            '  "recommended_actions": [{"action": "...", "reason": "...", "suggested_owner": "...", "priority": "critical|high|medium|low"}],\n'
            '  "what_to_watch": [{"topic": "...", "why_watch": "...", "source_url": "..."}]\n'
            "}"
        )
        user_prompt = (
            f"Company: {company.name} ({company.industry})\n"
            f"Profile Priorities: {(company.profile_json or {}).get('growth_priorities', [])}\n"
            f"Founder Decisions Needed: {(company.profile_json or {}).get('founder_decisions', [])}\n"
            f"Monitoring Window: {period_start} to {period_end}\n"
            f"Collected Signals ({len(signal_digest)} total):\n{signal_digest}"
        )
        candidate, mode = await llm_router.complete_json(system_prompt, user_prompt)
        if isinstance(candidate, dict) and "executive_summary" in candidate:
            llm_report = candidate

    report_json = llm_report if llm_report else _build_deterministic_report(company, signal_digest, internal_docs)

    # Always build Section 10 (Source Appendix) directly from DB records for 100% traceability
    report_json["source_appendix"] = [
        {
            "source_name": s["source_name"],
            "direct_link": s["source_url"],
            "publication_date": s["published_at"] or "Not specified on source",
            "discovery_date": s["discovered_at"],
            "evidence_snippet": s["evidence_snippet"][:260],
            "verification_status": s["verification_status"],
            "source_reliability": s["source_reliability"],
            "evidence_strength": s["evidence_strength"],
            "strategic_relevance": s["strategic_relevance"],
            "importance_score": s["importance_score"],
        }
        for s in signal_digest
    ]
    report_json["metadata"] = {
        "company_name": company.name,
        "industry": company.industry,
        "period_start": period_start,
        "period_end": period_end,
        "signals_analyzed": len(signal_digest),
        "generation_mode": mode,
        "limitations_note": (
            "Generated using deterministic extractive synthesis because no external LLM key was configured."
            if mode == "deterministic_fallback"
            else f"Synthesized via {mode} strictly from crawled/uploaded evidence."
        ),
    }

    md_text = render_brief_markdown(company, report_json, period_start, period_end)
    html_text = render_brief_email_html(company, report_json, period_start, period_end)

    brief = MondayBrief(
        company_id=company.id,
        title=f"{company.name} — Monday Morning Intelligence Brief ({period_end})",
        period_start=period_start,
        period_end=period_end,
        trigger_type=trigger_type,
        generation_mode=mode,
        delivery_status="ready",
        report_json=report_json,
        markdown_content=md_text,
        email_html_content=html_text,
        signal_count_used=len(signal_digest),
    )
    db.add(brief)
    db.flush()

    # Persist tracked action items
    for act in (report_json.get("recommended_actions") or [])[:8]:
        prio = (act.get("priority") or "medium").lower()
        if prio not in {"critical", "high", "medium", "low"}:
            prio = "medium"
        db.add(BriefAction(
            brief_id=brief.id,
            company_id=company.id,
            action_text=act.get("action") or "Review top intelligence signal",
            reason=act.get("reason") or "",
            suggested_owner=act.get("suggested_owner") or "Founder / Leadership",
            priority=prio,
            status="pending",
        ))

    db.commit()
    db.refresh(brief)
    return brief


def _build_deterministic_report(
    company: Company,
    signals: list[dict[str, Any]],
    internal_docs: list[InternalDocument],
) -> dict[str, Any]:
    exec_summary = [
        {
            "headline": s["title"],
            "fact": s["verified_event_summary"],
            "implication": s["strategic_interpretation"],
            "source_url": s["source_url"],
            "importance_score": s["importance_score"],
        }
        for s in signals[:5]
    ]

    cust = [s for s in signals if s["category"] == "customers"]
    comp = [s for s in signals if s["category"] == "competitors"]
    mkt = [s for s in signals if s["category"] == "market"]
    intl = [s for s in signals if s["category"] == "internal"]

    opps = [s for s in signals if s["sentiment_or_type"] == "opportunity"]
    # Supplement opportunities from customer unmet needs or internal requests if < 3
    for s in cust + intl:
        if len(opps) >= 3:
            break
        if s not in opps:
            opps.append(s)

    risks = [s for s in signals if s["sentiment_or_type"] == "threat" or s["urgency"] in {"critical", "high"}]

    actions = []
    seen_acts = set()
    for s in signals[:6]:
        act_txt = s["recommended_action"] or f"Assess '{s['title'][:80]}' in weekly review."
        if act_txt in seen_acts:
            continue
        seen_acts.add(act_txt)
        owner = {
            "Pricing & Packaging": "Founder / RevOps",
            "Compliance & Market Access": "Legal / Operations Lead",
            "Customer Experience": "Customer Success Lead",
            "Product & Roadmap": "Product / Engineering Lead",
            "Sales & Pricing": "Sales Lead",
        }.get(s["affected_business_area"], "Founder / Strategy Lead")
        actions.append({
            "action": act_txt,
            "reason": f"[{s['category'].upper()}] {s['why_it_matters']}",
            "suggested_owner": owner,
            "priority": s["urgency"],
        })

    watch_items = [
        {
            "topic": s["title"],
            "why_watch": s["strategic_interpretation"],
            "source_url": s["source_url"],
        }
        for s in signals[5:10]
    ]

    return {
        "executive_summary": exec_summary,
        "customer_signals": {
            "summary": (
                f"Captured {len(cust)} customer problem & sentiment signals across community forums and review feeds."
                if cust
                else "No meaningful new customer community developments were captured in this monitoring cycle."
            ),
            "items": [
                {
                    "theme": s["title"],
                    "evidence": s["evidence_snippet"],
                    "sentiment": s["sentiment_or_type"],
                    "source_url": s["source_url"],
                }
                for s in cust[:6]
            ],
        },
        "competitor_intelligence": {
            "summary": (
                f"Tracked {len(comp)} competitor developments with verified source evidence."
                if comp
                else "No meaningful competitor changes were observed across approved competitor sources during this window."
            ),
            "items": [
                {
                    "competitor_or_title": s["title"],
                    "what_changed": s["verified_event_summary"],
                    "evidence": s["evidence_snippet"],
                    "why_it_matters": s["why_it_matters"],
                    "implication": s["strategic_interpretation"],
                    "source_url": s["source_url"],
                }
                for s in comp[:6]
            ],
        },
        "market_intelligence": {
            "summary": (
                f"Identified {len(mkt)} market, regulatory, or industry developments relevant to {company.industry}."
                if mkt
                else "No material market or regulatory shifts were recorded during this cycle."
            ),
            "items": [
                {
                    "development": s["title"],
                    "category_type": "regulatory" if "regulat" in s["title"].lower() or "policy" in s["title"].lower() or "visa" in s["title"].lower() else "industry",
                    "material_impact": s["why_it_matters"],
                    "source_url": s["source_url"],
                }
                for s in mkt[:6]
            ],
        },
        "internal_business_intelligence": {
            "summary": (
                f"Analyzed {len(internal_docs)} uploaded internal document(s) yielding {len(intl)} operational/revenue signals."
                if intl or internal_docs
                else "No internal documents (CSV, Excel, PDF, or transcripts) have been uploaded yet for this company."
            ),
            "items": [
                {
                    "insight": s["verified_event_summary"],
                    "evidence": s["evidence_snippet"],
                    "source_url": s["source_url"],
                }
                for s in intl[:6]
            ],
        },
        "opportunities_identified": [
            {
                "opportunity": s["title"],
                "evidence": s["evidence_snippet"],
                "impact": s["why_it_matters"],
                "next_step": s["recommended_action"],
                "priority": "high" if s["importance_score"] >= 75 else "medium",
                "source_url": s["source_url"],
            }
            for s in opps[:4]
        ],
        "risks_and_threats": [
            {
                "risk": s["title"],
                "evidence": s["evidence_snippet"],
                "possible_impact": s["strategic_interpretation"],
                "urgency": s["urgency"],
                "source_url": s["source_url"],
            }
            for s in risks[:5]
        ],
        "recommended_actions": actions[:6],
        "what_to_watch": watch_items,
    }


def render_brief_markdown(company: Company, r: dict[str, Any], start: str, end: str) -> str:
    lines: list[str] = [
        f"# {company.name} — Monday Morning Intelligence Brief",
        f"**Period:** {start} to {end} | **Industry:** {company.industry} | **Signals Analyzed:** {r.get('metadata', {}).get('signals_analyzed', 0)}",
        "",
        "## 1. Executive Summary (Top 5 Developments)",
    ]
    exec_items = r.get("executive_summary") or []
    if not exec_items:
        lines.append("_No meaningful developments were collected during this monitoring cycle._")
    for i, item in enumerate(exec_items[:5], start=1):
        lines.append(f"{i}. **{item.get('headline')}** (Score: {item.get('importance_score', 'N/A')})")
        lines.append(f"   - *Verified Fact:* {item.get('fact')}")
        lines.append(f"   - *Strategic Implication:* {item.get('implication')}")
        lines.append(f"   - *Source:* {item.get('source_url')}")

    lines.extend(["", "## 2. Customer Signals", r.get("customer_signals", {}).get("summary", "")])
    for item in (r.get("customer_signals", {}).get("items") or []):
        lines.append(f"- **{item.get('theme')}** ({item.get('sentiment', 'neutral')}): \"{item.get('evidence')}\" ([source]({item.get('source_url')}))")

    lines.extend(["", "## 3. Competitor Intelligence", r.get("competitor_intelligence", {}).get("summary", "")])
    for item in (r.get("competitor_intelligence", {}).get("items") or []):
        lines.append(f"- **{item.get('competitor_or_title')}**: {item.get('what_changed')} — *Why it matters:* {item.get('why_it_matters')} ([source]({item.get('source_url')}))")

    lines.extend(["", "## 4. Market Intelligence", r.get("market_intelligence", {}).get("summary", "")])
    for item in (r.get("market_intelligence", {}).get("items") or []):
        lines.append(f"- **[{item.get('category_type', 'industry').upper()}] {item.get('development')}**: {item.get('material_impact')} ([source]({item.get('source_url')}))")

    lines.extend(["", "## 5. Internal Business Intelligence", r.get("internal_business_intelligence", {}).get("summary", "")])
    for item in (r.get("internal_business_intelligence", {}).get("items") or []):
        lines.append(f"- {item.get('insight')} — *Evidence:* \"{item.get('evidence')}\"")

    lines.extend(["", "## 6. Opportunities Identified"])
    opps = r.get("opportunities_identified") or []
    if not opps:
        lines.append("_No verified opportunity signals identified in this cycle._")
    for item in opps:
        lines.append(f"- **[{item.get('priority', 'medium').upper()}] {item.get('opportunity')}** — *Impact:* {item.get('impact')} | *Next step:* {item.get('next_step')} ([source]({item.get('source_url')}))")

    lines.extend(["", "## 7. Risks & Threats"])
    risks = r.get("risks_and_threats") or []
    if not risks:
        lines.append("_No significant negative developments or threats detected in this cycle._")
    for item in risks:
        lines.append(f"- **[{item.get('urgency', 'medium').upper()}] {item.get('risk')}** — {item.get('possible_impact')} ([source]({item.get('source_url')}))")

    lines.extend(["", "## 8. Recommended Actions for This Week"])
    acts = r.get("recommended_actions") or []
    if not acts:
        lines.append("_No urgent actions triggered; maintain baseline source monitoring._")
    for i, item in enumerate(acts, start=1):
        lines.append(f"{i}. **[{item.get('priority', 'medium').upper()}] {item.get('action')}** (Owner: {item.get('suggested_owner')}) — *Reason:* {item.get('reason')}")

    lines.extend(["", "## 9. What We Should Watch"])
    watch = r.get("what_to_watch") or []
    if not watch:
        lines.append("_No additional early-stage watchlist items flagged._")
    for item in watch:
        lines.append(f"- **{item.get('topic')}**: {item.get('why_watch')} ([source]({item.get('source_url')}))")

    lines.extend(["", "## 10. Source Appendix"])
    for row in (r.get("source_appendix") or []):
        lines.append(
            f"- **{row.get('source_name')}** | Published: {row.get('publication_date')} | Discovered: {row.get('discovery_date')} | "
            f"Verification: `{row.get('verification_status')}` | Reliability: `{row.get('source_reliability')}` | Evidence: `{row.get('evidence_strength')}` | "
            f"Link: {row.get('direct_link')} | Snippet: \"{row.get('evidence_snippet')}\""
        )

    return "\n".join(lines)


def render_brief_email_html(company: Company, r: dict[str, Any], start: str, end: str) -> str:
    esc = html.escape
    parts = [
        "<!DOCTYPE html><html><body style='font-family:Inter,Arial,sans-serif;background:#f8fafc;padding:24px;color:#0f172a;'>",
        "<div style='max-width:760px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;padding:32px;'>",
        f"<p style='font-size:12px;text-transform:uppercase;letter-spacing:0.08em;color:#4f46e5;margin:0;'>Signal Stack Executive Brief</p>",
        f"<h1 style='margin:6px 0 4px 0;font-size:24px;'>{esc(company.name)} — Monday Morning Brief</h1>",
        f"<p style='color:#475569;font-size:14px;margin:0 0 24px 0;'>Period: {esc(start)} to {esc(end)} · Industry: {esc(company.industry)}</p>",
        "<h2 style='font-size:17px;border-bottom:1px solid #e2e8f0;padding-bottom:6px;'>1. Executive Summary</h2><ul>",
    ]
    for item in (r.get("executive_summary") or [])[:5]:
        parts.append(
            f"<li style='margin-bottom:10px;'><strong>{esc(str(item.get('headline', '')))}</strong><br/>"
            f"<span style='color:#334155;'>Fact: {esc(str(item.get('fact', '')))}</span><br/>"
            f"<span style='color:#4f46e5;'>Implication: {esc(str(item.get('implication', '')))}</span> "
            f"<a href='{esc(str(item.get('source_url', '#')))}'>[Source]</a></li>"
        )
    if not (r.get("executive_summary") or []):
        parts.append("<li>No meaningful developments captured during this cycle.</li>")
    parts.append("</ul>")

    for title, key in [
        ("2. Customer Signals", "customer_signals"),
        ("3. Competitor Intelligence", "competitor_intelligence"),
        ("4. Market Intelligence", "market_intelligence"),
        ("5. Internal Business Intelligence", "internal_business_intelligence"),
    ]:
        sec = r.get(key) or {}
        parts.append(f"<h2 style='font-size:17px;border-bottom:1px solid #e2e8f0;padding-bottom:6px;'>{title}</h2>")
        parts.append(f"<p style='color:#334155;'>{esc(str(sec.get('summary', '')))}</p><ul>")
        for it in (sec.get("items") or []):
            label = it.get("theme") or it.get("competitor_or_title") or it.get("development") or it.get("insight") or ""
            detail = it.get("evidence") or it.get("what_changed") or it.get("material_impact") or ""
            parts.append(f"<li><strong>{esc(str(label))}</strong>: {esc(str(detail))}</li>")
        parts.append("</ul>")

    parts.append("<h2 style='font-size:17px;border-bottom:1px solid #e2e8f0;padding-bottom:6px;'>8. Recommended Actions for This Week</h2><ol>")
    for act in (r.get("recommended_actions") or []):
        parts.append(
            f"<li><strong>[{esc(str(act.get('priority', 'medium')).upper())}] {esc(str(act.get('action', '')))}</strong> "
            f"(Owner: {esc(str(act.get('suggested_owner', 'Founder')))}) — {esc(str(act.get('reason', '')))}</li>"
        )
    parts.append("</ol></div></body></html>")
    return "".join(parts)
