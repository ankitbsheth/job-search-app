# Directive 04 — Render Output and Export

## Objective
Serve the scored and filtered job results to the frontend results table and provide export options (CSV download). This is the final stage of the pipeline.

---

## Inputs

| Input | Source |
|---|---|
| `data/results.json` | Output from Directive 03 |

---

## Scripts to Run

1. FastAPI serves `data/results.json` via `GET /api/results` to the frontend
2. *(Optional)* `execution/export_results.py` — triggered by user clicking "Export CSV"

---

## Frontend Output Table

The results table must display the following columns for each job:

| Column | Source Field | Notes |
|---|---|---|
| Match % | `match_score` | Color-coded badge: green ≥85, amber 65–84 |
| Job Title | `title` | Clickable link → opens `url` in new tab |
| Company | `company` | Plain text |
| Location | `location` + `work_mode` | e.g., "Toronto, ON · Hybrid" |
| Salary | `salary_display` | "N/A" if not listed |
| Source | `source` | LinkedIn or Indeed badge/icon |
| Posted | `posted_date` | Display as relative ("2 days ago") |
| Reasoning | `reasoning` | Collapsed by default; expand on row click |
| Strengths | `strengths` | Green tags; shown in expanded row |
| Skill Gaps | `skill_gaps` | Red/orange tags; shown in expanded row |
| Apply | `url` | "Apply" button → opens link in new tab |

---

## Frontend Interactions

- **Sort**: by Match %, Date Posted, Salary (ascending/descending)
- **Filter**: by Source (LinkedIn / Indeed), Work Mode (Hybrid / Remote / On-site)
- **Expand row**: click any row to show Reasoning, Strengths, Skill Gaps
- **Export CSV**: downloads all displayed results as `job_results.csv`
- **Stats bar**: shows "X jobs found · Y passed 65% threshold"

---

## Export Format (CSV)

Columns: `match_score, title, company, location, work_mode, salary, source, posted_date, url, reasoning, strengths, skill_gaps`

---

## Edge Cases

| Scenario | Handling |
|---|---|
| `results.json` is empty | Show empty state: "No jobs matched your criteria." with suggestion to broaden search |
| `results.json` does not exist | Show: "Run a search to see results" |
| Salary not available | Display "Not Listed" in salary column |
| Very long reasoning | Truncate to 3 lines in collapsed view; show full on expand |

---

## Success Criteria
- Results table renders with correct data from `results.json`
- Match % badges are correctly color-coded
- Row expand/collapse works for all rows
- Sort and filter controls work correctly
- Export CSV downloads a valid, properly formatted file
