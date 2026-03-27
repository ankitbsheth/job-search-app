# Directive 03 — Score Jobs and Apply Threshold Filter

## Objective
Score every raw job listing against the candidate's master profile using Gemini. Only jobs scoring **>65** are passed to the output. This directive uses a **skills-first, responsibilities-first** scoring model. Salary and years of experience are deliberately excluded from scoring — they are shown in the UI for reference only.

---

## Inputs

| Input | Source |
|---|---|
| `data/profile.json` | Output from Directive 01 |
| `data/raw_jobs.json` | Output from Directive 02 |

---

## Scripts to Run (in order)

1. `execution/gemini_scorer.py` — scores each job 0–100
2. `execution/filter_jobs.py` — applies >65 threshold, sorts descending

---

## Scoring Model

### Dimensions and Weights

| Dimension | Weight | What Gemini Evaluates |
|---|---|---|
| Skills Match | **40%** | Overlap between candidate skills and job required skills |
| Responsibilities Fit | **30%** | Do the day-to-day duties match what the candidate actually does? |
| Domain / Industry Fit | **20%** | Does the job's industry/domain align with candidate's background? |
| Location & Work Mode | **10%** | Location + remote/hybrid vs. candidate preferences |

> **Intentionally excluded:** Salary alignment and years of experience. These are soft factors that should not disqualify a strong skills/responsibilities match. They are shown in the output table for reference.

### Why This Model

- A candidate with the right skills and domain can step into many roles regardless of the exact title
- Day-to-day responsibilities are a stronger signal of fit than seniority labels
- Removing salary from scoring prevents penalizing jobs that simply don't list a salary

### Score Interpretation

| Score | Label | Colour |
|---|---|---|
| 90–100 | Excellent | 🟢 Green |
| 65–84 | Strong | 🟡 Amber |
| < 65 | Filtered out | Not shown |

---

## Expected Output

File: `data/results.json`

```json
[
  {
    "match_score": 91,
    "reasoning": "Strong skills alignment: 8/10 required skills match. Responsibilities (backlog ownership, stakeholder management, sprint facilitation) closely mirror candidate's day-to-day work. Healthcare domain is a direct match. Hybrid Toronto role fits preferences.",
    "strengths": ["Skills overlap (80%)", "Healthcare domain match", "Hybrid Toronto"],
    "skill_gaps": ["Financial domain experience"]
  }
]
```

---

## Scoring Prompt Contract

Gemini receives the full profile + full job description and returns **strict JSON only**:

```json
{
  "match_score": <integer 0-100>,
  "reasoning": "<2-3 specific sentences>",
  "strengths": ["<strength 1>", "..."],
  "skill_gaps": ["<gap 1>", "..."]
}
```

---

## Edge Cases

| Scenario | Handling |
|---|---|
| Gemini returns malformed JSON | Retry once; if still malformed, assign score=0 (excluded) |
| Job description is very short | Weight skills_match more heavily |
| No jobs pass threshold | Return empty result with message to broaden criteria |
| Gemini API quota exceeded | Return partial results scored so far |

---

## Success Criteria
- `data/results.json` exists
- All entries have `match_score > 65`
- All entries have a meaningful, non-empty `reasoning` field
- Results sorted by `match_score` descending
