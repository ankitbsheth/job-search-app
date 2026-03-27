"""
execution/export_results.py
----------------------------
Layer 3 — Execution Script

Exports the filtered job results to a CSV file for download or sharing.

Input : data/results.json
Output: data/job_results.csv

Usage (standalone):
    python execution/export_results.py
"""

import csv
import json
import os
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent.parent
# Vercel Compatibility
IS_VERCEL = os.getenv("VERCEL") == "1"
DATA_DIR = Path("/tmp/data") if IS_VERCEL else ROOT / "data"

# Ensure DATA_DIR exists
DATA_DIR.mkdir(exist_ok=True, parents=True)


def format_list(items: list) -> str:
    """Formats a list as a semicolon-separated string for CSV."""
    if not items:
        return ""
    return "; ".join(str(i) for i in items)


def main(results: list[dict] = None) -> str:
    """
    Main entry point.
    Writes results to CSV. Returns the output file path as a string.
    """
    if results is None:
        results_path = DATA_DIR / "results.json"
        if not results_path.exists():
            raise FileNotFoundError("data/results.json not found. Run the full pipeline first.")
        with open(results_path) as f:
            results = json.load(f)

    if not results:
        print("[export_results] No results to export.")
        return ""

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = DATA_DIR / f"job_results_{timestamp}.csv"

    fieldnames = [
        "match_score",
        "title",
        "company",
        "location",
        "work_mode",
        "salary_display",
        "seniority",
        "source",
        "posted_date",
        "url",
        "reasoning",
        "strengths",
        "skill_gaps",
    ]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for job in results:
            row = {
                **job,
                "strengths": format_list(job.get("strengths", [])),
                "skill_gaps": format_list(job.get("skill_gaps", [])),
            }
            writer.writerow(row)

    print(f"[export_results] Exported {len(results)} jobs to {output_path}")
    return str(output_path)


if __name__ == "__main__":
    path = main()
    print(f"CSV saved at: {path}")
