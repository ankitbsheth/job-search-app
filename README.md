# Job Search Application

> AI-powered job search that scores listings against your profile using Gemini and only surfaces matches **>65%**.

## Architecture

This app uses a **3-Layer Architecture** for reliability:

| Layer | Location | Role |
|---|---|---|
| **Directive** (SOPs) | `directives/` | Defines what to do, inputs, scripts to call, edge cases |
| **Orchestration** (LLM) | `backend/main.py` | Reads directives, routes between scripts, handles errors |
| **Execution** (Deterministic) | `execution/` | Python scripts that do the actual work |

## Quick Start

### 1. Clone and install dependencies

```bash
cd projects/job-search-app
pip install -r requirements.txt
```

### 2. Set up environment variables

```bash
copy .env.example .env
# Open .env and add your GEMINI_API_KEY
```

### 3. Start the server

```bash
uvicorn backend.main:app --reload --port 8000
```

### 4. Open in browser

Visit: [http://localhost:8000](http://localhost:8000)

---

## Folder Structure

```
job-search-app/
├── directives/              # Layer 1 — SOPs (what to do)
│   ├── 01_build_profile.md
│   ├── 02_search_jobs.md
│   ├── 03_score_and_filter.md
│   └── 04_render_output.md
├── execution/               # Layer 3 — Deterministic scripts
│   ├── parse_resume.py      # PDF/DOCX text extraction
│   ├── build_profile.py     # Profile builder (resume + form merger)
│   ├── search_linkedin.py   # LinkedIn job search (mock → live)
│   ├── search_indeed.py     # Indeed job search (mock → live)
│   ├── deduplicate_jobs.py  # Fuzzy deduplication
│   ├── gemini_scorer.py     # AI scoring engine (Gemini)
│   ├── filter_jobs.py       # Apply >65% threshold
│   └── export_results.py    # CSV export
├── backend/
│   └── main.py              # FastAPI orchestration + static file server
├── frontend/
│   ├── index.html           # App shell
│   ├── index.css            # Dark-mode design system
│   └── app.js               # Table rendering, search, sort, filter
├── data/
│   └── placeholder_profile.json   # Pre-built profile for testing
├── .env.example             # API key template
└── requirements.txt
```

## Features

- **Profile Builder**: Upload resume (PDF/DOCX) or use placeholder profile
- **Dual Search**: LinkedIn + Indeed (mock data until API keys added)
- **AI Scoring**: Gemini scores each job 0–100 across 6 weighted dimensions
- **65% Filter**: Only high-relevance jobs shown
- **Reasoning Column**: Expandable per-job explanation from Gemini
- **Sort + Filter**: By score, date, salary; filter by source or work mode
- **CSV Export**: Download all results

## Adding Live API Data

| Source | API | Sign Up |
|---|---|---|
| LinkedIn | RapidAPI LinkedIn Jobs | https://rapidapi.com |
| Indeed | SerpAPI | https://serpapi.com (100 free/month) |

Once you have the keys, add them to `.env` — no code changes needed.

## Status

- **Status**: Active — Phase 1 complete (mock data + full pipeline)
- **Next**: Add real API keys for live search, then deploy
