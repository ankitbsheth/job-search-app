# Directive 01 — Build Candidate Profile

## Objective
Construct a structured **Master Profile JSON** that represents the candidate's skills, experience, preferences, and job search criteria. This profile is the single source of truth used by all downstream directives.

---

## Inputs

| Input | Source | Required |
|---|---|---|
| Resume file (PDF or DOCX) | Uploaded by user via frontend | Optional if `use_placeholder=true` |
| Criteria form data | Submitted via frontend form | Required |
| `data/placeholder_profile.json` | Pre-built placeholder | Used when `use_placeholder=true` |

---

## Scripts to Run

1. **If `use_placeholder = false`:**
   - Run `execution/parse_resume.py` with the uploaded file path
   - Run `execution/build_profile.py` with the extracted text + form criteria
2. **If `use_placeholder = true`:**
   - Load `data/placeholder_profile.json` directly
   - Merge any criteria overrides from the form (location, salary, etc.)

---

## Expected Output

File: `data/profile.json`

```json
{
  "name": "string",
  "current_title": "string",
  "years_experience": 8,
  "skills": ["Agile", "Jira", "..."],
  "industries": ["Healthcare", "Pharmacy"],
  "certifications": ["CSPO"],
  "target_titles": ["Product Owner", "Senior Product Manager"],
  "seniority": ["Mid", "Senior"],
  "salary_min": 120000,
  "salary_max": 160000,
  "location": "Toronto, ON",
  "radius_km": 50,
  "work_mode": ["Hybrid", "Remote"],
  "dealbreakers": [],
  "education": "string",
  "source": "resume | placeholder"
}
```

---

## Edge Cases

| Scenario | Handling |
|---|---|
| Resume has no dedicated skills section | Extract skills from job history bullet points |
| Salary not provided in form | Leave `salary_min` / `salary_max` as `null` (do not score salary dimension) |
| Resume is corrupt or unreadable | Return error to orchestrator; prompt user to re-upload |
| Gemini extraction fails | Retry once, then fall back to form-only profile |
| `use_placeholder = true` + form has location override | Merge: form values override placeholder values |

---

## Success Criteria
- `data/profile.json` exists and is valid JSON
- Contains at minimum: `target_titles`, `skills`, `location`, `work_mode`, `seniority`
- Orchestrator confirms profile before proceeding to Directive 02
