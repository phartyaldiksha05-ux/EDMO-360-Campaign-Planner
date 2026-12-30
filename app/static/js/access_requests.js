(function () {
  const host = document.getElementById("requestsTableHost");
  const dataTag = document.getElementById("initialRequestsData");
  if (!host || !dataTag) return;

  let allRequests = JSON.parse(dataTag.textContent);
  let activeFilter = "all";
  let selectedRequestId = null;

  const alertBox = document.getElementById("reviewAlert");
  const alertIcon = document.getElementById("reviewAlertIcon");
  const alertText = document.getElementById("reviewAlertText");

  const approveModal = new bootstrap.Modal(document.getElementById("approveModal"));
  const rejectModal = new bootstrap.Modal(document.getElementById("rejectModal"));
  const onboardingModal = new bootstrap.Modal(document.getElementById("onboardingModal"));

  const approveRoleSelect = document.getElementById("approveRoleSelect");
  const rolePrivilegeNote = document.getElementById("rolePrivilegeNote");
  const confirmApproveBtn = document.getElementById("confirmApproveBtn");
  const confirmRejectBtn = document.getElementById("confirmRejectBtn");
  const copyBtn = document.getElementById("copyTempPasswordBtn");

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtDateParts(iso) {
    if (!iso) return { date: "", time: "" };
    const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    if (Number.isNaN(d.getTime())) return { date: iso.slice(0, 10), time: iso.slice(11, 16) };
    return {
      date: d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }),
      time: d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" }),
    };
  }

  function showAlert(type, message) {
    alertBox.className = `alert alert-${type} d-flex align-items-start gap-2 small mb-3`;
    alertIcon.className =
      type === "success"
        ? "bi bi-check-circle-fill mt-1 flex-shrink-0"
        : "bi bi-exclamation-circle-fill mt-1 flex-shrink-0";
    alertText.textContent = message;
  }

  function updateCounts() {
    const counts = { total: allRequests.length, pending: 0, approved: 0, rejected: 0 };
    for (const r of allRequests) {
      counts[r.status] = (counts[r.status] || 0) + 1;
    }
    document.getElementById("countPending").textContent = String(counts.pending);
    document.getElementById("countApproved").textContent = String(counts.approved);
    document.getElementById("countRejected").textContent = String(counts.rejected);
    document.getElementById("countTotal").textContent = String(counts.total);
  }

  function statusBadge(st) {
    if (st === "approved") {
      return '<span class="badge rounded-pill status-pill-approved"><span class="status-dot"></span>Approved</span>';
    }
    if (st === "rejected") {
      return '<span class="badge rounded-pill bg-danger-subtle text-danger border border-danger-subtle fw-semibold px-2 py-1" style="font-size:0.76rem;">Rejected</span>';
    }
    return '<span class="badge rounded-pill status-pill-draft"><span class="status-dot"></span>Pending</span>';
  }

  function roleLabel(role) {
    if (role === "marketing_user") return "Marketing User";
    if (role === "admissions_advisor") return "Admissions Advisor";
    return "—";
  }

  function renderTable() {
    const filtered = activeFilter === "all" ? allRequests : allRequests.filter((r) => r.status === activeFilter);
    if (!filtered.length) {
      host.innerHTML = `
        <div class="p-5 text-center">
          <div class="empty-state-icon mx-auto mb-3"><i class="bi bi-inbox"></i></div>
          <h3 class="h6 fw-bold mb-1">No ${activeFilter === "all" ? "" : activeFilter + " "}access requests</h3>
          <p class="text-muted small mb-0">New submissions from the Request Access page will appear here for review.</p>
        </div>`;
      return;
    }

    host.innerHTML = `
      <div class="table-responsive">
        <table class="table planner-table align-middle mb-0">
          <thead>
            <tr>
              <th class="ps-4" style="width: 22%;">Requester</th>
              <th style="width: 26%;">Reason for Access</th>
              <th style="width: 11%;">Submitted</th>
              <th style="width: 10%;">Status</th>
              <th style="width: 16%;">Role / Review</th>
              <th class="text-end pe-4" style="width: 15%;">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${filtered
              .map((r) => {
                const ts = fmtDateParts(r.created_at);
                return `
              <tr>
                <td class="ps-4">
                  <div class="fw-semibold text-dark">${escapeHtml(r.full_name)}</div>
                  <div class="small text-muted text-break">${escapeHtml(r.email)}</div>
                </td>
                <td>
                  <div class="small text-secondary">${escapeHtml(r.reason)}</div>
                </td>
                <td class="small text-nowrap">
                  <div class="text-dark fw-medium">${escapeHtml(ts.date)}</div>
                  <div class="text-muted">${escapeHtml(ts.time)}</div>
                </td>
                <td class="text-nowrap">${statusBadge(r.status)}</td>
                <td class="small" style="max-width: 190px;">
                  ${
                    r.status === "approved"
                      ? `<div class="fw-semibold text-dark">${escapeHtml(roleLabel(r.assigned_role))}</div>`
                      : ""
                  }
                  ${
                    r.reviewed_by_email
                      ? `<div class="text-muted text-truncate" title="${escapeHtml(r.reviewed_by_email)}">By ${escapeHtml(r.reviewed_by_email)}</div>`
                      : `<span class="text-muted">Awaiting review</span>`
                  }
                  ${
                    r.review_note
                      ? `<div class="text-muted fst-italic mt-1">&ldquo;${escapeHtml(r.review_note)}&rdquo;</div>`
                      : ""
                  }
                </td>
                <td class="text-end pe-4 text-nowrap">
                  ${
                    r.status === "pending"
                      ? `
                        <div class="d-inline-flex gap-1">
                          <button type="button" class="btn btn-sm btn-outline-success btn-open-approve" data-id="${r.id}">
                            <i class="bi bi-check2 me-1"></i>Approve
                          </button>
                          <button type="button" class="btn btn-sm btn-outline-danger btn-open-reject" data-id="${r.id}">
                            <i class="bi bi-x me-1"></i>Reject
                          </button>
                        </div>
                      `
                      : `<span class="small text-muted">Processed</span>`
                  }
                </td>
              </tr>`;
              })
              .join("")}
          </tbody>
        </table>
      </div>`;

    host.querySelectorAll(".btn-open-approve").forEach((btn) => {
      btn.addEventListener("click", () => {
        const req = allRequests.find((r) => r.id === Number(btn.dataset.id));
        if (!req) return;
        selectedRequestId = req.id;
        document.getElementById("approveRequesterName").textContent = req.full_name;
        document.getElementById("approveRequesterEmail").textContent = req.email;
        approveRoleSelect.value = "admissions_advisor";
        updateRoleNote();
        document.getElementById("approveNoteInput").value = "";
        approveModal.show();
      });
    });

    host.querySelectorAll(".btn-open-reject").forEach((btn) => {
      btn.addEventListener("click", () => {
        const req = allRequests.find((r) => r.id === Number(btn.dataset.id));
        if (!req) return;
        selectedRequestId = req.id;
        document.getElementById("rejectRequesterName").textContent = req.full_name;
        document.getElementById("rejectRequesterEmail").textContent = req.email;
        document.getElementById("rejectNoteInput").value = "";
        rejectModal.show();
      });
    });
  }

  function updateRoleNote() {
    if (approveRoleSelect.value === "marketing_user") {
      rolePrivilegeNote.className = "form-text text-warning fw-medium";
      rolePrivilegeNote.textContent =
        "Warning: Grants full access to Event Briefs, Campaigns, approvals, and Access Requests.";
    } else {
      rolePrivilegeNote.className = "form-text text-muted";
      rolePrivilegeNote.textContent =
        "Least-privilege default: Admissions Advisors receive HTTP 403 on Campaign Planner pages and APIs.";
    }
  }

  async function refreshRequests() {
    allRequests = await window.edmoApi.request("/api/access-requests");
    updateCounts();
    renderTable();
  }

  approveRoleSelect.addEventListener("change", updateRoleNote);

  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeFilter = btn.dataset.filter;
      renderTable();
    });
  });

  confirmApproveBtn.addEventListener("click", async () => {
    if (!selectedRequestId) return;
    confirmApproveBtn.disabled = true;
    try {
      const data = await window.edmoApi.request(`/api/access-requests/${selectedRequestId}/approve`, {
        method: "POST",
        body: JSON.stringify({
          role: approveRoleSelect.value,
          review_note: document.getElementById("approveNoteInput").value.trim() || null,
        }),
      });
      approveModal.hide();
      await refreshRequests();
      showAlert("success", data.message);

      document.getElementById("onboardEmail").textContent = data.created_user_email || "";
      document.getElementById("onboardRole").textContent = roleLabel(data.assigned_role);
      document.getElementById("onboardPassword").textContent = data.temporary_password || "";
      copyBtn.innerHTML = '<i class="bi bi-clipboard me-1"></i>Copy';
      onboardingModal.show();
    } catch (err) {
      approveModal.hide();
      showAlert("danger", err.message || "Unable to approve access request.");
    } finally {
      confirmApproveBtn.disabled = false;
    }
  });

  confirmRejectBtn.addEventListener("click", async () => {
    if (!selectedRequestId) return;
    confirmRejectBtn.disabled = true;
    try {
      const data = await window.edmoApi.request(`/api/access-requests/${selectedRequestId}/reject`, {
        method: "POST",
        body: JSON.stringify({
          review_note: document.getElementById("rejectNoteInput").value.trim() || null,
        }),
      });
      rejectModal.hide();
      await refreshRequests();
      showAlert("success", data.message);
    } catch (err) {
      rejectModal.hide();
      showAlert("danger", err.message || "Unable to reject access request.");
    } finally {
      confirmRejectBtn.disabled = false;
    }
  });

  copyBtn.addEventListener("click", async () => {
    const pwd = document.getElementById("onboardPassword").textContent || "";
    try {
      await navigator.clipboard.writeText(pwd);
      copyBtn.innerHTML = '<i class="bi bi-check2 me-1"></i>Copied';
    } catch (_err) {
      copyBtn.textContent = "Select & copy";
    }
  });

  updateCounts();
  renderTable();
})();
