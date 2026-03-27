"""
execution/gemini_scorer.py
---------------------------
Layer 3 — Execution Script

Two-phase Gemini scoring pipeline:

  PHASE 1 — SKILL EXTRACTION AGENT:
    Reads the FULL job description (no truncation) and extracts:
    - Required skills, tools, technologies
    - Key responsibilities
    - Domain/industry signals
    Batches multiple jobs per call for efficiency.

  PHASE 2 — SCORING AGENT:
    Receives the candidate profile + extracted skills from Phase 1.
    Scores each job using 3 dimensions:
    - Skills Match (45%)
    - Responsibilities Fit (35%)
    - Domain Fit (20%)

  EXCLUDED FROM SCORING:
    - Salary (shown in UI only)
    - Work mode / location (filtered upstream)
    - Years of experience

Input : profile (dict), jobs (list[dict])
Output: list of enriched job dicts with match_score, reasoning, strengths, skill_gaps
"""

import json
import os
import time
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")


# ---------------------------------------------------------------------------
# Phase 1: Skill Extraction Agent
# ---------------------------------------------------------------------------
def _build_extraction_prompt(jobs_batch: list[dict]) -> str:
    """
    Builds a prompt that sends FULL job descriptions to Gemini
    and asks it to extract structured skill/responsibility data.
    """
    jobs_text = ""
    for idx, job in enumerate(jobs_batch):
        # Send the FULL description — no truncation
        full_desc = job.get("description", "No description provided")
        jobs_text += f"\n--- JOB INDEX {idx} ---\n"
        jobs_text += f"Title: {job.get('title', 'N/A')}\n"
        jobs_text += f"Company: {job.get('company', 'N/A')}\n"
        jobs_text += f"Full Description:\n{full_desc}\n"

    return f"""
You are a skill extraction agent. Your job is to carefully read FULL job descriptions 
and extract structured information from them.

Read each of the following {len(jobs_batch)} job descriptions thoroughly:
{jobs_text}

For EACH job, extract:
1. **required_skills**: All specific skills, tools, technologies, platforms, and methodologies mentioned 
   (e.g., Jira, Agile, Scrum, Python, SQL, Stakeholder Management, etc.)
2. **key_responsibilities**: The 3-5 most important day-to-day duties described
3. **domain**: The industry/domain the job belongs to (e.g., Healthcare, Finance, Retail, Technology, etc.)
4. **seniority_signals**: Any seniority indicators (years of experience mentioned, leadership requirements, etc.)

Return a JSON array of EXACTLY {len(jobs_batch)} objects. No markdown, no explanation:
[
  {{
    "job_index": <int>,
    "required_skills": ["skill1", "skill2", ...],
    "key_responsibilities": ["responsibility1", "responsibility2", ...],
    "domain": "industry/domain",
    "seniority_signals": "brief description of seniority level"
  }}
]
""".strip()


def _extract_skills_batch(jobs_batch: list[dict]) -> dict:
    """
    Phase 1: Calls Gemini to extract skills from full job descriptions.
    Returns a dict mapping job_index -> extraction result.
    """
    import httpx

    if not jobs_batch:
        return {}

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY not found in .env")

    prompt = _build_extraction_prompt(jobs_batch)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0}
    }

    for attempt in range(2):
        try:
            with httpx.Client(timeout=120.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                text_response = data["candidates"][0]["content"]["parts"][0]["text"]
                results = json.loads(text_response)

            return {r["job_index"]: r for r in results if "job_index" in r}

        except Exception as e:
            if attempt == 0:
                print(f"[extraction_agent] Retry: {e}")
                time.sleep(2)
            else:
                print(f"[extraction_agent] Failed: {e}")
                return {}


# ---------------------------------------------------------------------------
# Phase 2: Scoring Agent
# ---------------------------------------------------------------------------
def _build_scoring_prompt(profile: dict, jobs_with_skills: list[dict]) -> str:
    """
    Builds the scoring prompt using extracted skills from Phase 1.
    No raw descriptions needed — the extraction agent already processed them.
    """
    skills = ", ".join(profile.get("skills", []))
    industries = ", ".join(profile.get("industries", []))
    certifications = ", ".join(c for c in profile.get("certifications", []) if c)
    must_haves = ", ".join(m for m in profile.get("must_have_skills", []) if m)

    jobs_text = ""
    for idx, job in enumerate(jobs_with_skills):
        extracted = job.get("_extracted", {})
        req_skills = ", ".join(extracted.get("required_skills", []))
        responsibilities = "\n  - ".join(extracted.get("key_responsibilities", []))
        domain = extracted.get("domain", "Unknown")
        seniority = extracted.get("seniority_signals", "Unknown")

        jobs_text += f"\n--- JOB INDEX {idx} ---\n"
        jobs_text += f"Title: {job.get('title', 'N/A')}\n"
        jobs_text += f"Company: {job.get('company', 'N/A')}\n"
        jobs_text += f"Domain: {domain}\n"
        jobs_text += f"Seniority Signals: {seniority}\n"
        jobs_text += f"Required Skills (extracted): {req_skills}\n"
        if responsibilities:
            jobs_text += f"Key Responsibilities:\n  - {responsibilities}\n"

    return f"""
You are a precise job-candidate scoring engine. 
An extraction agent has already processed each job's full description and extracted 
the key skills, responsibilities, and domain. Use this pre-extracted data for scoring.

CANDIDATE PROFILE:
- Name: {profile.get('name', 'Candidate')}
- Current Title: {profile.get('current_title', 'N/A')}
- Years of Experience: {profile.get('years_experience', 'N/A')}
- Skills: {skills}
- Industries: {industries}
- Certifications: {certifications}
- Must-Have Skills: {must_haves or 'None specified'}

You are scoring exactly {len(jobs_with_skills)} jobs.
{jobs_text}

SCORING INSTRUCTIONS:
Score each match 0–100 using ONLY these 3 dimensions:
1. skills_match (45%): Overlap between candidate skills & the EXTRACTED required skills.
2. responsibilities_fit (35%): How well the extracted responsibilities align with the candidate's experience.
3. domain_fit (20%): Alignment between the candidate's industries and the extracted job domain.

DO NOT consider salary, work mode, or location in your scoring.
DO NOT penalize for years of experience.
Apply a penalty (cap score at 45) if a candidate's must-have skill is missing from the extracted skills.

Return a JSON array of EXACTLY {len(jobs_with_skills)} objects. No markdown, no explanation:
[
  {{
    "job_index": <int>,
    "match_score": <int 0-100>,
    "reasoning": "<2-3 sentences explaining the key signals and gaps>",
    "strengths": ["<strength 1>", "<strength 2>"],
    "skill_gaps": ["<gap 1>"]
  }}
]
""".strip()


def _score_batch(profile: dict, jobs_with_skills: list[dict]) -> list[dict]:
    """
    Phase 2: Scores jobs using pre-extracted skill data from Phase 1.
    """
    import httpx

    if not jobs_with_skills:
        return []

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY not found in .env")

    prompt = _build_scoring_prompt(profile, jobs_with_skills)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}
    }

    for attempt in range(2):
        try:
            with httpx.Client(timeout=90.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                text_response = data["candidates"][0]["content"]["parts"][0]["text"]
                results = json.loads(text_response)

            score_map = {r["job_index"]: r for r in results if "job_index" in r}

            enriched_batch = []
            for idx, job in enumerate(jobs_with_skills):
                r = score_map.get(idx, {})
                extracted = job.get("_extracted", {})
                enriched = {
                    **{k: v for k, v in job.items() if k != "_extracted"},
                    "match_score": int(r.get("match_score", 0)),
                    "reasoning": r.get("reasoning", "No reasoning provided."),
                    "strengths": r.get("strengths", []),
                    "skill_gaps": r.get("skill_gaps", []),
                    "extracted_skills": extracted.get("required_skills", []),
                }
                enriched_batch.append(enriched)

            return enriched_batch

        except Exception as e:
            if attempt == 0:
                print(f"[scoring_agent] Retry: {e}")
                time.sleep(2)
            else:
                print(f"[scoring_agent] Failed: {e}")
                return [{**job, "match_score": 0, "reasoning": "Scoring failed."} for job in jobs_with_skills]


# ---------------------------------------------------------------------------
# Orchestrator: Phase 1 → Phase 2
# ---------------------------------------------------------------------------
def score_jobs_batch(profile: dict, jobs_batch: list[dict]) -> list[dict]:
    """
    Two-phase scoring pipeline:
    1. Extraction Agent reads full descriptions and extracts skills
    2. Scoring Agent scores using extracted data
    """
    # Phase 1: Extract skills from full descriptions
    print(f"  [Phase 1] Extracting skills from {len(jobs_batch)} job descriptions...")
    extraction_map = _extract_skills_batch(jobs_batch)

    # Attach extracted data to each job for Phase 2
    jobs_with_skills = []
    for idx, job in enumerate(jobs_batch):
        job_copy = dict(job)
        job_copy["_extracted"] = extraction_map.get(idx, {
            "required_skills": [],
            "key_responsibilities": [],
            "domain": "Unknown",
            "seniority_signals": "Unknown"
        })
        jobs_with_skills.append(job_copy)

    # Phase 2: Score using extracted skills
    print(f"  [Phase 2] Scoring {len(jobs_batch)} jobs against profile...")
    return _score_batch(profile, jobs_with_skills)


def main(profile: dict, jobs: list[dict], delay_between_calls: float = 1.0) -> list[dict]:
    """
    Main entry point. Scores all jobs using two-phase batching + concurrency.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    scored_jobs = []
    total = len(jobs)
    batch_size = 4
    print(f"[gemini_scorer] Two-phase scoring {total} jobs in batches of {batch_size}...")

    batches = [jobs[i:i + batch_size] for i in range(0, total, batch_size)]

    # Use max_workers=3 to stay within Gemini free-tier limits
    with ThreadPoolExecutor(max_workers=3) as executor:
        future_to_batch = {executor.submit(score_jobs_batch, profile, batch): batch for batch in batches}
        for future in as_completed(future_to_batch):
            try:
                scored_jobs.extend(future.result())
            except Exception as e:
                print(f"[gemini_scorer] Thread error: {e}")

    print(f"[gemini_scorer] Done. All {total} jobs scored.")
    print(f"[gemini_scorer] Scored {len(scored_jobs)} jobs. Raw scores: {[j.get('match_score') for j in scored_jobs]}")
    return scored_jobs


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT))

    profile_path = ROOT / "data" / "profile.json"
    raw_path = ROOT / "data" / "raw_jobs.json"

    if not profile_path.exists() or not raw_path.exists():
        print("Run build_profile.py and search scripts first.")
        sys.exit(1)

    with open(profile_path) as f:
        profile = json.load(f)
    with open(raw_path) as f:
        jobs = json.load(f)

    results = main(profile, jobs[:3])
    for r in results:
        print(f"\n  {r['title']} @ {r['company']}")
        print(f"  Score: {r['match_score']}%")
        print(f"  Reasoning: {r['reasoning']}")
        print(f"  Extracted Skills: {r.get('extracted_skills', [])}")
