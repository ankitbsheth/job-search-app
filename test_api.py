"""Quick test script for the full pipeline via API."""
import httpx
import json

r = httpx.post(
    "http://localhost:8000/api/search",
    json={"profile_name": "Ankit Sheth"},
    timeout=180
)
d = r.json()
print(f"Status: {r.status_code}")
print(f"Raw jobs found: {d.get('raw_job_count', 0)}")
print(f"Filtered (passed threshold): {d.get('filtered_job_count', 0)}")
results = d.get("results", [])
print(f"Results returned: {len(results)}")
print()
for j in results:
    score = j.get("match_score", 0)
    title = j.get("title", "N/A")[:50]
    company = j.get("company", "N/A")[:25]
    loc = j.get("location", "N/A")[:25]
    date = j.get("posted_date", "N/A")
    url = j.get("url", "")[:60]
    print(f"  {score}% | {title} | {company} | {loc} | {date}")
    print(f"       URL: {url}...")
    print()
