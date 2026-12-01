# Signal Stack — Company Intelligence & Executive Briefing Engine

Signal Stack turns any company into an intelligent, continuously monitored business. Enter a company name and website, complete a tailored 10-question adaptive founder interview, build a justified 4-pillar Signal Stack (Customers, Competitors, Market, Internal Intelligence), crawl live public sources, rank developments with strict fact-vs-interpretation separation, and generate an executive-level **Monday Morning Intelligence Brief**.

---

## Key Capabilities

- **Dynamic Company Setup & Research**: Live-crawls the target website (`robots.txt`-compliant) and public search snippets, separating **Verified Facts** (with source URLs & snippets) from **Assumptions** to verify.
- **Adaptive 10-Question Interview**: Generates company-specific questions from initial research, asks one question at a time, generates dynamic follow-up probes, supports skipping confidential questions, and allows editing answers later.
- **Context-Change Reassessment**: Updating the Company Profile or editing interview answers automatically reassesses Signal Stack relevance, flags declining sources, recommends new feeds, and logs an explanation of what changed.
- **4-Pillar Signal Stack**:
  - **Customers**: Community forums (Reddit RSS, Hacker News, problem search feeds) focused on user pain points and actual customer language.
  - **Competitors**: Dynamically discovers 5–10 competitors/substitutes (never hard-coded) with `why_it_matters` and monitoring feeds.
  - **Market**: Regulatory, policy, economic, and technology feeds (Google News RSS, Bing News RSS, regulatory pages).
  - **Internal Intelligence**: Upload **CSV, Excel (`.xlsx`), PDF, or TXT** files (CRM exports, call notes, support logs) to extract recurring objections, lost-deal reasons, product requests, and risks.
- **Polite Monitoring & Source Manager**: Respects `robots.txt` and per-domain rate limits, hashes content for change detection, deduplicates via URL canonicalization + Jaccard title similarity, and lets users add/remove/approve sources and inspect crawl snapshots.
- **Intelligence Analysis & 6-Factor Ranking**: Strictly separates **Verified Developments & Evidence** from **Strategic Interpretation**, and maintains independent scores for **Source Reliability**, **Evidence Strength**, and **Strategic Relevance**.
- **10-Section Monday Morning Brief**: Executive Summary, Customer Signals, Competitor Intelligence, Market Intelligence, Internal BI, Opportunities, Risks & Threats, Tracked Recommended Actions, Watchlist, and Source Appendix — exportable as **Markdown** and **Email-ready HTML**.
- **Automated Scheduling & Monthly Audits**: `APScheduler` runs independent Weekly Brief and Monthly Source-Health Audit jobs with failure logging visible in the dashboard.
- **100% Free-Tier / Open-Source AI**: Supports Google Gemini Free Tier, Groq Free Tier, OpenRouter `:free`, Local Ollama, and an offline Deterministic NLP Fallback.

---

## Quick Start (Local Setup)

### 1. One-Command Launch
```bash
cp .env.example .env   # Optional: add a free Gemini, Groq, or OpenRouter API key, or use Ollama / fallback
./start.sh
```
Open **http://localhost:8000** in your browser.

### 2. Development Mode (Backend + Hot-Reload Vite Frontend)

**Backend:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173** (API requests proxy automatically to `:8000`).

### 3. Docker Deployment (Local or Free Cloud Tiers)
```bash
docker compose up --build
```
Also includes `render.yaml` for Render Free Tier deployment.

---

## Reproducing the Mandatory 3-Company Demonstration & Tests

1. **Run the automated test suite:**
   ```bash
   cd backend
   .venv/bin/pytest -v tests/test_pipeline.py
   ```
2. **Run the live end-to-end 3-company demo** (MeetUniversity + PostHog + Razorpay, including live crawling, context-change reassessment, weekly job, and monthly audit):
   ```bash
   backend/.venv/bin/python scripts/run_demo.py
   ```
   This populates `backend/data/signal_stack.db` (immediately viewable in the dashboard!) and writes the 3 generated briefs into `docs/SAMPLE_REPORTS/`.

---

## Documentation & Deliverables

- [Technical Documentation (Architecture, Crawling, Ranking, Scheduling)](docs/TECHNICAL_DOCUMENTATION.md)
- [Cost Statement & Free-Tier Limitations](docs/COST_STATEMENT.md)
- [Test Evidence & Verification](docs/TEST_EVIDENCE.md)
- [Sample Monday Morning Briefs](docs/SAMPLE_REPORTS/)
