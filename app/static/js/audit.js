(function () {
  const host = document.getElementById("auditTableHost");
  const dataTag = document.getElementById("initialAuditData");
  if (!host || !dataTag) return;

  let logs = JSON.parse(dataTag.textContent);
  const briefSelect = document.getElementById("auditBriefFilter");
  const actionSelect = document.getElementById("auditActionFilter");
  const refreshBtn = document.getElementById("auditRefreshBtn");

  // Pre-select brief filter from query string (?brief_id=...)
  const params = new URLSearchParams(window.location.search);
  const initialBriefId = params.get("brief_id");
  if (initialBriefId && briefSelect) {
    briefSelect.value = initialBriefId;
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtDate(iso) {
    if (!iso) return "";
    const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }) + " UTC";
  }

  function actionBadge(action) {
    if (action.includes("LAUNCH")) return `<span class="badge rounded-pill status-pill-launched">${escapeHtml(action)}</span>`;
    if (action.includes("APPROVE")) return `<span class="badge rounded-pill status-pill-approved">${escapeHtml(action)}</span>`;
    if (action.includes("REJECT")) return `<span class="badge rounded-pill bg-danger-subtle text-danger fw-semibold">${escapeHtml(action)}</span>`;
    if (action.includes("EDIT") || action.includes("REGENERATE")) return `<span class="badge rounded-pill status-pill-draft">${escapeHtml(action)}</span>`;
    return `<span class="badge rounded-pill bg-light text-secondary border fw-semibold">${escapeHtml(action)}</span>`;
  }

  function render() {
    if (!logs.length) {
      host.innerHTML = `<div class="p-5 text-center text-muted small">No audit entries match the current filters.</div>`;
      return;
    }

    host.innerHTML = `
      <div class="table-responsive">
        <table class="table planner-table align-middle mb-0">
          <thead>
            <tr>
              <th class="ps-4">Timestamp (UTC)</th>
              <th>Actor</th>
              <th>Action</th>
              <th>Entity</th>
              <th class="pe-4">Summary</th>
            </tr>
          </thead>
          <tbody>
            ${logs
              .map(
                (row) => `
              <tr>
                <td class="ps-4 small text-nowrap text-muted">${escapeHtml(fmtDate(row.created_at))}</td>
                <td class="small">
                  <div class="fw-medium text-dark">${escapeHtml(row.user_email)}</div>
                  <div class="text-muted">${row.user_id ? `User #${row.user_id}` : "Public requester"}</div>
                </td>
                <td class="text-nowrap">${actionBadge(row.action)}</td>
                <td class="small text-nowrap text-secondary">${escapeHtml(row.entity_type)} #${row.entity_id}</td>
                <td class="pe-4 small text-secondary">${escapeHtml(row.summary)}</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>`;
  }

  async function loadFiltered() {
    const qs = new URLSearchParams();
    if (briefSelect.value) qs.set("brief_id", briefSelect.value);
    if (actionSelect.value && actionSelect.value !== "all") qs.set("action", actionSelect.value);
    qs.set("limit", "150");
    logs = await window.edmoApi.request(`/api/audit-logs?${qs.toString()}`);
    render();
  }

  briefSelect.addEventListener("change", loadFiltered);
  actionSelect.addEventListener("change", loadFiltered);
  refreshBtn.addEventListener("click", loadFiltered);

  if (initialBriefId) {
    loadFiltered();
  } else {
    render();
  }
})();
