/**
 * frontend/app.js
 * ----------------
 * Client-side logic for the Job Search App.
 * Handles: search orchestration, table rendering, sort/filter, expand/collapse, CSV export.
 */

const API_BASE = ""; // Use relative paths for Vercel/Production

// ── Global state ──────────────────────────────────────────────────────────────
let allResults = [];
let currentSort = { field: "match_score", dir: "desc" };

// ── Tags Input ────────────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  checkApiHealth();
  loadProfiles();
});

// ── Load Profiles from API ────────────────────────────────────────────────────
async function loadProfiles() {
  try {
    const res = await fetch(`${API_BASE}/api/profiles`);
    const data = await res.json();
    const select = document.getElementById("profile-select");
    select.innerHTML = "";

    if (!data.profiles || data.profiles.length === 0) {
      select.innerHTML = '<option value="" disabled selected>No profiles found in data/</option>';
      return;
    }

    data.profiles.forEach((name, i) => {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      if (i === 0) opt.selected = true;
      select.appendChild(opt);
    });

    console.log(`[app] ${data.profiles.length} profiles loaded:`, data.profiles);
  } catch (err) {
    const select = document.getElementById("profile-select");
    if (select) select.innerHTML = '<option value="">Server offline</option>';
  }
}

function setupTagsInput(inputId, containerId) {
  const input = document.getElementById(inputId);
  if (!input) return;
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      const val = input.value.trim().replace(/,$/, "");
      if (val) {
        addTag(containerId, val);
        input.value = "";
      }
    } else if (e.key === "Backspace" && !input.value) {
      const container = document.getElementById(containerId);
      const tags = container.querySelectorAll(".tag");
      if (tags.length > 0) tags[tags.length - 1].remove();
    }
  });
}

function addTag(containerId, value) {
  const container = document.getElementById(containerId);
  const input = container.querySelector(".tags-input");
  // Prevent duplicate tags
  const existing = [...container.querySelectorAll(".tag")].map((t) => t.dataset.value);
  if (existing.includes(value)) return;
  const tag = document.createElement("span");
  tag.className = "tag";
  tag.dataset.value = value;
  tag.innerHTML = `${escapeHtml(value)} <span class="tag-remove" onclick="removeTag(this)">×</span>`;
  container.insertBefore(tag, input);
}

function removeTag(el) {
  el.closest(".tag").remove();
}

function getTagValues(containerId) {
  return [...document.querySelectorAll(`#${containerId} .tag`)].map(
    (t) => t.dataset.value
  );
}

// ── Toggle Pills ──────────────────────────────────────────────────────────────
function togglePill(checkbox) {
  const pill = checkbox.closest(".checkbox-pill");
  if (checkbox.checked) {
    pill.classList.add("checked");
  } else {
    pill.classList.remove("checked");
  }
}

function getCheckedPillValues(groupSelector) {
  return [...document.querySelectorAll(`${groupSelector} input:checked`)].map(
    (cb) => cb.value
  );
}

// ── Salary Display ────────────────────────────────────────────────────────────
// Function removed as salary UI is gone

// ── API Health Check ──────────────────────────────────────────────────────────
async function checkApiHealth() {
  try {
    const res = await fetch(`${API_BASE}/api/health`);
    const data = await res.json();
    if (data.status === "ok") {
      setStatus("ready", "Server ready");
      if (!data.gemini_key_set) {
        setStatus("warn", "⚠ Gemini key not set");
      }
    }
  } catch {
    setStatus("error", "Server offline — start uvicorn");
  }
}

function setStatus(type, text) {
  const dot = document.getElementById("status-dot");
  const textEl = document.getElementById("status-text");
  textEl.textContent = text;
  dot.style.background =
    type === "ready" ? "var(--green)" :
      type === "warn" ? "var(--amber)" :
        "var(--red)";
  dot.style.boxShadow =
    type === "ready" ? "0 0 6px var(--green)" :
      type === "warn" ? "0 0 6px var(--amber)" :
        "0 0 6px var(--red)";
}

// ── Main Search ───────────────────────────────────────────────────────────────
async function runSearch() {
  const btn = document.getElementById("search-btn");
  const btnText = document.getElementById("btn-text");

  // Build criteria payload — everything comes directly from the profile JSON now
  const selectedProfile = document.getElementById("profile-select").value;
  const criteria = {
    profile_name: selectedProfile || null,
  };

  if (!selectedProfile) {
    setStatus("warn", "No profile selected");
    showErrorState("Please select a profile before running the search.");
    btn.disabled = false;
    btnText.textContent = "Run Job Search";
    return;
  }

  // UI: loading state
  btn.disabled = true;
  btnText.textContent = "Searching...";
  setStatus("warn", "Running search...");
  showLoadingState();
  animateLoadingSteps();

  try {
    const res = await fetch(`${API_BASE}/api/search`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(criteria),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Server error");
    }

    const data = await res.json();
    allResults = data.results || [];

    // Update stats
    document.getElementById("stat-raw").textContent = data.raw_job_count || 0;
    document.getElementById("stat-filtered").textContent = data.filtered_job_count || 0;
    document.getElementById("stat-top").textContent =
      allResults.length > 0 ? `${allResults[0].match_score}%` : "—";

    hideLoadingState();
    showResults();
    renderTable();
    setStatus("ready", `Done · ${allResults.length} matches found`);
  } catch (err) {
    hideLoadingState();
    showErrorState(err.message);
    setStatus("error", `Error: ${err.message}`);
  } finally {
    btn.disabled = false;
    btnText.textContent = "Run Job Search";
  }
}

// ── Loading Steps Animation ───────────────────────────────────────────────────
let loadingInterval;
function animateLoadingSteps() {
  const steps = ["step-1", "step-2", "step-3", "step-4", "step-5"];
  const icons = [
    ["🔵", "✅"],
    ["🔵", "✅"],
    ["🔵", "✅"],
    ["🔵", "✅"],
    ["🔵", "✅"],
  ];
  let current = 0;

  // Reset all
  steps.forEach((id, i) => {
    const el = document.getElementById(id);
    if (el) {
      el.classList.remove("active", "done");
      el.querySelector(".loading-step-icon").textContent = "⚪";
    }
  });

  loadingInterval = setInterval(() => {
    if (current < steps.length) {
      if (current > 0) {
        const prev = document.getElementById(steps[current - 1]);
        if (prev) {
          prev.classList.remove("active");
          prev.classList.add("done");
          prev.querySelector(".loading-step-icon").textContent = "✅";
        }
      }
      const cur = document.getElementById(steps[current]);
      if (cur) {
        cur.classList.add("active");
        cur.querySelector(".loading-step-icon").textContent = "🔵";
      }
      current++;
    } else {
      clearInterval(loadingInterval);
    }
  }, 2500); // Animate one step every 2.5s (matches typical Gemini scoring time per job)
}

// ── Show / Hide States ────────────────────────────────────────────────────────
function showLoadingState() {
  document.getElementById("empty-state").style.display = "none";
  document.getElementById("results-wrap").style.display = "none";
  document.getElementById("stats-bar").style.display = "none";
  document.getElementById("controls-row").style.display = "none";
  document.getElementById("loading-state").classList.add("visible");
}

function hideLoadingState() {
  clearInterval(loadingInterval);
  document.getElementById("loading-state").classList.remove("visible");
}

function showResults() {
  document.getElementById("stats-bar").style.display = "flex";
  document.getElementById("controls-row").style.display = "flex";

  if (allResults.length === 0) {
    document.getElementById("results-wrap").style.display = "none";
    document.getElementById("empty-state").style.display = "block";
    document.getElementById("empty-state").innerHTML = `
      <div class="empty-state-icon">🔍</div>
      <div class="empty-state-title">No jobs matched your criteria</div>
      <p class="empty-state-desc">
        No jobs scored above 65%. Try broadening your titles, location radius, or salary range.
      </p>`;
  } else {
    document.getElementById("results-wrap").style.display = "block";
    document.getElementById("empty-state").style.display = "none";
  }
}

function showErrorState(message) {
  document.getElementById("empty-state").style.display = "block";
  document.getElementById("empty-state").innerHTML = `
    <div class="empty-state-icon">⚠️</div>
    <div class="empty-state-title">Search failed</div>
    <p class="empty-state-desc">${escapeHtml(message)}</p>`;
}

// ── Table Rendering ───────────────────────────────────────────────────────────
function renderTable() {
  const source = document.getElementById("filter-source").value;
  const mode = document.getElementById("filter-mode").value;
  const sortVal = document.getElementById("sort-by").value;

  let jobs = [...allResults];

  // Filter
  if (source) jobs = jobs.filter((j) => j.source === source);
  if (mode) jobs = jobs.filter((j) => j.work_mode === mode);

  // Sort
  const [sortField, sortDir] = sortVal.split("-");
  const fieldMap = {
    score: "match_score",
    date: "posted_date",
    salary: "salary_max",
  };
  const field = fieldMap[sortField] || "match_score";
  jobs.sort((a, b) => {
    const av = a[field] ?? 0;
    const bv = b[field] ?? 0;
    return sortDir === "desc" ? (bv > av ? 1 : -1) : (av > bv ? 1 : -1);
  });

  const tbody = document.getElementById("results-tbody");
  tbody.innerHTML = "";

  jobs.forEach((job, idx) => {
    const score = job.match_score;
    const badgeClass = score >= 90 ? "excellent" : "strong";
    const badgeEmoji = score >= 90 ? "🟢" : "🟡";

    const sourceClass = job.source === "linkedin" ? "linkedin" : "indeed";
    const sourceLabel = job.source === "linkedin" ? "LinkedIn" : "Indeed";

    const workModeClass = job.work_mode === "Remote" ? "remote" :
      job.work_mode === "Hybrid" ? "hybrid" : "onsite";

    const rowId = `row-${idx}`;
    const expandId = `expand-${idx}`;

    // Main row
    const row = document.createElement("tr");
    row.id = rowId;
    row.setAttribute("aria-expanded", "false");
    row.setAttribute("tabindex", "0");
    row.onclick = () => toggleExpand(idx);
    row.onkeydown = (e) => { if (e.key === "Enter") toggleExpand(idx); };

    row.innerHTML = `
      <td>
        <span class="score-badge ${badgeClass}">
          ${badgeEmoji} ${score}%
        </span>
      </td>
      <td>
        <div class="job-title">${escapeHtml(job.title)}</div>
        <div class="job-company">${escapeHtml(job.company)}</div>
      </td>
      <td class="location-cell">
        ${escapeHtml(job.location)}
        <span class="workmode-tag ${workModeClass}">${escapeHtml(job.work_mode)}</span>
      </td>
      <td>${escapeHtml(job.salary_display || "Not Listed")}</td>
      <td>
        <span class="source-badge ${sourceClass}">${sourceLabel}</span>
      </td>
      <td style="color: var(--text-secondary); font-size: 0.8rem;">
        ${relativeDate(job.posted_date)}
      </td>
      <td>
        <a href="${escapeHtml(job.url)}" target="_blank" rel="noopener"
           class="expand-apply-btn" onclick="event.stopPropagation()"
           style="padding: 0.3rem 0.75rem; font-size: 0.75rem;">
          Apply ↗
        </a>
      </td>
    `;
    tbody.appendChild(row);

    // Expanded row (hidden by default)
    const expandRow = document.createElement("tr");
    expandRow.id = expandId;
    expandRow.className = "expanded-row";

    const strengths = (job.strengths || []).map(
      (s) => `<span class="skill-tag strength">${escapeHtml(s)}</span>`
    ).join("") || '<span style="color:var(--text-muted)">None listed</span>';

    const gaps = (job.skill_gaps || []).map(
      (g) => `<span class="skill-tag gap">${escapeHtml(g)}</span>`
    ).join("") || '<span style="color:var(--text-muted)">None identified</span>';

    expandRow.innerHTML = `
      <td colspan="7">
        <div class="expanded-content">
          <div class="expanded-grid">
            <div>
              <div class="expand-section-title">💬 Reasoning</div>
              <div class="reasoning-text">${escapeHtml(job.reasoning || "No reasoning available.")}</div>
            </div>
            <div>
              <div class="expand-section-title">✅ Strengths</div>
              <div class="skills-tags">${strengths}</div>
              <div style="margin-top: 1rem;">
                <div class="expand-section-title">❌ Skill Gaps</div>
                <div class="skills-tags">${gaps}</div>
              </div>
            </div>
            <div>
              <div class="expand-section-title">📋 Details</div>
              <div style="font-size: 0.82rem; color: var(--text-secondary); line-height: 2;">
                <div><strong>Seniority:</strong> ${escapeHtml(job.seniority || "N/A")}</div>
                <div><strong>Posted:</strong> ${escapeHtml(job.posted_date || "N/A")}</div>
                <div><strong>Salary:</strong> ${escapeHtml(job.salary_display || "Not Listed")}</div>
              </div>
              <div style="margin-top: 1rem;">
                <a href="${escapeHtml(job.url)}" target="_blank" rel="noopener"
                   class="expand-apply-btn">
                  Apply Now ↗
                </a>
              </div>
            </div>
          </div>
        </div>
      </td>
    `;
    tbody.appendChild(expandRow);
  });
}

function toggleExpand(idx) {
  const expandRow = document.getElementById(`expand-${idx}`);
  const mainRow = document.getElementById(`row-${idx}`);
  const isOpen = expandRow.classList.contains("visible");

  if (isOpen) {
    expandRow.classList.remove("visible");
    mainRow.classList.remove("expanded");
    mainRow.setAttribute("aria-expanded", "false");
  } else {
    expandRow.classList.add("visible");
    mainRow.classList.add("expanded");
    mainRow.setAttribute("aria-expanded", "true");
  }
}

// ── Sort ──────────────────────────────────────────────────────────────────────
function sortBy(field) {
  if (currentSort.field === field) {
    currentSort.dir = currentSort.dir === "desc" ? "asc" : "desc";
  } else {
    currentSort.field = field;
    currentSort.dir = "desc";
  }
  const sortMap = { match_score: "score", posted_date: "date", salary_max: "salary" };
  const newVal = `${sortMap[field] || "score"}-${currentSort.dir}`;
  document.getElementById("sort-by").value = newVal;
  renderTable();
}

// ── Export CSV (Client-Side) ──────────────────────────────────────────────────
function exportCSV() {
  if (!allResults || allResults.length === 0) {
    alert("No results to export. Run a search first.");
    return;
  }

  const fieldnames = [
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
    "reasoning"
  ];

  // Helper to escape CSV values
  const escapeCSV = (val) => {
    if (val === null || val === undefined) return "";
    let str = String(val).replace(/"/g, '""');
    if (str.includes(",") || str.includes("\n") || str.includes('"')) {
      return `"${str}"`;
    }
    return str;
  };

  // Header row
  let csvContent = fieldnames.join(",") + "\n";

  // Data rows
  allResults.forEach((job) => {
    const row = fieldnames.map((field) => escapeCSV(job[field])).join(",");
    csvContent += row + "\n";
  });

  // Create and trigger download
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const timestamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);

  link.setAttribute("href", url);
  link.setAttribute("download", `job_search_results_${timestamp}.csv`);
  link.style.visibility = "hidden";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

// ── Utilities ─────────────────────────────────────────────────────────────────
function escapeHtml(text) {
  if (!text) return "";
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function relativeDate(dateStr) {
  if (!dateStr) return "N/A";
  const posted = new Date(dateStr);
  const now = new Date();
  const diffMs = now - posted;
  const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24));
  if (diffDays === 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  if (diffDays < 7) return `${diffDays}d ago`;
  if (diffDays < 30) return `${Math.floor(diffDays / 7)}w ago`;
  return `${Math.floor(diffDays / 30)}mo ago`;
}
