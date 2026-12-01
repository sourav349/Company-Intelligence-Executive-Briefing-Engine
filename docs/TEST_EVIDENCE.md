# Test Evidence & Minimum Output Verification — Signal Stack

This document records verified test outputs and live end-to-end demonstration metrics produced directly by running the Signal Stack codebase.

## 1. Automated Backend Unit & Integration Tests (`pytest`)

Command executed:
```bash
cd backend && .venv/bin/pytest -v tests/test_pipeline.py
```

Observed result: **4 passed in 0.56s**
- `test_health_and_company_setup`: Verified `/api/health`, company creation, distinct 10-question interview generation across `MeetUniversity` vs `PostHog`, adaptive follow-up question generation, confidential question skipping (`is_skipped=True`), and profile synchronization.
- `test_url_canonicalization_and_deduplication`: Verified tracking-parameter stripping (`utm_*`), `www` normalization, and Jaccard title-similarity deduplication.
- `test_internal_upload_csv_and_xlsx_and_brief`: Verified CSV and Excel (`.xlsx`) upload parsing, extraction of objections/lost-deals/product-requests, duplicate source `409 Conflict` rejection, 10-section Monday Brief generation, and action-item status tracking (`pending` → `done`).
- `test_ranker_separate_measures`: Verified that `source_reliability`, `evidence_strength`, and `strategic_relevance` are computed independently (e.g., high strategic relevance with `low` community source reliability).

## 2. Frontend Production Build Verification

Command executed:
```bash
cd frontend && npm run build
```

Observed result: **Built cleanly in 793ms** (`tsc -b && vite build`, 0 TypeScript errors, output in `frontend/dist/`).

## 3. Live 3-Company End-to-End Demonstration (`scripts/run_demo.py`)

Command executed:
```bash
backend/.venv/bin/python scripts/run_demo.py
```

### Summary vs. Minimum Working Output Targets

| Requirement | Minimum Target | Verified Live Output |
|---|---|---|
| Configured Companies | MeetUniversity + 2 additional industries | **3 companies**: `MeetUniversity` (EdTech), `PostHog` (DevTools SaaS), `Razorpay` (Fintech) |
| Adaptive 10-Question Interview | 10 tailored questions per company | **10 unique questions per company** (verified distinct Q1s in `demo_verification_metrics.json`) |
| Signal Stack Categories | 4 functioning categories | **Customers, Competitors, Market, Internal** all active (including CSV upload on MeetUniversity) |
| Approved Sources (MeetUniversity) | >= 20 approved sources | **28 approved sources** for MeetUniversity (26 for PostHog, 25 for Razorpay) |
| Competitor Profiles | 5–10 competitor profiles | **8** for MeetUniversity, **8** for PostHog, **6** for Razorpay |
| Collected Intelligence Records | >= 30 actual collected records | **76 total collected intelligence records** across live runs |
| Source Evidence & Direct Links | Every reported development | **100%** carry `source_url`, `evidence_snippet`, `published_at`, and `discovered_at` in Section 10 |
| Generated Monday Morning Briefs | 1 complete brief per company | Generated & exported to `docs/SAMPLE_REPORTS/` (MeetUniversity, PostHog, Razorpay) |
| Context-Change Reassessment | Reassess relevance & explain diff | Verified on MeetUniversity: **2** sources flagged declining, **4** new sources recommended |
| Weekly Scheduler & Monthly Audit | Working weekly & monthly jobs | Executed Weekly Job (Brief #4) & Monthly Source-Health Audit (#1) with `JobRun` logs |

### Sample Report Files
- [MeetUniversity Monday Brief](SAMPLE_REPORTS/meetuniversity_monday_brief.md)
- [PostHog Monday Brief](SAMPLE_REPORTS/posthog_monday_brief.md)
- [Razorpay Monday Brief](SAMPLE_REPORTS/razorpay_monday_brief.md)
- [Raw Verification Metrics JSON](demo_verification_metrics.json)
