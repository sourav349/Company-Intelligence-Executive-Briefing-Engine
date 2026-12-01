# Technical Documentation — Signal Stack

*(Concise 5-section architectural specification — designed to fit within 5 printed pages)*

---

## 1. System Architecture

Signal Stack is a full-stack intelligence engine built with **FastAPI + SQLAlchemy (SQLite WAL) + APScheduler** on the backend and **React + TypeScript + Tailwind CSS** on the frontend.

```
[Company Setup] ─▶ [Researcher (Live Crawl + Public Search)]
                         │  (Verified Facts vs Assumptions)
                         ▼
               [Adaptive 10Q Interview] ──▶ [Company Profile vN]
                         │                        │ (Context Edit)
                         ▼                        ▼
              [Signal Stack Discovery] ◀── [Context Reassessment]
          (Customers / Competitors / Market / Internal Uploads)
                         │
                         ▼
          [Polite Crawler + Internal Parser + Deduplicator]
                         │
                         ▼
          [Intelligence Analyzer + 6-Factor Ranker]
          (Verified Evidence vs Strategic Interpretation)
                         │
            ┌────────────┴────────────┐
            ▼                         ▼
  [Monday Brief Engine]    [Monthly Source-Health Audit]
  (Weekly APScheduler)     (Monthly APScheduler + Failure Logs)
```

### Key Data Entities (`backend/app/models.py`)
- **`Company`**: Core metadata, `initial_research_json` (facts vs assumptions), `profile_json`, `context_version`, and change summary.
- **`InterviewQuestion`**: 10 dynamic questions, answers, confidential skip flags, follow-up Q&A, and edit history.
- **`Competitor`**: 5–10 dynamically discovered competitors/substitutes with `why_it_matters` and monitoring focus.
- **`Source` & `CrawlSnapshot`**: Categorized sources (`customers`, `competitors`, `market`, `internal`), inclusion justification, justification scores (`specificity`, `recency`, `credibility`), approval state (`approved`, `discovered`, `rejected`), health state, `robots_allowed`, and historical content hashes.
- **`IntelligenceSignal`**: Deduplicated developments separating `verified_event_summary` + `evidence_snippet` + `source_url` from `strategic_interpretation`, plus 6 ranking scores and 3 independent confidence/relevance measures.
- **`MondayBrief` & `BriefAction`**: 10-section executive reports (JSON, Markdown, Email HTML) and tracked weekly action items.
- **`SourceHealthAudit`, `ContextReassessment`, `SchedulerSetting`, `JobRun`**: Automated audit reports, context-pivot diffs, schedule config, and failure logs.

---

## 2. Adaptive Interview & Context Reassessment

1. **Company-Specific Generation (`interview_engine.py`)**: After initial research extracts products, segments, keywords, and unverified assumptions from the live website, the engine generates 10 non-generic questions covering revenue lines, ICP, customer pain points, differentiation, competitors, market/regulatory shifts, material risks, 6–12 month growth priorities, internal context, and founder decisions.
2. **Stateful Single-Question Flow**: Questions are presented one at a time. Each non-skipped answer feeds into `generate_followup_question()`, which probes for concrete monitoring targets without repeating prior answers. Confidential questions can be skipped cleanly.
3. **Context Change Stress-Test (`reassess_signal_stack_on_context_change`)**: Editing any interview answer or updating the Company Profile increments `context_version`, computes added/shifted strategic keywords, flags low-overlap or unhealthy sources as `declining`, boosts newly aligned sources, discovers new candidate feeds (`approval_status = "discovered"`), and records a `ContextReassessment` explanation log.

---

## 3. Source Discovery & Polite Crawling Engine

1. **Multi-Pillar Discovery (`source_discovery.py`)**:
   - **Competitors (5–10)**: Discovered via live DuckDuckGo queries (`"<company>" alternatives OR competitors`, industry queries), user-named competitors, and LLM/search-domain extraction—never hard-coded.
   - **Customers**: Reddit search RSS, Hacker News Algolia API, community thread discovery, and review/problem news indexes focusing on pain points rather than vanity mentions.
   - **Market & Internal**: Google News RSS, Bing News RSS, regulatory/policy web pages, plus local ingestion of **CSV, Excel (`.xlsx`), PDF, and TXT** files (`internal_parser.py`).
   - Every source stores an explicit `reason_for_inclusion` and `Specificity`, `Recency`, and `Credibility` scores.
2. **Polite Crawling & Deduplication (`crawler.py`)**:
   - Evaluates `robots.txt` per origin via `RobotFileParser` (cached 1h) and enforces per-domain politeness delays (`0.8s`). Never bypasses auth, paywalls, or anti-bot gates.
   - Parses HTML via `trafilatura` + `BeautifulSoup4` (with RSS/Atom autodiscovery), XML feeds via `feedparser`, and HN JSON via `httpx`.
   - Prevents duplicates at two levels: URL canonicalization (stripping tracking params `utm_*`, `fbclid`, `gclid`, normalizing `www`) + SHA-256 `dedup_key` + Jaccard title-token similarity (`>= 0.72`).

---

## 4. Intelligence Analysis, Ranking & Monday Morning Brief

1. **Fact vs. Interpretation Separation (`analyzer.py`)**: Every `IntelligenceSignal` strictly separates `verified_event_summary` + verbatim `evidence_snippet` + `source_url` from `strategic_interpretation`, `why_it_matters`, `affected_business_area`, `sentiment_or_type` (`opportunity`, `threat`, `neutral`), `urgency`, and `recommended_action`.
2. **6-Factor Ranking + 3 Separate Measures (`ranker.py`)**:
   - Composite `importance_score = 0.26*Relevance + 0.24*Impact + 0.18*Urgency + 0.14*Credibility + 0.10*Recency + 0.08*Novelty`.
   - **Separate Measures**: `source_reliability` (tier/credibility), `evidence_strength` (computed objectively from source URL, verbatim quote length, publication timestamp, and verification status—never conflated with AI confidence), and `strategic_relevance`.
3. **10-Section Monday Brief (`brief_generator.py`)**: Synthesizes Executive Summary (top 5), Customer, Competitor, Market, Internal BI, Opportunities, Risks & Threats, Tracked Recommended Actions, Watchlist, and Source Appendix. Categories without real signals explicitly report the absence rather than fabricating content.

---

## 5. Scheduling, Reliability & Free AI Routing

- **Multi-Provider Free LLM Router (`llm_router.py`)**: Priority-routes JSON synthesis across Google Gemini Free Tier, Groq Free Tier, OpenRouter `:free` models, and local Ollama, with a zero-cost Deterministic NLP Fallback when offline or unkeyed.
- **Independent Automated Jobs (`scheduler_service.py`)**:
  - `weekly_intelligence_brief`: Cron-scheduled (`APScheduler`) crawl + analysis + brief generation.
  - `monthly_signal_stack_audit`: Cron-scheduled audit checking dead URLs, canonical duplicates, inactive sources (>45 days), declining relevance, and pending discoveries.
  - `periodic_source_monitoring`: Interval-based source polling.
  - All runs record start/finish status and stack/error messages in `job_runs` so failures are immediately visible in the dashboard.
