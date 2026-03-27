"""
execution/filter_jobs.py
-------------------------
Layer 3 — Execution Script

Filters scored jobs to only include those with match_score > 65.
Sorts results descending by match_score.
Writes output to data/results.json.

Input : list of scored job dicts (with match_score field)
Output: filtered, sorted list written to data/results.json

Usage (standalone):
    python execution/filter_jobs.py
"""

import json
import os
from pathlib import Path

ROOT = Path(__file__).parent.parent
# Vercel Compatibility
IS_VERCEL = os.getenv("VERCEL") == "1"
DATA_DIR = Path("/tmp/data") if IS_VERCEL else ROOT / "data"

DATA_DIR.mkdir(exist_ok=True, parents=True)

MATCH_THRESHOLD = 65  # Only jobs scoring above this are included


def filter_and_sort(scored_jobs: list[dict], threshold: float = MATCH_THRESHOLD) -> list[dict]:
    """
    Filters jobs by match_score and sorts descending.
    Returns only jobs that passed the threshold.
    """
    passed = [job for job in scored_jobs if job.get("match_score", 0) > threshold]
    passed.sort(key=lambda j: j.get("match_score", 0), reverse=True)
    return passed


def main(scored_jobs: list[dict] = None) -> list[dict]:
    """
    Main entry point.
    Loads scored jobs if not passed directly, applies filter, writes results.
    """
    # If not passed directly, try loading from a scored intermediary file
    if scored_jobs is None:
        scored_path = DATA_DIR / "scored_jobs.json"
        if scored_path.exists():
            with open(scored_path) as f:
                scored_jobs = json.load(f)
        else:
            raise FileNotFoundError(
                "No scored jobs provided and data/scored_jobs.json not found."
            )

    total = len(scored_jobs)
    results = filter_and_sort(scored_jobs)
    passed = len(results)

    print(f"[filter_jobs] {passed}/{total} jobs passed the {MATCH_THRESHOLD}% threshold.")

    if results:
        top = results[0]
        print(f"[filter_jobs] Top match: {top['title']} @ {top['company']} ({top['match_score']}%)")

    output_path = DATA_DIR / "results.json"
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"[filter_jobs] Results saved to {output_path}")
    return results


if __name__ == "__main__":
    results = main()
    print(f"\n--- {len(results)} jobs passed the 65% threshold ---")
    for job in results:
        score = job.get("match_score", 0)
        label = "🟢" if score >= 90 else "🟡"
        print(f"  {label} {score}% | {job['title']} @ {job['company']} ({job['source']})")
