from __future__ import annotations

import csv
import io
import logging
import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from pypdf import PdfReader

from .llm_router import llm_router

logger = logging.getLogger(__name__)


def extract_text_from_upload(filename: str, raw_bytes: bytes) -> tuple[str, str, int]:
    """Parse CSV, Excel, PDF, or plain text uploads into clean text + item/page count."""
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        decoded = raw_bytes.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(decoded))
        rows = list(reader)
        if not rows:
            return "csv", "", 0
        headers = rows[0]
        lines = []
        for idx, row in enumerate(rows[1:], start=1):
            paired = [f"{headers[i] if i < len(headers) else f'col_{i}'}: {val}" for i, val in enumerate(row) if str(val).strip()]
            if paired:
                lines.append(f"Row {idx}: " + " | ".join(paired))
        return "csv", "\n".join(lines), max(0, len(rows) - 1)

    if ext in {".xlsx", ".xlsm"}:
        wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        lines: list[str] = []
        row_count = 0
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            headers = [str(c or f"col_{i}") for i, c in enumerate(rows[0])]
            for idx, row in enumerate(rows[1:], start=1):
                paired = [
                    f"{headers[i] if i < len(headers) else f'col_{i}'}: {val}"
                    for i, val in enumerate(row)
                    if val is not None and str(val).strip()
                ]
                if paired:
                    lines.append(f"[{sheet_name} #{idx}] " + " | ".join(paired))
                    row_count += 1
        return "xlsx", "\n".join(lines), row_count

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append(f"--- Page {i} ---\n{txt}")
        return "pdf", "\n\n".join(pages), len(reader.pages)

    # Default text/markdown/json log
    decoded = raw_bytes.decode("utf-8", errors="replace")
    line_count = len([ln for ln in decoded.splitlines() if ln.strip()])
    return "txt", decoded, line_count


async def analyze_internal_document(
    company_name: str,
    industry: str,
    filename: str,
    extracted_text: str,
) -> tuple[dict[str, Any], str]:
    """Extract recurring objections, lost-deal reasons, product requests, sales patterns, and emerging risks."""
    system_prompt = (
        "You are an internal revenue & customer intelligence analyst. Inspect the uploaded internal document "
        "(CRM export, call transcript, support log, or feedback sheet) and extract ONLY patterns directly grounded "
        "in the text. Provide verbatim short evidence quotes.\n"
        "Return strict JSON:\n"
        "{\n"
        '  "recurring_objections": [{"theme": "...", "evidence": "verbatim quote", "frequency_hint": "..."}],\n'
        '  "lost_deal_reasons": [{"reason": "...", "evidence": "verbatim quote"}],\n'
        '  "product_requests": [{"request": "...", "evidence": "verbatim quote"}],\n'
        '  "sales_patterns": [{"pattern": "...", "evidence": "verbatim quote"}],\n'
        '  "emerging_risks": [{"risk": "...", "evidence": "verbatim quote", "urgency": "high|medium|low"}],\n'
        '  "signals": [\n'
        '    {"title": "...", "verified_fact": "...", "evidence_snippet": "verbatim quote", '
        '"strategic_interpretation": "...", "why_it_matters": "...", "affected_area": "Sales|Product|Support|Retention", '
        '"type": "opportunity|threat|neutral", "urgency": "critical|high|medium|low", "recommended_action": "..."}\n'
        "  ]\n"
        "}"
    )

    user_prompt = (
        f"Company: {company_name} ({industry})\n"
        f"Uploaded File: {filename}\n\n"
        f"=== DOCUMENT CONTENT ===\n{extracted_text[:10000]}"
    )

    llm_data, mode = await llm_router.complete_json(system_prompt, user_prompt)
    if isinstance(llm_data, dict) and any(
        llm_data.get(k) for k in ("recurring_objections", "lost_deal_reasons", "product_requests", "sales_patterns", "emerging_risks", "signals")
    ):
        return llm_data, mode

    # Deterministic keyword & line clustering fallback
    return _deterministic_internal_extract(filename, extracted_text), "deterministic_fallback"


def _deterministic_internal_extract(filename: str, text: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) > 12]
    objections = []
    lost_deals = []
    requests = []
    sales_patterns = []
    risks = []

    for ln in lines:
        low = ln.lower()
        if any(w in low for w in ("objection", "expensive", "price", "cost", "budget", "too high", "concern", "hesitat", "slow", "delay")):
            objections.append({"theme": ln[:120], "evidence": ln[:240], "frequency_hint": "observed in upload"})
        if any(w in low for w in ("lost", "churn", "chose ", "went with", "switched", "cancelled", "dropped", "no decision", "competitor")):
            lost_deals.append({"reason": ln[:120], "evidence": ln[:240]})
        if any(w in low for w in ("request", "need ", "wish", "missing", "feature", "integrate", "integration", "want ", "add ")):
            requests.append({"request": ln[:120], "evidence": ln[:240]})
        if any(w in low for w in ("won", "closed", "cycle", "conversion", "pipeline", "demo", "inbound", "referral", "enterprise")):
            sales_patterns.append({"pattern": ln[:120], "evidence": ln[:240]})
        if any(w in low for w in ("risk", "escalation", "refund", "complaint", "broken", "bug", "sla", "trust", "drop")):
            risks.append({"risk": ln[:120], "evidence": ln[:240], "urgency": "high"})

    signals = []
    if objections:
        signals.append({
            "title": f"Internal Objection Pattern in {filename} ({len(objections)} occurrences)",
            "verified_fact": f"{len(objections)} internal records in {filename} cite pricing, friction, or hesitation objections.",
            "evidence_snippet": objections[0]["evidence"],
            "strategic_interpretation": "Repeated sales/support friction points indicate messaging or pricing alignment gaps that can depress conversion.",
            "why_it_matters": "Addressing top objections directly improves win rates and reduces sales cycle drag.",
            "affected_area": "Sales & Pricing",
            "type": "threat",
            "urgency": "high" if len(objections) >= 2 else "medium",
            "recommended_action": "Audit the top objection lines and equip sales/counselors with ROI proof or packaging adjustments.",
        })
    if lost_deals:
        signals.append({
            "title": f"Lost-Deal / Churn Insights from {filename} ({len(lost_deals)} records)",
            "verified_fact": f"{len(lost_deals)} entries in {filename} document lost deals, churn, or competitor switches.",
            "evidence_snippet": lost_deals[0]["evidence"],
            "strategic_interpretation": "Documented loss reasons reveal concrete competitive vulnerabilities and qualification mismatches.",
            "why_it_matters": "Directly informs competitive battlecards and retention interventions.",
            "affected_area": "Revenue & Retention",
            "type": "threat",
            "urgency": "high",
            "recommended_action": "Review cited lost-deal reasons in weekly pipeline review and prioritize the primary blocker.",
        })
    if requests:
        signals.append({
            "title": f"Recurring Product / Service Requests in {filename} ({len(requests)} items)",
            "verified_fact": f"{len(requests)} internal entries capture explicit user or prospect capability requests.",
            "evidence_snippet": requests[0]["evidence"],
            "strategic_interpretation": "Unmet feature or workflow requests signal expansion opportunities and differentiation levers.",
            "why_it_matters": "Aligning roadmap with recurring demand increases retention and expansion revenue.",
            "affected_area": "Product",
            "type": "opportunity",
            "urgency": "medium",
            "recommended_action": "Validate top requested capabilities with high-value accounts before next sprint planning.",
        })
    if risks and not signals:
        signals.append({
            "title": f"Emerging Operational Risk in {filename}",
            "verified_fact": f"{len(risks)} internal records flag operational or customer satisfaction risks.",
            "evidence_snippet": risks[0]["evidence"],
            "strategic_interpretation": "Early internal escalations often precede public negative reviews or churn.",
            "why_it_matters": "Proactive remediation prevents public reputation drag.",
            "affected_area": "Customer Success",
            "type": "threat",
            "urgency": "high",
            "recommended_action": "Assign customer success owner to resolve flagged accounts within 48 hours.",
        })
    if not signals and lines:
        signals.append({
            "title": f"Internal Intelligence Summary: {filename}",
            "verified_fact": f"Parsed {len(lines)} substantive records from internal upload {filename}.",
            "evidence_snippet": lines[0][:240],
            "strategic_interpretation": "Internal document ingested into company memory for cross-referencing against external customer and competitor signals.",
            "why_it_matters": "Provides proprietary ground truth alongside public market monitoring.",
            "affected_area": "Operations",
            "type": "neutral",
            "urgency": "low",
            "recommended_action": "Cross-check themes against external Customer Signal Stack feeds.",
        })

    return {
        "recurring_objections": objections[:6],
        "lost_deal_reasons": lost_deals[:6],
        "product_requests": requests[:6],
        "sales_patterns": sales_patterns[:6],
        "emerging_risks": risks[:6],
        "signals": signals,
    }
