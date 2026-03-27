"""
execution/deduplicate_jobs.py
------------------------------
Layer 3 — Execution Script

Merges job listings from LinkedIn and Indeed:
1. Removes duplicates WITHIN each source (same job returned by multiple search phrases)
2. Removes duplicates ACROSS sources (same job on LinkedIn + Indeed)
3. Filters out jobs posted more than 30 days ago

If the same job appears on both platforms, the richer record is kept
(preference: the one with salary data or longer description).

Input : two lists of job dicts
Output: deduplicated + date-filtered combined list → data/raw_jobs.json

Usage (standalone):
    python execution/deduplicate_jobs.py
"""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
# Vercel Compatibility
IS_VERCEL = os.getenv("VERCEL") == "1"
DATA_DIR = Path("/tmp/data") if IS_VERCEL else ROOT / "data"

DATA_DIR.mkdir(exist_ok=True, parents=True)

DATE_CUTOFF = 21  # Jobs older than this are excluded


def _similarity_key(job: dict) -> str:
    """Create a normalized key for fuzzy comparison."""
    company = job.get("company", "").lower().strip()
    title = job.get("title", "").lower().strip()
    # Remove common noise words that cause false mismatches
    for noise in ["senior", "sr.", "jr.", "junior", "lead", "–", "-", "|"]:
        title = title.replace(noise, "").strip()
    return f"{company}::{title}"


def filter_by_date(jobs: list[dict], cutoff_days: int = 21) -> list[dict]:
    """
    Removes jobs posted more than `cutoff_days` days ago.
    Jobs with no posted_date are kept (we can't exclude what we can't verify).
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=cutoff_days)
    kept = []
    removed = 0
    for job in jobs:
        date_str = job.get("posted_date", "")
        if not date_str:
            kept.append(job)  # No date — keep by default
            continue
        try:
            posted = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            if posted.tzinfo is None:
                posted = posted.replace(tzinfo=timezone.utc)
            if posted >= cutoff:
                kept.append(job)
            else:
                removed += 1
        except (ValueError, TypeError):
            kept.append(job)  # Unparseable date — keep by default
    if removed:
        print(f"[deduplicate] Removed {removed} job(s) older than {cutoff_days} days.")
    return kept


def deduplicate(linkedin_jobs: list[dict], indeed_jobs: list[dict]) -> list[dict]:
    """
    Merges and deduplicates job lists using fuzzy title+company matching.
    Works across both sources. Returns a single deduplicated list.
    """
    try:
        from rapidfuzz import fuzz
        use_fuzzy = True
    except ImportError:
        print("[deduplicate] rapidfuzz not installed — using exact matching. "
              "Run: pip install rapidfuzz")
        use_fuzzy = False

    all_jobs = linkedin_jobs + indeed_jobs
    kept = []
    seen_keys = []

    for job in all_jobs:
        candidate_key = _similarity_key(job)
        is_duplicate = False

        for seen_key in seen_keys:
            if use_fuzzy:
                score = fuzz.token_sort_ratio(candidate_key, seen_key)
                if score > 65:
                    is_duplicate = True
                    break
            else:
                if candidate_key == seen_key:
                    is_duplicate = True
                    break

        if not is_duplicate:
            kept.append(job)
            seen_keys.append(candidate_key)
        else:
            # Prefer the record with salary data or longer description
            for i, kept_job in enumerate(kept):
                existing_key = _similarity_key(kept_job)
                match_score = fuzz.token_sort_ratio(candidate_key, existing_key) if use_fuzzy else (100 if candidate_key == existing_key else 0)
                if match_score > 65:
                    if job.get("salary_min") and not kept_job.get("salary_min"):
                        kept[i] = job
                    elif len(job.get("description", "")) > len(kept_job.get("description", "")):
                        kept[i]["description"] = job["description"]
                    break

    return kept


def main(linkedin_jobs: list[dict] = None, indeed_jobs: list[dict] = None) -> list[dict]:
    """
    Main entry point.
    1. Deduplicates within and across sources
    2. Filters out jobs older than 30 days
    3. Writes result to data/raw_jobs.json
    Returns deduplicated + filtered list.
    """
    linkedin_jobs = linkedin_jobs or []
    indeed_jobs = indeed_jobs or []

    print(f"[deduplicate] Merging {len(linkedin_jobs)} LinkedIn + {len(indeed_jobs)} Indeed jobs...")
    deduped = deduplicate(linkedin_jobs, indeed_jobs)
    print(f"[deduplicate] After dedup: {len(deduped)} unique jobs.")

    # Apply 30-day date filter
    filtered = filter_by_date(deduped, cutoff_days=30)
    print(f"[deduplicate] After 30-day filter: {len(filtered)} jobs.")

    output_path = DATA_DIR / "raw_jobs.json"
    with open(output_path, "w") as f:
        json.dump(filtered, f, indent=2)

    print(f"[deduplicate] Saved {len(filtered)} jobs -> {output_path}")
    return filtered


if __name__ == "__main__":
    # For standalone testing, load mock data from both search scripts
    import sys
    sys.path.insert(0, str(ROOT))
    from execution.search_linkedin import main as search_linkedin
    from execution.search_indeed import main as search_indeed

    li_jobs = search_linkedin()
    in_jobs = search_indeed()
    result = main(li_jobs, in_jobs)
    print(f"\nTotal unique jobs: {len(result)}")
    for j in result:
        print(f"  [{j['source']}] {j['title']} @ {j['company']}")
