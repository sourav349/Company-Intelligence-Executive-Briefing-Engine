# Cost Statement — Signal Stack

Signal Stack is engineered to run at **$0/month** using exclusively open-source software and genuinely free-tier / zero-cost public interfaces. No paid APIs, paid scraping services, or paid AI plans are used.

## 1. Software & Infrastructure Stack ($0 / Open-Source)

| Component | Technology | License / Cost | Notes |
|---|---|---|---|
| Backend API & Orchestration | Python 3.11 + FastAPI + Uvicorn | MIT / BSD ($0) | Self-hosted locally or on free container tiers |
| Database & Persistence | SQLite (WAL mode) + SQLAlchemy 2 | Public Domain / MIT ($0) | Zero external DB cost |
| Scheduler | APScheduler (AsyncIOScheduler) | MIT ($0) | In-process cron + interval scheduling |
| Web Crawling & Parsing | `httpx`, `beautifulsoup4`, `trafilatura`, `feedparser`, `lxml` | BSD / GPL / MIT ($0) | Polite, `robots.txt`-compliant direct fetching |
| Free Public Discovery | `ddgs` (DuckDuckGo), Google News RSS, Bing News RSS, Reddit Search RSS, HN Algolia API | Public / Free ($0) | No API key or paid quota required |
| Internal Document Parsing | `pypdf`, `openpyxl`, Python `csv` | BSD / MIT ($0) | Local parsing of PDF, Excel, CSV, TXT |
| Frontend Dashboard | React 18 + TypeScript + Vite + Tailwind CSS + Lucide Icons | MIT ($0) | Static SPA bundle served directly by FastAPI |

## 2. Optional Free-Tier AI Providers (Configurable in Settings)

The system routes AI synthesis across genuinely free options and falls back transparently to a **Deterministic Extractive NLP Engine** when no key/local server is active:

| Provider | Free Tier Allowance | Documented Limitations |
|---|---|---|
| **Local Ollama** (`llama3.1:8b`, `qwen2.5`) | 100% unlimited local execution ($0) | Requires local CPU/RAM (~8 GB RAM for 8B models); slower on CPU-only machines |
| **Google Gemini API Free Tier** (`gemini-2.5-flash`) | Free tier via Google AI Studio ($0) | Subject to Google AI Studio RPM/RPD/TPM rate limits; prompts may be subject to free-tier terms |
| **Groq Free Tier** (`llama-3.3-70b-versatile`) | Free developer tier ($0) | Per-minute token & daily request limits |
| **OpenRouter `:free` Models** | Free community models (`:free` suffix) ($0) | Shared queue rate limits and model availability changes |
| **Deterministic NLP Fallback** | Unlimited, offline-capable ($0) | Uses rule-based extraction, keyword clustering, and template structuring; less nuanced prose than 70B LLMs (clearly labeled in UI & brief metadata) |

## 3. Public Crawling & Data Source Limitations

1. **`robots.txt` & Access Restrictions:** Sites that disallow bot access in `robots.txt` or enforce Cloudflare/CAPTCHA/authentication gates are **never bypassed**; they are flagged as `robots_blocked` or `degraded` in Source Manager and Monthly Audits.
2. **Search & RSS Rate Limits:** Public search (`ddgs`) and RSS endpoints (Reddit/Google News) enforce burst limits; the crawler enforces a per-domain politeness delay (`0.8s` default) and caps items per crawl cycle.
3. **Historical Depth:** Public RSS feeds typically expose only recent items (e.g., last 10–50 entries). Historical depth accrues over time as `CrawlSnapshot` and `IntelligenceSignal` records accumulate in SQLite.
