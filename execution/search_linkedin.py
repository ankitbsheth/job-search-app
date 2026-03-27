"""
execution/search_linkedin.py
----------------------------
Layer 3 — Execution Script

Searches LinkedIn for job listings matching the candidate profile.

LIVE MODE: Calls Google Jobs via SerpAPI (requires SERPAPI_KEY in .env)
If SERPAPI_KEY is not set or the search fails, returns an empty list.

Input : data/profile.json
Output: list of job dicts (returned, not written to file — deduplicate.py merges both sources)

Usage (standalone):
    python execution/search_linkedin.py
"""

import json
import os
import re
from pathlib import Path
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")


def _parse_relative_date(text: str) -> str:
    """
    Converts SerpAPI relative dates like '17 days ago', '4 hours ago'
    into ISO date strings like '2026-03-06'.
    Returns empty string if unparsable.
    """
    if not text:
        return ""
    text = text.strip().lower()
    now = datetime.now(timezone.utc)
    match = re.match(r"(\d+)\s+(second|minute|hour|day|week|month|year)s?\s+ago", text)
    if match:
        amount = int(match.group(1))
        unit = match.group(2)
        if unit == "second":
            dt = now - timedelta(seconds=amount)
        elif unit == "minute":
            dt = now - timedelta(minutes=amount)
        elif unit == "hour":
            dt = now - timedelta(hours=amount)
        elif unit == "day":
            dt = now - timedelta(days=amount)
        elif unit == "week":
            dt = now - timedelta(weeks=amount)
        elif unit == "month":
            dt = now - timedelta(days=amount * 30)
        elif unit == "year":
            dt = now - timedelta(days=amount * 365)
        else:
            return ""
        return dt.strftime("%Y-%m-%d")
    # Handle "just now", "just posted"
    if "just" in text or "now" in text:
        return now.strftime("%Y-%m-%d")
    return ""


def _is_location_relevant(job_location: str, profile_location: str) -> bool:
    """
    Basic location relevance filter.
    Returns True if the job is in the same metro area, remote/anywhere, or country.
    """
    if not job_location:
        return True  # Keep if no location data
    job_loc = job_location.lower().strip()
    profile_loc = profile_location.lower().strip()

    # Always keep remote/anywhere jobs
    if any(kw in job_loc for kw in ["remote", "anywhere", "work from home"]):
        return True

    # Extract city from profile (e.g. "toronto" from "Toronto, ON")
    profile_city = profile_loc.split(",")[0].strip()

    # Check if profile city appears in job location
    if profile_city in job_loc:
        return True

    # Check if same province/state
    profile_parts = [p.strip() for p in profile_loc.split(",")]
    job_parts = [p.strip() for p in job_loc.split(",")]
    if len(profile_parts) >= 2 and len(job_parts) >= 2:
        if profile_parts[1].lower() == job_parts[1].lower():
            return True

    # Check if "Canada" is in both
    if "canada" in job_loc and "canada" in profile_loc:
        return True

    return False


def _get_live_jobs(profile: dict) -> list[dict]:
    """
    Calls Google Jobs via SerpAPI with LinkedIn-flavoured queries.
    Uses profile['search_phrases'] for skill+domain-based queries.
    """
    import httpx

    api_key = os.getenv("SERPAPI_KEY")
    search_terms = profile.get("target_titles", [])[:4]
    if not search_terms:
        search_terms = ["Jobs"]
    profile_location = profile.get("location", "Remote")

    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _fetch_term(term):
        params = {
            "engine": "google_jobs",
            "q": f'"{term}" "{profile_location}" LinkedIn',
            "radius": str(profile.get("radius_km", 50)),
            "fromage": "21",  # Only jobs from last 21 days
            "api_key": api_key,
        }
        response = httpx.get("https://serpapi.com/search", params=params, timeout=30.0)
        response.raise_for_status()
        raw = response.json()

        local_jobs = []
        for item in raw.get("jobs_results", []):
            job_location = item.get("location", "")

            # Skip jobs outside the profile's location radius
            if not _is_location_relevant(job_location, profile_location):
                continue

            # Parse the relative date into ISO format
            raw_date = item.get("detected_extensions", {}).get("posted_at", "")
            iso_date = _parse_relative_date(raw_date)

            # Extract salary from detected_extensions if available
            salary_text = item.get("detected_extensions", {}).get("salary", "")
            if not salary_text:
                # Try extracting from description
                desc = item.get("description", "")
                salary_match = re.search(r"\$[\d,]+(?:\s*[-–]\s*\$[\d,]+)?(?:\s*(?:per|/)\s*(?:year|yr|annum|hour|hr))?", desc)
                salary_text = salary_match.group(0) if salary_match else ""

            local_jobs.append({
                "id": f"li_{item.get('job_id', '')}",
                "title": item.get("title", ""),
                "company": item.get("company_name", ""),
                "location": job_location,
                "work_mode": "Remote" if "remote" in job_location.lower() else "Unknown",
                "salary_min": None,
                "salary_max": None,
                "salary_display": salary_text if salary_text else "Not Listed",
                "description": item.get("description", ""),
                "skills_required": [],
                "seniority": "",
                "posted_date": iso_date,
                "url": item.get("share_link") or (item.get("apply_options", [{}])[0].get("link") if item.get("apply_options") else ""),
                "source": "linkedin",
            })
        return local_jobs

    jobs = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(_fetch_term, term) for term in search_terms[:4]]
        for future in as_completed(futures):
            try:
                jobs.extend(future.result())
            except Exception as e:
                print(f"[search_linkedin] Thread error for term: {e}")

    return jobs


def main(profile: dict = None) -> list[dict]:
    """
    Main entry point.
    Returns a list of job dicts from LinkedIn via live Google Jobs search.
    Returns an empty list if SERPAPI_KEY is not set or search fails.
    """
    if profile is None:
        profile_path = ROOT / "data" / "profile.json"
        if profile_path.exists():
            with open(profile_path) as f:
                profile = json.load(f)
        else:
            profile = {}

    api_key = os.getenv("SERPAPI_KEY")

    if api_key:
        print("[search_linkedin] SERPAPI_KEY found — running live search...")
        try:
            jobs = _get_live_jobs(profile)
            print(f"[search_linkedin] Found {len(jobs)} live jobs from LinkedIn.")
            return jobs
        except Exception as e:
            print(f"[search_linkedin] Live search failed: {e}")

    print("[search_linkedin] No SERPAPI_KEY set — returning empty list.")
    return []


if __name__ == "__main__":
    result = main()
    print(json.dumps(result, indent=2))
