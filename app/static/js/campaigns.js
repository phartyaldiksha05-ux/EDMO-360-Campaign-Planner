(function () {
  const host = document.getElementById("campaignCardsHost");
  const initialTag = document.getElementById("initialPlanData");
  if (!host || !initialTag) return;

  const state = JSON.parse(initialTag.textContent);
  const briefId = state.brief_id;
  const alertBox = document.getElementById("campaignAlert");
  const alertText = document.getElementById("campaignAlertText");
  const alertIcon = document.getElementById("campaignAlertIcon");
  const unsavedBadge = document.getElementById("unsavedBadge");
  const generateBtn = document.getElementById("generateBtn");
  const savePlanBtn = document.getElementById("savePlanBtn");
  const approvePlanBtn = document.getElementById("approvePlanBtn");

  const CHANNEL_META = {
    "Meta Ads": { icon: "bi-meta", cls: "channel-icon-meta" },
    "LinkedIn Ads": { icon: "bi-linkedin", cls: "channel-icon-linkedin" },
    "Google Search": { icon: "bi-search", cls: "channel-icon-google" },
    "Retargeting": { icon: "bi-arrow-repeat", cls: "channel-icon-retargeting" },
    "Email Marketing": { icon: "bi-envelope-paper-fill", cls: "channel-icon-email" },
    "Organic Social Media": { icon: "bi-share-fill", cls: "channel-icon-organic" },
  };

  function fmtCurrency(val) {
    return "$" + Number(val || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showAlert(type, message) {
    alertBox.className = `alert alert-${type} d-flex align-items-start gap-2 small mb-3`;
    if (type === "success") {
      alertIcon.className = "bi bi-check-circle-fill mt-1 flex-shrink-0";
    } else if (type === "warning") {
      alertIcon.className = "bi bi-exclamation-triangle-fill mt-1 flex-shrink-0";
    } else {
      alertIcon.className = "bi bi-exclamation-circle-fill mt-1 flex-shrink-0";
    }
    alertText.textContent = message;
  }

  function hideAlert() {
    alertBox.classList.add("d-none");
    alertBox.classList.remove("d-flex");
  }

  function setDirty(isDirty) {
    if (unsavedBadge) unsavedBadge.classList.toggle("d-none", !isDirty);
  }

  function computeLocalPreview() {
    const selected = state.campaigns.filter((c) => c.is_selected);
    const totalPaid = selected.filter((c) => c.is_paid).reduce((sum, c) => sum + Number(c.budget || 0), 0);
    const totalEst = selected.reduce((sum, c) => sum + Number(c.estimated_registrations || 0), 0);
    const limit = Number(state.summary.paid_budget_limit);
    const goal = Number(state.summary.registration_goal);
    const remainingBudget = limit - totalPaid;
    const exceeded = totalPaid > limit + 1e-6;
    const remainingRegs = Math.max(0, goal - totalEst);
    const coverage = goal > 0 ? Math.min(100, (totalEst / goal) * 100) : 0;

    return {
      selectedCount: selected.length,
      totalCount: state.campaigns.length,
      totalPaid,
      limit,
      remainingBudget,
      exceeded,
      totalEst,
      goal,
      remainingRegs,
      coverage,
    };
  }

  function renderSummary() {
    const p = computeLocalPreview();
    document.getElementById("metricSelectedBudget").textContent = fmtCurrency(p.totalPaid);
    document.getElementById("metricBudgetLimit").textContent = `Limit: ${fmtCurrency(p.limit)}`;
    document.getElementById("metricEstRegs").textContent = p.totalEst.toLocaleString("en-US", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    document.getElementById("metricSelectedCount").textContent = `${p.selectedCount} of ${p.totalCount} selected`;
    document.getElementById("metricGoal").textContent = String(p.goal);
    document.getElementById("metricRemainingRegs").textContent = `Remaining needed: ${p.remainingRegs.toLocaleString("en-US", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    })}`;

    const budgetPct = p.limit > 0 ? Math.min(100, (p.totalPaid / p.limit) * 100) : p.exceeded ? 100 : 0;
    const bBar = document.getElementById("budgetProgressBar");
    bBar.style.width = `${budgetPct}%`;
    bBar.className = `progress-bar ${p.exceeded ? "bg-danger" : "bg-primary"}`;
    document.getElementById("budgetProgressLabel").textContent = `${fmtCurrency(p.totalPaid)} / ${fmtCurrency(p.limit)}`;

    const bHint = document.getElementById("budgetValidationHint");
    if (p.exceeded) {
      bHint.className = "small mt-2 text-danger fw-medium";
      bHint.textContent = `Budget exceeded by ${fmtCurrency(Math.abs(p.remainingBudget))}. Reduce selected paid budgets before saving or approving.`;
    } else {
      bHint.className = "small mt-2 text-muted";
      bHint.textContent = `Remaining paid budget: ${fmtCurrency(p.remainingBudget)}`;
    }

    const gBar = document.getElementById("goalProgressBar");
    gBar.style.width = `${p.coverage}%`;
    gBar.className = `progress-bar ${p.coverage >= 100 ? "bg-success" : "bg-indigo-soft"}`;
    document.getElementById("goalProgressLabel").textContent = `${p.coverage.toFixed(1)}% of ${p.goal}`;
    document.getElementById("goalCoverageHint").textContent =
      p.remainingRegs <= 0
        ? "Registration goal is projected to be met!"
        : `${p.remainingRegs.toFixed(1)} more registrations needed to reach goal.`;

    const statusHost = document.getElementById("planStatusContainer");
    const metaHost = document.getElementById("planApprovalMeta");
    const st = state.summary.plan_status;
    if (st === "approved") {
      statusHost.innerHTML = '<span class="badge rounded-pill status-pill-approved"><span class="status-dot"></span>Approved</span>';
      metaHost.textContent = state.summary.plan_approved_by_email ? `Approved by ${state.summary.plan_approved_by_email}` : "Approved";
    } else if (st === "launched") {
      statusHost.innerHTML = '<span class="badge rounded-pill status-pill-launched"><span class="status-dot"></span>Launched</span>';
      metaHost.textContent = "Locked (launched)";
    } else {
      statusHost.innerHTML = '<span class="badge rounded-pill status-pill-draft"><span class="status-dot"></span>Draft</span>';
      metaHost.textContent = "Pending approval";
    }

    const locked = st === "launched";
    const hasCampaigns = state.campaigns.length > 0;
    generateBtn.disabled = locked;
    generateBtn.innerHTML = `<i class="bi bi-stars me-1"></i>${hasCampaigns ? "Regenerate" : "Generate Recommendations"}`;
    savePlanBtn.disabled = !hasCampaigns || locked;
    approvePlanBtn.disabled = !hasCampaigns || locked;
  }

  function renderCards() {
    if (!state.campaigns.length) {
      host.innerHTML = `
        <div class="col-12">
          <div class="surface-card p-5 text-center">
            <div class="empty-state-icon mx-auto mb-3"><i class="bi bi-megaphone"></i></div>
            <h3 class="h6 fw-bold mb-1">No campaign recommendations yet</h3>
            <p class="text-muted small mb-0 mx-auto" style="max-width: 440px;">
              Click <strong>Generate Recommendations</strong> to receive 4&ndash;6 tailored channels with USD Cost-Per-Registration estimates and zero-paid-budget Organic/Email baselines.
            </p>
          </div>
        </div>`;
      return;
    }

    const locked = state.summary.plan_status === "launched";
    host.innerHTML = state.campaigns
      .map((c) => {
        const meta = CHANNEL_META[c.channel] || { icon: "bi-megaphone-fill", cls: "channel-icon-paid" };
        const badgeClass = c.is_paid ? "channel-badge-paid" : "channel-badge-organic";
        const typeLabel = c.is_paid ? `Paid · CPR ${fmtCurrency(c.cost_per_registration)}` : "Organic · $0 Paid";
        const cardStateClass = c.is_selected ? "is-selected" : "is-deselected";
        const budgetDisabled = !c.is_paid || locked ? "disabled" : "";

        return `
          <div class="col-12 col-lg-6">
            <div class="card campaign-card h-100 bg-white ${cardStateClass}" data-campaign-id="${c.id}">
              <div class="card-body p-4 d-flex flex-column">
                <div class="d-flex justify-content-between align-items-start gap-3 mb-3">
                  <div class="d-flex align-items-start gap-3 min-w-0">
                    <div class="channel-icon-box ${meta.cls}"><i class="bi ${meta.icon}"></i></div>
                    <div class="min-w-0">
                      <span class="badge rounded-pill ${badgeClass} mb-1">${escapeHtml(c.channel)} &middot; ${typeLabel}</span>
                      <h3 class="h6 fw-bold mb-0 text-dark">${escapeHtml(c.campaign_name)}</h3>
                    </div>
                  </div>
                  <div class="form-check form-switch m-0 flex-shrink-0 pt-1">
                    <input
                      class="form-check-input campaign-select-toggle"
                      type="checkbox"
                      role="switch"
                      data-id="${c.id}"
                      aria-label="Select ${escapeHtml(c.campaign_name)}"
                      ${c.is_selected ? "checked" : ""}
                      ${locked ? "disabled" : ""}
                    >
                  </div>
                </div>

                <div class="small text-secondary mb-2">
                  <span class="fw-semibold text-dark">Audience:</span> ${escapeHtml(c.target_audience)}
                </div>
                <div class="small text-muted mb-3">
                  <span class="fw-semibold text-secondary">Why recommended:</span> ${escapeHtml(c.rationale)}
                </div>

                <div class="mt-auto pt-3 border-top">
                  <div class="row g-3 align-items-center">
                    <div class="col-7">
                      <label class="form-label small fw-semibold mb-1">Campaign Budget (USD)</label>
                      <div class="input-group input-group-sm">
                        <span class="input-group-text">$</span>
                        <input
                          type="number"
                          class="form-control campaign-budget-input"
                          data-id="${c.id}"
                          min="0"
                          step="10"
                          value="${Number(c.budget).toFixed(2)}"
                          ${budgetDisabled}
                        >
                      </div>
                    </div>
                    <div class="col-5">
                      <div class="est-reg-box text-end">
                        <div class="text-muted" style="font-size: 0.72rem;">Est. Registrations</div>
                        <div class="fs-5 fw-bold text-primary lh-sm campaign-est-value" data-id="${c.id}">
                          ${Number(c.estimated_registrations).toFixed(1)}
                        </div>
                      </div>
                    </div>
                  </div>
                  <div class="small text-muted mt-2 campaign-note" data-id="${c.id}">
                    ${escapeHtml(c.estimate_note || "")}
                  </div>
                </div>
              </div>
            </div>
          </div>`;
      })
      .join("");

    host.querySelectorAll(".campaign-select-toggle").forEach((el) => {
      el.addEventListener("change", (ev) => {
        const id = Number(ev.target.dataset.id);
        const item = state.campaigns.find((c) => c.id === id);
        if (!item) return;
        item.is_selected = ev.target.checked;
        const card = ev.target.closest(".campaign-card");
        card.classList.toggle("is-selected", item.is_selected);
        card.classList.toggle("is-deselected", !item.is_selected);
        setDirty(true);
        renderSummary();
      });
    });

    host.querySelectorAll(".campaign-budget-input").forEach((el) => {
      el.addEventListener("input", (ev) => {
        const id = Number(ev.target.dataset.id);
        const item = state.campaigns.find((c) => c.id === id);
        if (!item || !item.is_paid) return;
        const parsed = parseFloat(ev.target.value);
        item.budget = Number.isNaN(parsed) ? 0 : Math.max(0, parsed);
        item.estimated_registrations =
          item.cost_per_registration > 0 ? Math.round((item.budget / item.cost_per_registration) * 10) / 10 : 0;
        const estEl = host.querySelector(`.campaign-est-value[data-id="${id}"]`);
        if (estEl) estEl.textContent = item.estimated_registrations.toFixed(1);
        const noteEl = host.querySelector(`.campaign-note[data-id="${id}"]`);
        if (noteEl) noteEl.textContent = `Preview: ${fmtCurrency(item.budget)} / ${fmtCurrency(item.cost_per_registration)} CPR (save to persist).`;
        setDirty(true);
        renderSummary();
      });
    });
  }

  function applyServerResponse(data, defaultMsgType = "success") {
    state.summary = data.summary;
    state.campaigns = data.campaigns;
    setDirty(false);
    renderCards();
    renderSummary();
    if (data.message) {
      showAlert(data.approval_reset ? "warning" : defaultMsgType, data.message);
    }
  }

  generateBtn.addEventListener("click", async () => {
    hideAlert();
    generateBtn.disabled = true;
    generateBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Generating...';
    try {
      const data = await window.edmoApi.request(`/api/briefs/${briefId}/campaigns/generate`, {
        method: "POST",
      });
      applyServerResponse(data);
    } catch (err) {
      showAlert("danger", err.message || "Failed to generate campaign recommendations.");
    } finally {
      renderSummary();
    }
  });

  savePlanBtn.addEventListener("click", async () => {
    hideAlert();
    savePlanBtn.disabled = true;
    savePlanBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Saving...';
    try {
      const payload = {
        campaigns: state.campaigns.map((c) => ({
          id: c.id,
          is_selected: Boolean(c.is_selected),
          budget: c.is_paid ? Number(c.budget) : 0,
        })),
      };
      const data = await window.edmoApi.request(`/api/briefs/${briefId}/campaigns`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      applyServerResponse(data);
    } catch (err) {
      showAlert("danger", err.message || "Failed to save campaign plan.");
    } finally {
      savePlanBtn.innerHTML = '<i class="bi bi-save me-1"></i>Save Changes';
      savePlanBtn.disabled = !state.campaigns.length || state.summary.plan_status === "launched";
    }
  });

  approvePlanBtn.addEventListener("click", async () => {
    hideAlert();
    approvePlanBtn.disabled = true;
    approvePlanBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Approving...';
    try {
      const payload = {
        campaigns: state.campaigns.map((c) => ({
          id: c.id,
          is_selected: Boolean(c.is_selected),
          budget: c.is_paid ? Number(c.budget) : 0,
        })),
      };
      await window.edmoApi.request(`/api/briefs/${briefId}/campaigns`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      const approved = await window.edmoApi.request(`/api/briefs/${briefId}/campaigns/approve`, {
        method: "POST",
      });
      applyServerResponse(approved);
    } catch (err) {
      showAlert("danger", err.message || "Unable to approve campaign plan.");
    } finally {
      approvePlanBtn.innerHTML = '<i class="bi bi-check2-circle me-1"></i>Approve Campaign Plan';
      approvePlanBtn.disabled = !state.campaigns.length || state.summary.plan_status === "launched";
    }
  });

  renderCards();
  renderSummary();
})();
