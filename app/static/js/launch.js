(function () {
  const host = document.getElementById("launchContentHost");
  const dataTag = document.getElementById("initialLaunchData");
  if (!host || !dataTag) return;

  let state = JSON.parse(dataTag.textContent);
  const briefId = state.event_brief_id;
  const alertBox = document.getElementById("launchAlert");
  const alertIcon = document.getElementById("launchAlertIcon");
  const alertText = document.getElementById("launchAlertText");
  const confirmModalEl = document.getElementById("confirmLaunchModal");
  const confirmModal = bootstrap.Modal.getOrCreateInstance(confirmModalEl);
  const executeBtn = document.getElementById("executeLaunchBtn");

  function hideConfirmModalSafely() {
    if (confirmModalEl.classList.contains("show")) {
      confirmModal.hide();
      return;
    }
    // Handle rapid click on localhost before Bootstrap finishes opening transition
    const onShown = () => {
      confirmModalEl.removeEventListener("shown.bs.modal", onShown);
      confirmModal.hide();
    };
    confirmModalEl.addEventListener("shown.bs.modal", onShown);
    setTimeout(() => {
      confirmModalEl.removeEventListener("shown.bs.modal", onShown);
      confirmModal.hide();
    }, 350);
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtCurrency(val) {
    return "$" + Number(val || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtTimestamp(iso) {
    if (!iso) return "";
    const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString("en-US", { dateStyle: "medium", timeStyle: "medium", timeZone: "UTC" }) + " UTC";
  }

  function showAlert(type, message, errors = []) {
    alertBox.className = `alert alert-${type} d-flex align-items-start gap-2 small mb-3`;
    alertIcon.className =
      type === "success" ? "bi bi-check-circle-fill mt-1 flex-shrink-0" : "bi bi-exclamation-circle-fill mt-1 flex-shrink-0";
    let html = `<div>${escapeHtml(message)}</div>`;
    if (errors.length) {
      html += `<ul class="mb-0 mt-1 ps-3">${errors.map((e) => `<li>${escapeHtml(e.message || e)}</li>`).join("")}</ul>`;
    }
    alertText.innerHTML = html;
  }

  function renderReceipt(rec) {
    const rows = (rec.items || [])
      .map(
        (it) => `
        <tr>
          <td class="ps-4 fw-semibold text-dark">${escapeHtml(it.campaign_name)}</td>
          <td><span class="badge bg-light text-secondary border fw-normal">${escapeHtml(it.channel)}</span></td>
          <td class="text-end">${fmtCurrency(it.budget)}</td>
          <td class="text-end">${Number(it.estimated_registrations).toFixed(1)}</td>
          <td class="text-end pe-4">
            <span class="badge rounded-pill status-pill-launched"><span class="status-dot"></span>Launched</span>
          </td>
        </tr>`
      )
      .join("");

    host.innerHTML = `
      <div class="surface-card overflow-hidden mb-4">
        <div class="p-4 border-bottom bg-white d-flex flex-wrap justify-content-between align-items-center gap-3">
          <div>
            <span class="badge rounded-pill status-pill-launched mb-2"><span class="status-dot"></span>Simulated Launch Complete</span>
            <h2 class="h5 fw-bold mb-1">${escapeHtml(rec.event_title)}</h2>
            <div class="small text-muted">
              Launched by <strong>${escapeHtml(rec.launched_by_email)}</strong> on <strong>${escapeHtml(fmtTimestamp(rec.launched_at))}</strong>
            </div>
          </div>
          <div class="text-end">
            <div class="small text-muted">Total Paid Budget</div>
            <div class="h4 fw-bold text-primary mb-0">${fmtCurrency(rec.total_budget)}</div>
            <div class="small text-muted">Est. ${Number(rec.total_estimated_registrations).toFixed(1)} registrations</div>
          </div>
        </div>
        <div class="table-responsive">
          <table class="table planner-table align-middle mb-0">
            <thead>
              <tr>
                <th class="ps-4">Campaign</th>
                <th>Channel</th>
                <th class="text-end">Budget (USD)</th>
                <th class="text-end">Est. Registrations</th>
                <th class="text-end pe-4">Status</th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      </div>
      <div class="d-flex gap-2">
        <a href="/audit-logs?brief_id=${briefId}" class="btn btn-outline-primary btn-sm px-3">
          <i class="bi bi-clock-history me-1"></i>View Audit Log
        </a>
        <a href="/launch-center" class="btn btn-outline-secondary btn-sm px-3">Back to Launch Center</a>
      </div>`;
  }

  function renderChecklist() {
    const checkItems = state.checks
      .map(
        (c) => `
        <div class="d-flex align-items-start gap-3 py-3 border-bottom">
          <div class="mt-1 fs-5 ${c.passed ? "text-success" : "text-danger"}">
            <i class="bi ${c.passed ? "bi-check-circle-fill" : "bi-x-circle-fill"}"></i>
          </div>
          <div class="flex-grow-1">
            <div class="fw-semibold text-dark">${escapeHtml(c.label)}</div>
            <div class="small text-muted">${escapeHtml(c.detail)}</div>
          </div>
          <span class="badge rounded-pill ${c.passed ? "bg-success-subtle text-success" : "bg-danger-subtle text-danger"}">
            ${c.passed ? "Passed" : "Blocked"}
          </span>
        </div>`
      )
      .join("");

    host.innerHTML = `
      <div class="row g-4">
        <div class="col-12 col-xl-8">
          <div class="surface-card p-4">
            <h2 class="h6 fw-bold mb-1">Pre-Launch Readiness Checklist</h2>
            <p class="small text-muted mb-3">All 6 gates are re-verified on the server immediately before launching.</p>
            <div>${checkItems}</div>
          </div>
        </div>
        <div class="col-12 col-xl-4">
          <div class="surface-card p-4">
            <h2 class="h6 fw-bold mb-3">Launch Summary</h2>
            <div class="benchmark-row"><span class="text-muted">Selected Campaigns</span><strong>${state.selected_campaign_count}</strong></div>
            <div class="benchmark-row"><span class="text-muted">Total Paid Budget</span><strong>${fmtCurrency(state.total_selected_budget)}</strong></div>
            <div class="benchmark-row"><span class="text-muted">Est. Registrations</span><strong>${Number(state.total_estimated_registrations).toFixed(1)}</strong></div>
            <div class="benchmark-row"><span class="text-muted">Launch Mode</span><span class="badge bg-primary-subtle text-primary">Simulated</span></div>

            <button
              id="openConfirmLaunchBtn"
              type="button"
              class="btn ${state.ready_to_launch ? "btn-success" : "btn-secondary"} w-100 mt-4 py-2 fw-semibold"
              ${state.ready_to_launch ? "" : "disabled"}
            >
              <i class="bi bi-rocket-takeoff me-1"></i>${state.ready_to_launch ? "Launch Campaigns (Simulated)" : "Complete Checklist to Launch"}
            </button>
            ${
              !state.ready_to_launch
                ? `<div class="d-grid gap-2 mt-2">
                     <a href="/briefs/${briefId}/campaigns" class="btn btn-sm btn-outline-secondary">Review Campaigns</a>
                     <a href="/briefs/${briefId}/assets" class="btn btn-sm btn-outline-primary">Review Content Studio</a>
                   </div>`
                : ""
            }
          </div>
        </div>
      </div>`;

    const openBtn = document.getElementById("openConfirmLaunchBtn");
    if (openBtn) {
      openBtn.addEventListener("click", () => {
        document.getElementById("modalCampCount").textContent = String(state.selected_campaign_count);
        document.getElementById("modalTotalBudget").textContent = fmtCurrency(state.total_selected_budget);
        document.getElementById("modalTotalEst").textContent = Number(state.total_estimated_registrations).toFixed(1);
        confirmModal.show();
      });
    }
  }

  function render() {
    if (state.already_launched && state.launch_record) {
      renderReceipt(state.launch_record);
    } else {
      renderChecklist();
    }
  }

  executeBtn.addEventListener("click", async () => {
    executeBtn.disabled = true;
    executeBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Launching...';
    try {
      const receipt = await window.edmoApi.request(`/api/briefs/${briefId}/launch`, { method: "POST" });
      hideConfirmModalSafely();
      state.already_launched = true;
      state.plan_status = "launched";
      state.launch_record = receipt;
      render();
      showAlert("success", "Simulated campaign launch completed and recorded in the audit log.");
    } catch (err) {
      hideConfirmModalSafely();
      showAlert("danger", err.message || "Launch blocked.", err.validationErrors || []);
    } finally {
      executeBtn.disabled = false;
      executeBtn.innerHTML = '<i class="bi bi-rocket-takeoff me-1"></i>Confirm &amp; Launch';
    }
  });

  render();
})();
