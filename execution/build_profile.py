"""
execution/build_profile.py
--------------------------
Layer 3 — Execution Script

Builds the Master Profile JSON by:
1. Loading a named profile from data/{profile_name}.json
   OR parsing a resume and extracting with Gemini
2. Merging with any criteria overrides from the form
3. Generating Gemini-powered search phrases (skills+domain based, not title-based)

Writes output to: data/profile.json

Usage (standalone):
    python execution/build_profile.py --profile "profile_name"
    python execution/build_profile.py --profile "Kanika Bansal"
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
# Vercel Compatibility
IS_VERCEL = os.getenv("VERCEL") == "1"
DEFAULT_PROFILES_DIR = ROOT / "data"
DEFAULT_DATA_DIR = Path("/tmp/data") if IS_VERCEL else ROOT / "data"

DEFAULT_DATA_DIR.mkdir(exist_ok=True, parents=True)


def list_available_profiles(profiles_dir: Path = DEFAULT_PROFILES_DIR) -> list[str]:
    """Returns a list of available profile names (filenames without .json)."""
    return [f.stem for f in profiles_dir.glob("*.json")
            if f.stem not in ("profile", "raw_jobs", "scored_jobs", "results")
            and not f.stem.startswith("job_results")]


def load_named_profile(profile_name: str, profiles_dir: Path = DEFAULT_PROFILES_DIR) -> dict:
    """Load a named profile JSON from data/{profile_name}.json."""
    profile_path = profiles_dir / f"{profile_name}.json"
    if not profile_path.exists():
        available = list_available_profiles(profiles_dir)
        raise FileNotFoundError(
            f"Profile '{profile_name}' not found. Available: {available}"
        )
    with open(profile_path, "r") as f:
        profile = json.load(f)
    print(f"[build_profile] Loaded profile: {profile_name}")
    return profile


def extract_profile_from_resume(resume_text: str) -> dict:
    """Uses Gemini to extract structured profile data from resume text."""
    import httpx
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY not found in .env")

    prompt = f"""
You are a resume parser. Extract structured information from the resume text below.
Return ONLY valid JSON with no markdown, no explanation, exactly this structure:

{{
  "name": "candidate full name",
  "current_title": "most recent job title",
  "years_experience": <integer, total years of professional experience>,
  "skills": ["skill1", "skill2", ...],
  "industries": ["industry1", "industry2", ...],
  "certifications": ["cert1", ...],
  "education": "highest degree and field",
  "target_titles": [],
  "seniority": [],
  "salary_min": null,
  "salary_max": null,
  "location": null,
  "radius_km": 50,
  "work_mode": [],
  "must_have_skills": [],
  "nice_to_have_skills": [],
  "dealbreakers": []
}}

If a field cannot be determined, use null for strings, 0 for integers, [] for arrays.

RESUME TEXT:
{resume_text[:4000]}
"""
    print("[build_profile] Calling Gemini via REST API to extract resume data...")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}
    }

    with httpx.Client(timeout=60.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        text_response = data["candidates"][0]["content"]["parts"][0]["text"]
        extracted = json.loads(text_response)

    print(f"[build_profile] Extracted: {extracted.get('name')}, "
          f"{len(extracted.get('skills', []))} skills found.")
    return extracted


def generate_search_phrases(profile: dict) -> list[str]:
    """
    Calls Gemini via REST API to generate target job search phrases.
    Returns a list of 5 phrases, falls back to target_titles if Gemini fails.
    """
    import httpx
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("[build_profile] No Gemini key — falling back to target_titles for search phrases.")
        return profile.get("target_titles", [])[:5]

    skills_summary = ", ".join(profile.get("skills", [])[:12])
    industries = ", ".join(profile.get("industries", []))
    target_titles = ", ".join(profile.get("target_titles", []))

    prompt = f"""
You are a job search strategist. Generate exactly 5 job search phrases for a candidate.

RULES:
- Do NOT restrict to specific job titles. Think about what this person DOES.
- Phrases should capture the intersection of their skills, domain, and target roles.
- Each phrase should be 2-5 words. Specific enough to be useful, broad enough to catch varied role names.
- Think like a recruiter: what would they search to find someone like this?
- Mix functional skills with domain/industry terms.
- Return ONLY a JSON array of 5 strings. No explanation, no markdown.

CANDIDATE:
- Current role: {profile.get('current_title', 'N/A')}
- Key skills (Top 12): {skills_summary}
- Industries: {industries}
- Location: {profile.get('location', 'Remote')}
- Target Titles: {target_titles}

Example output format (replace with real phrases):
["agile product management healthcare", "digital product owner pharmacy", "scrum backlog stakeholder Toronto", "product roadmap SaaS", "business analyst product healthcare"]
"""

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            text_response = data["candidates"][0]["content"]["parts"][0]["text"]
            phrases = json.loads(text_response)

        # Validate it's a list of strings
        if isinstance(phrases, list) and all(isinstance(p, str) for p in phrases):
            print(f"[build_profile] Generated {len(phrases)} search phrases (via REST): {phrases}")
            return phrases
        raise ValueError("Unexpected format from Gemini")
    except Exception as e:
        print(f"[build_profile] Search phrase generation failed: {e}. Using target_titles.")
        return profile.get("target_titles", [])[:5]


def merge_with_criteria(base_profile: dict, criteria: dict) -> dict:
    """
    Merges a base profile with user-supplied criteria overrides from the form.
    Form values take priority over the profile file values.
    """
    profile = base_profile.copy()

    # Filter out empty strings from list fields before merging
    def clean_list(val):
        if isinstance(val, list):
            return [v for v in val if v and str(v).strip()]
        return val

    for key in ["must_have_skills", "nice_to_have_skills", "certifications",
                "target_titles", "dealbreakers", "work_mode", "seniority"]:
        if key in profile:
            profile[key] = clean_list(profile[key])

    overrideable = [
        "target_titles", "seniority", "salary_min", "salary_max",
        "location", "radius_km", "work_mode", "dealbreakers",
        "must_have_skills", "nice_to_have_skills"
    ]
    for field in overrideable:
        val = criteria.get(field)
        if val is not None:
            profile[field] = clean_list(val) if isinstance(val, list) else val

    # Merge must_have_skills into main skills list
    if profile.get("must_have_skills"):
        existing = set(profile.get("skills", []))
        for skill in profile["must_have_skills"]:
            existing.add(skill)
        profile["skills"] = list(existing)

    return profile


def main(
    profile_name: str = None,
    resume_text: str = None,
    criteria: dict = None,
    profiles_dir: Path = DEFAULT_PROFILES_DIR,
    output_dir: Path = DEFAULT_DATA_DIR,
) -> dict:
    """
    Main entry point. Builds and saves the master profile to output_dir/profile.json.
    Returns the profile dict (including generated search_phrases).

    Args:
        profile_name: Name of the profile JSON in profiles_dir/ (e.g. "profile_name").
        resume_text:  Raw resume text (used only when profile_name is None).
        criteria:     Form criteria to override profile fields.
        profiles_dir: Directory to read pre-defined profiles from.
        output_dir:   Directory to write the generated profile.json to.
    """
    criteria = criteria or {}

    if profile_name:
        base_profile = load_named_profile(profile_name, profiles_dir)
    elif resume_text:
        base_profile = extract_profile_from_resume(resume_text)
    else:
        # Auto-select first available profile if nothing specified
        available = list_available_profiles(profiles_dir)
        if not available:
            raise FileNotFoundError(f"No profile files found in {profiles_dir} folder.")
        base_profile = load_named_profile(available[0], profiles_dir)
        print(f"[build_profile] Auto-selected profile: {available[0]}")

    profile = merge_with_criteria(base_profile, criteria)

    # Generate search phrases (skills + domain based, not title restricted)
    profile["search_phrases"] = generate_search_phrases(profile)
    profile["source"] = "named_profile" if profile_name else "resume"

    output_path = output_dir / "profile.json"
    with open(output_path, "w") as f:
        json.dump(profile, f, indent=2)

    print(f"[build_profile] Master profile saved -> {output_path}")
    return profile


if __name__ == "__main__":
    profile_name = None
    for i, arg in enumerate(sys.argv[1:]):
        if arg == "--profile" and i + 1 < len(sys.argv[1:]):
            profile_name = sys.argv[i + 2]
            break

    result = main(profile_name=profile_name)
    print(json.dumps(result, indent=2))
