"""
backend/main.py
---------------
Layer 2 — Orchestration + API Layer

FastAPI server that:
  1. Serves the frontend (HTML/CSS/JS) as static files
  2. Exposes API endpoints that orchestrate the execution scripts
  3. Handles resume uploads

Orchestration flow (per directive):
  POST /api/search
    → build_profile (01)
    → search_linkedin + search_indeed (02)
    → deduplicate_jobs (02)
    → gemini_scorer (03)
    → filter_jobs (03)
    → returns results JSON (04)

  GET /api/results/export
    → export_results → returns CSV file

Run with:
    uvicorn backend.main:app --reload --port 8000
"""

import json
import os
import sys
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv

# Set up paths
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

# Vercel Compatibility: Use /tmp for data and uploads if running in serverless environment
IS_VERCEL = os.getenv("VERCEL") == "1"
# PROFILES_DIR is where pre-shipped JSON profiles live (read-only in repo)
PROFILES_DIR = ROOT / "data"
# DATA_DIR is where writable results, logs, and temporary profiles live
DATA_DIR = Path("/tmp/data") if IS_VERCEL else ROOT / "data"
# UPLOADS_DIR is where resume uploads go
UPLOADS_DIR = Path("/tmp/uploads") if IS_VERCEL else ROOT / "uploads"

# Ensure writable directories exist
DATA_DIR.mkdir(exist_ok=True, parents=True)
UPLOADS_DIR.mkdir(exist_ok=True, parents=True)

# Import execution scripts
from execution.build_profile import main as build_profile
from execution.parse_resume import main as parse_resume
from execution.search_linkedin import main as search_linkedin
from execution.search_indeed import main as search_indeed
from execution.deduplicate_jobs import main as deduplicate_jobs
from execution.gemini_scorer import main as gemini_scorer
from execution.filter_jobs import main as filter_jobs
from execution.export_results import main as export_results

app = FastAPI(title="Job Search API", version="1.0.0")

# CORS for local dev (not needed when serving frontend from same origin, but kept for flexibility)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------

class SearchCriteria(BaseModel):
    profile_name: Optional[str] = None   # e.g. "profile_name" — loads data/{profile_name}.json
    target_titles: Optional[List[str]] = None
    location: Optional[str] = None
    radius_km: Optional[int] = None
    work_mode: Optional[List[str]] = None
    seniority: Optional[List[str]] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    must_have_skills: Optional[List[str]] = None
    nice_to_have_skills: Optional[List[str]] = None
    dealbreakers: Optional[List[str]] = None


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():
    """Health check — confirms server is running and Gemini key is set."""
    return {
        "status": "ok",
        "gemini_key_set": bool(os.getenv("GEMINI_API_KEY")),
        "serpapi_key_set": bool(os.getenv("SERPAPI_KEY")),
    }


@app.get("/api/profiles")
def list_profiles():
    """
    Returns a list of available profile names from data/*.json.
    Used by the frontend to populate the profile selector dropdown.
    """
    from execution.build_profile import list_available_profiles
    profiles = list_available_profiles(PROFILES_DIR)
    return {"profiles": profiles}


@app.post("/api/upload-resume")
def upload_resume(file: UploadFile = File(...)):
    """
    Upload a resume PDF or DOCX.
    Saves to uploads/ and returns the saved path.
    """
    allowed_types = ["application/pdf",
                     "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                     "application/msword"]
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Only PDF and DOCX files are supported.")

    save_path = UPLOADS_DIR / file.filename
    contents = file.file.read()
    with open(save_path, "wb") as f:
        f.write(contents)

    return {"message": "Resume uploaded successfully.", "path": str(save_path)}


@app.post("/api/search")
def run_search(criteria: SearchCriteria):
    """
    Main pipeline endpoint. Orchestrates all execution scripts per the directives.

    Flow:
      01_build_profile → 02_search_jobs → 03_score_and_filter → returns results
    """
    try:
        criteria_dict = criteria.dict(exclude_none=True)
        profile_label = criteria.profile_name or "(auto-select)"
        print(f"[orchestrator] Starting pipeline. profile='{profile_label}'")
        
        profile = build_profile(
            profile_name=criteria.profile_name,
            criteria=criteria_dict,
        )

        print(f"[orchestrator] Profile built successfully. target_titles={profile.get('target_titles')}")
        print("[orchestrator] Step 2/4: Running job searches (LinkedIn + Indeed)...")

        linkedin_jobs = search_linkedin(profile)
        
        print(f"[orchestrator] LinkedIn Jobs Found: {len(linkedin_jobs)}")

        indeed_jobs = search_indeed(profile)
        
        print(f"[orchestrator] Indeed Jobs Found: {len(indeed_jobs)}")

        raw_jobs = deduplicate_jobs(linkedin_jobs, indeed_jobs)
        
        print(f"[orchestrator] Unique raw jobs after deduplication: {len(raw_jobs)}")

        if not raw_jobs:
            return JSONResponse(
                status_code=200,
                content={
                    "raw_job_count": 0,
                    "filtered_job_count": 0,
                    "results": [],
                    "message": "No jobs found. Try broadening your search criteria.",
                }
            )

        # ── DIRECTIVE 03: Score & Filter ─────────────────────────────────────
        gemini_key = os.getenv("GEMINI_API_KEY")
        if not gemini_key:
            raise HTTPException(
                status_code=500,
                detail="GEMINI_API_KEY is not set in .env. Cannot score jobs without it."
            )

        # Pre-filter to top 20 jobs to ensure lightning-fast ~10s execution without hitting 15 RPM limits
        raw_jobs = raw_jobs[:20]

        print(f"[orchestrator] Step 3/4: Scoring {len(raw_jobs)} top jobs with Gemini...")
        scored_jobs = gemini_scorer(profile, raw_jobs)

        print("[orchestrator] Step 4/4: Filtering to >65% matches...")
        results = filter_jobs(scored_jobs)

        # Disk Persistence removed for Vercel/Stateless compatibility
        # results_path = DATA_DIR / "results.json"
        # with open(results_path, "w") as f:
        #     json.dump(results, f, indent=2)

        print(f"\n[orchestrator] Pipeline complete. {len(results)}/{len(raw_jobs)} jobs passed threshold.")

        return {
            "raw_job_count": len(raw_jobs),
            "filtered_job_count": len(results),
            "results": results,
        }

    except EnvironmentError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        print(f"[orchestrator] Pipeline error: {e}")
        raise HTTPException(status_code=500, detail=f"Pipeline error: {str(e)}")


# These endpoints are deprecated as the frontend handles results and exporting locally.
# @app.get("/api/results")
# def get_results(): ...
# @app.get("/api/results/export")
# def export_csv(): ...


# ---------------------------------------------------------------------------
# Serve Frontend
# ---------------------------------------------------------------------------
# Mount static files AFTER all API routes so /api/* routes take priority
frontend_dir = ROOT / "frontend"
if frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

    @app.get("/")
    def serve_frontend():
        return FileResponse(str(frontend_dir / "index.html"))

    @app.get("/app.js")
    def serve_js():
        return FileResponse(str(frontend_dir / "app.js"), media_type="application/javascript")

    @app.get("/index.css")
    def serve_css():
        return FileResponse(str(frontend_dir / "index.css"), media_type="text/css")


if __name__ == "__main__":
    import uvicorn
    print("Starting Job Search App on http://localhost:8000")
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
