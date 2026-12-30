(function () {
  const host = document.getElementById("assetsHost");
  const dataTag = document.getElementById("initialAssetsData");
  if (!host || !dataTag) return;

  const state = JSON.parse(dataTag.textContent);
  const briefId = state.brief_id;
  const isLocked = state.plan_status === "launched";

  const alertBox = document.getElementById("studioAlert");
  const alertIcon = document.getElementById("studioAlertIcon");
  const alertText = document.getElementById("studioAlertText");
  const genAllBtn = document.getElementById("generateAssetsBtn");

  const editModalEl = document.getElementById("editAssetModal");
  const editModal = new bootstrap.Modal(editModalEl);
  const modalAlert = document.getElementById("modalValidationAlert");
  const modalFieldsHost = document.getElementById("editAssetFieldsHost");
  const editTitleInput = document.getElementById("editAssetTitle");
  const saveAssetBtn = document.getElementById("saveAssetBtn");

  let activeAsset = null;
  let workingFormFields = [];

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showAlert(type, message, errorItems = []) {
    alertBox.className = `alert alert-${type} d-flex align-items-start gap-2 small mb-3`;
    if (type === "success") alertIcon.className = "bi bi-check-circle-fill mt-1 flex-shrink-0";
    else if (type === "warning") alertIcon.className = "bi bi-exclamation-triangle-fill mt-1 flex-shrink-0";
    else alertIcon.className = "bi bi-exclamation-circle-fill mt-1 flex-shrink-0";

    let html = `<div>${escapeHtml(message)}</div>`;
    if (errorItems && errorItems.length) {
      html += `<ul class="mb-0 mt-1 ps-3">${errorItems.map((e) => `<li>${escapeHtml(e.message || e)}</li>`).join("")}</ul>`;
    }
    alertText.innerHTML = html;
    alertBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function hideAlert() {
    alertBox.classList.add("d-none");
    alertBox.classList.remove("d-flex");
  }

  function updateKpis() {
    const total = state.assets.length;
    const approved = state.assets.filter((a) => a.status === "approved").length;
    const invalid = state.assets.filter((a) => !a.validation_passed).length;
    const allOk = total > 0 && approved === total && invalid === 0;

    document.getElementById("kpiTotalAssets").textContent = String(total);
    document.getElementById("kpiApprovedAssets").textContent = String(approved);
    document.getElementById("kpiDraftMeta").textContent = `${total - approved} remaining in draft`;
    const invEl = document.getElementById("kpiInvalidAssets");
    invEl.textContent = String(invalid);
    invEl.className = `kpi-value ${invalid > 0 ? "text-danger" : "text-dark"}`;

    document.getElementById("kpiGateBadge").innerHTML = allOk
      ? '<span class="badge rounded-pill status-pill-approved"><span class="status-dot"></span>Ready for Launch</span>'
      : '<span class="badge rounded-pill status-pill-draft"><span class="status-dot"></span>Pending Approvals</span>';

    genAllBtn.innerHTML = `<i class="bi bi-stars me-1"></i>${total ? "Regenerate All Assets" : "Generate All Draft Assets"}`;
  }

  function renderAssetPreview(asset) {
    const c = asset.content_json || {};
    if (asset.asset_type === "ad_copy" && asset.channel === "Google Search") {
      const hs = (c.headlines || [])
        .map((h) => {
          const over = String(h || "").length > 30;
          return `<span class="badge ${over ? "bg-danger-subtle text-danger" : "bg-light text-dark border"} fw-normal me-1 mb-1">
            ${escapeHtml(h)} <strong class="ms-1">(${String(h || "").length}/30)</strong>
          </span>`;
        })
        .join("");
      const ds = (c.descriptions || [])
        .map((d) => {
          const over = String(d || "").length > 90;
          return `<div class="small ${over ? "text-danger fw-medium" : "text-secondary"} mb-1">
            ${escapeHtml(d)} <span class="text-muted">(${String(d || "").length}/90)</span>
          </div>`;
        })
        .join("");
      return `<div class="mb-2"><div class="text-muted small fw-semibold mb-1">Headlines (max 30 chars)</div>${hs}</div>
              <div><div class="text-muted small fw-semibold mb-1">Descriptions (max 90 chars)</div>${ds}</div>`;
    }

    if (asset.asset_type === "ad_copy" && asset.channel === "Email Marketing") {
      return `
        <div class="small mb-1"><strong>Subject:</strong> ${escapeHtml(c.subject)}</div>
        <div class="small text-muted mb-2"><strong>Preview:</strong> ${escapeHtml(c.preview_text)}</div>
        <pre class="bg-light border rounded p-3 small mb-2" style="white-space: pre-wrap; font-family: inherit;">${escapeHtml(c.body)}</pre>
        <div class="small"><strong>CTA:</strong> <span class="badge bg-primary-subtle text-primary">${escapeHtml(c.cta)}</span></div>`;
    }

    if (asset.asset_type === "ad_copy") {
      return `
        <div class="fw-semibold text-dark mb-1">${escapeHtml(c.headline)}</div>
        <div class="small text-secondary mb-2">${escapeHtml(c.primary_text)}</div>
        <div class="small"><strong>CTA:</strong> <span class="badge bg-primary-subtle text-primary">${escapeHtml(c.cta)}</span></div>`;
    }

    if (asset.asset_type === "landing_page") {
      const bullets = (c.highlights || []).map((h) => `<li>${escapeHtml(h)}</li>`).join("");
      return `
        <div class="fw-bold fs-6 text-dark mb-1">${escapeHtml(c.hero_headline)}</div>
        <div class="small text-primary mb-2">${escapeHtml(c.subheadline)}</div>
        <p class="small text-secondary mb-2">${escapeHtml(c.overview)}</p>
        <ul class="small text-secondary ps-3 mb-2">${bullets}</ul>
        <div class="small text-muted mb-2">${escapeHtml(c.event_details)}</div>
        <span class="badge bg-primary-subtle text-primary">${escapeHtml(c.cta_text)}</span>`;
    }

    // Registration Form
    const fieldsHtml = (c.fields || [])
      .map((f) => {
        const isConsent = f.type === "checkbox";
        return `<li class="d-flex align-items-center justify-content-between py-1 border-bottom border-light">
          <span class="small ${isConsent ? "fw-semibold text-success" : "text-dark"}">
            ${isConsent ? '<i class="bi bi-check-square-fill me-1"></i>' : ""}${escapeHtml(f.label)}
          </span>
          <span class="badge bg-light text-secondary border fw-normal">${escapeHtml(f.type)}${f.required ? " · required" : ""}</span>
        </li>`;
      })
      .join("");
    return `
      <div class="fw-semibold text-dark mb-1">${escapeHtml(c.form_title)}</div>
      <div class="small text-secondary mb-2">${escapeHtml(c.intro_text)}</div>
      <ul class="list-unstyled mb-2">${fieldsHtml}</ul>
      <span class="badge bg-primary-subtle text-primary">${escapeHtml(c.submit_label)}</span>`;
  }

  function typeLabel(asset) {
    if (asset.asset_type === "landing_page") return "Landing Page";
    if (asset.asset_type === "registration_form") return "Registration Form";
    return asset.channel || "Ad Copy";
  }

  function renderAssets() {
    updateKpis();
    if (!state.assets.length) {
      host.innerHTML = `
        <div class="surface-card p-5 text-center">
          <div class="empty-state-icon mx-auto mb-3"><i class="bi bi-pencil-square"></i></div>
          <h3 class="h6 fw-bold mb-1">No content drafts yet</h3>
          <p class="text-muted small mb-0 mx-auto" style="max-width: 440px;">
            Click <strong>Generate All Draft Assets</strong> to create channel-specific ad copy, a landing page, and a registration form with an email consent checkbox.
          </p>
        </div>`;
      return;
    }

    host.innerHTML = state.assets
      .map((a) => {
        const statusPill =
          a.status === "approved"
            ? '<span class="badge rounded-pill status-pill-approved"><span class="status-dot"></span>Approved</span>'
            : '<span class="badge rounded-pill status-pill-draft"><span class="status-dot"></span>Draft</span>';
        const valPill = a.validation_passed
          ? '<span class="badge rounded-pill bg-success-subtle text-success"><i class="bi bi-shield-check me-1"></i>Compliant</span>'
          : `<span class="badge rounded-pill bg-danger-subtle text-danger"><i class="bi bi-exclamation-triangle me-1"></i>${a.validation_errors.length} Validation Issue(s)</span>`;
        const errList =
          !a.validation_passed && a.validation_errors.length
            ? `<div class="alert alert-danger py-2 px-3 small mt-3 mb-0">
                 <strong>Approval blocked by server validation:</strong>
                 <ul class="mb-0 mt-1 ps-3">
                   ${a.validation_errors.map((e) => `<li>${escapeHtml(e.message)}</li>`).join("")}
                 </ul>
               </div>`
            : "";

        return `
          <div class="surface-card p-4" data-asset-id="${a.id}">
            <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3 pb-3 border-bottom">
              <div>
                <div class="d-flex flex-wrap align-items-center gap-2 mb-1">
                  <span class="badge bg-primary-subtle text-primary fw-semibold">${escapeHtml(typeLabel(a))}</span>
                  ${statusPill}
                  ${valPill}
                  <span class="badge bg-light text-muted border fw-normal">v${a.variant_index + 1} · ${escapeHtml(a.generator_used)}</span>
                </div>
                <h3 class="h6 fw-bold mb-0">${escapeHtml(a.title)}</h3>
                ${
                  a.approved_by_email
                    ? `<div class="small text-muted mt-1">Approved by ${escapeHtml(a.approved_by_email)}</div>`
                    : ""
                }
              </div>
              <div class="d-flex flex-wrap gap-1">
                <button type="button" class="btn btn-sm btn-outline-secondary btn-edit-asset" data-id="${a.id}" ${isLocked ? "disabled" : ""}>
                  <i class="bi bi-pencil me-1"></i>Edit
                </button>
                <button type="button" class="btn btn-sm btn-outline-secondary btn-regen-asset" data-id="${a.id}" ${isLocked ? "disabled" : ""}>
                  <i class="bi bi-arrow-repeat me-1"></i>Regenerate
                </button>
                <button type="button" class="btn btn-sm btn-success btn-approve-asset" data-id="${a.id}" ${isLocked ? "disabled" : ""}>
                  <i class="bi bi-check2-circle me-1"></i>${a.status === "approved" ? "Re-verify" : "Approve"}
                </button>
              </div>
            </div>
            ${renderAssetPreview(a)}
            ${errList}
          </div>`;
      })
      .join("");

    host.querySelectorAll(".btn-edit-asset").forEach((btn) => {
      btn.addEventListener("click", () => openEditModal(Number(btn.dataset.id)));
    });
    host.querySelectorAll(".btn-regen-asset").forEach((btn) => {
      btn.addEventListener("click", () => handleRegenerate(Number(btn.dataset.id), btn));
    });
    host.querySelectorAll(".btn-approve-asset").forEach((btn) => {
      btn.addEventListener("click", () => handleApprove(Number(btn.dataset.id), btn));
    });
  }

  function bindCharCounter(inputEl, counterEl, maxLen) {
    const update = () => {
      const len = inputEl.value.length;
      counterEl.textContent = `${len}/${maxLen}`;
      counterEl.className = `small fw-semibold ${len > maxLen ? "text-danger" : "text-muted"}`;
    };
    inputEl.addEventListener("input", update);
    update();
  }

  function renderFormFieldsEditor() {
    const container = document.getElementById("regFieldsEditor");
    if (!container) return;
    container.innerHTML = workingFormFields
      .map(
        (f, idx) => `
        <div class="border rounded-3 p-2 mb-2 bg-light">
          <div class="row g-2 align-items-center">
            <div class="col-md-5">
              <input type="text" class="form-control form-control-sm rf-label" data-idx="${idx}" value="${escapeHtml(f.label)}" placeholder="Field label">
            </div>
            <div class="col-md-3">
              <select class="form-select form-select-sm rf-type" data-idx="${idx}">
                ${["text", "email", "tel", "select", "checkbox"]
                  .map((t) => `<option value="${t}" ${f.type === t ? "selected" : ""}>${t}</option>`)
                  .join("")}
              </select>
            </div>
            <div class="col-md-2">
              <div class="form-check small">
                <input class="form-check-input rf-req" type="checkbox" data-idx="${idx}" ${f.required ? "checked" : ""}>
                <label class="form-check-label">Req</label>
              </div>
            </div>
            <div class="col-md-2 text-end">
              <button type="button" class="btn btn-sm btn-outline-danger rf-remove" data-idx="${idx}" title="Remove field">
                <i class="bi bi-trash"></i>
              </button>
            </div>
          </div>
        </div>`
      )
      .join("");

    container.querySelectorAll(".rf-label").forEach((el) => {
      el.addEventListener("input", () => {
        workingFormFields[Number(el.dataset.idx)].label = el.value;
      });
    });
    container.querySelectorAll(".rf-type").forEach((el) => {
      el.addEventListener("change", () => {
        workingFormFields[Number(el.dataset.idx)].type = el.value;
      });
    });
    container.querySelectorAll(".rf-req").forEach((el) => {
      el.addEventListener("change", () => {
        workingFormFields[Number(el.dataset.idx)].required = el.checked;
      });
    });
    container.querySelectorAll(".rf-remove").forEach((el) => {
      el.addEventListener("click", () => {
        workingFormFields.splice(Number(el.dataset.idx), 1);
        renderFormFieldsEditor();
      });
    });
  }

  function openEditModal(assetId) {
    const asset = state.assets.find((a) => a.id === assetId);
    if (!asset) return;
    activeAsset = asset;
    modalAlert.classList.add("d-none");
    editTitleInput.value = asset.title;
    document.getElementById("editAssetModalTitle").textContent = `Edit ${typeLabel(asset)}`;
    document.getElementById("editAssetModalSub").textContent =
      "Saving edits resets approval status to Draft and re-runs server-side validation.";

    const c = asset.content_json || {};
    if (asset.asset_type === "ad_copy" && asset.channel === "Google Search") {
      const headlines = c.headlines || ["", "", ""];
      const descriptions = c.descriptions || ["", ""];
      modalFieldsHost.innerHTML = `
        <div class="mb-3">
          <div class="fw-semibold small mb-2">Headlines (maximum 30 characters each)</div>
          ${headlines
            .map(
              (h, i) => `
              <div class="mb-2">
                <div class="d-flex justify-content-between">
                  <label class="small text-muted">Headline #${i + 1}</label>
                  <span id="ghCount${i}" class="small text-muted"></span>
                </div>
                <input type="text" class="form-control gh-input" id="ghInput${i}" value="${escapeHtml(h)}">
              </div>`
            )
            .join("")}
        </div>
        <div class="mb-3">
          <div class="fw-semibold small mb-2">Descriptions (maximum 90 characters each)</div>
          ${descriptions
            .map(
              (d, i) => `
              <div class="mb-2">
                <div class="d-flex justify-content-between">
                  <label class="small text-muted">Description #${i + 1}</label>
                  <span id="gdCount${i}" class="small text-muted"></span>
                </div>
                <textarea rows="2" class="form-control gd-input" id="gdInput${i}">${escapeHtml(d)}</textarea>
              </div>`
            )
            .join("")}
        </div>
        <div class="mb-2">
          <label class="form-label small fw-semibold">Call to Action</label>
          <input type="text" id="gCta" class="form-control" value="${escapeHtml(c.cta || "Register Now")}">
        </div>`;
      headlines.forEach((_, i) => bindCharCounter(document.getElementById(`ghInput${i}`), document.getElementById(`ghCount${i}`), 30));
      descriptions.forEach((_, i) => bindCharCounter(document.getElementById(`gdInput${i}`), document.getElementById(`gdCount${i}`), 90));
    } else if (asset.asset_type === "ad_copy" && asset.channel === "Email Marketing") {
      modalFieldsHost.innerHTML = `
        <div class="mb-3"><label class="form-label small fw-semibold">Subject Line</label><input type="text" id="emSubject" class="form-control" value="${escapeHtml(c.subject)}"></div>
        <div class="mb-3"><label class="form-label small fw-semibold">Preview Text</label><input type="text" id="emPreview" class="form-control" value="${escapeHtml(c.preview_text)}"></div>
        <div class="mb-3"><label class="form-label small fw-semibold">Email Body</label><textarea id="emBody" rows="6" class="form-control">${escapeHtml(c.body)}</textarea></div>
        <div class="mb-2"><label class="form-label small fw-semibold">Call to Action</label><input type="text" id="emCta" class="form-control" value="${escapeHtml(c.cta)}"></div>`;
    } else if (asset.asset_type === "ad_copy") {
      modalFieldsHost.innerHTML = `
        <div class="mb-3"><label class="form-label small fw-semibold">Headline</label><input type="text" id="socHeadline" class="form-control" value="${escapeHtml(c.headline)}"></div>
        <div class="mb-3"><label class="form-label small fw-semibold">Primary Text</label><textarea id="socBody" rows="4" class="form-control">${escapeHtml(c.primary_text)}</textarea></div>
        <div class="mb-2"><label class="form-label small fw-semibold">Call to Action</label><input type="text" id="socCta" class="form-control" value="${escapeHtml(c.cta)}"></div>`;
    } else if (asset.asset_type === "landing_page") {
      const hs = c.highlights || ["", "", ""];
      modalFieldsHost.innerHTML = `
        <div class="mb-3"><label class="form-label small fw-semibold">Hero Headline</label><input type="text" id="lpHero" class="form-control" value="${escapeHtml(c.hero_headline)}"></div>
        <div class="mb-3"><label class="form-label small fw-semibold">Subheadline</label><input type="text" id="lpSub" class="form-control" value="${escapeHtml(c.subheadline)}"></div>
        <div class="mb-3"><label class="form-label small fw-semibold">Overview Copy</label><textarea id="lpOverview" rows="4" class="form-control">${escapeHtml(c.overview)}</textarea></div>
        <div class="mb-3">
          <label class="form-label small fw-semibold">Highlights (one per line)</label>
          <textarea id="lpHighlights" rows="3" class="form-control">${escapeHtml(hs.join("\n"))}</textarea>
        </div>
        <div class="mb-3"><label class="form-label small fw-semibold">Event Details Line</label><input type="text" id="lpDetails" class="form-control" value="${escapeHtml(c.event_details)}"></div>
        <div class="mb-2"><label class="form-label small fw-semibold">CTA Button Text</label><input type="text" id="lpCta" class="form-control" value="${escapeHtml(c.cta_text)}"></div>`;
    } else {
      workingFormFields = JSON.parse(JSON.stringify(c.fields || []));
      modalFieldsHost.innerHTML = `
        <div class="mb-3"><label class="form-label small fw-semibold">Form Title</label><input type="text" id="rfTitle" class="form-control" value="${escapeHtml(c.form_title)}"></div>
        <div class="mb-3"><label class="form-label small fw-semibold">Intro Copy</label><textarea id="rfIntro" rows="2" class="form-control">${escapeHtml(c.intro_text)}</textarea></div>
        <div class="mb-3"><label class="form-label small fw-semibold">Submit Button Label</label><input type="text" id="rfSubmit" class="form-control" value="${escapeHtml(c.submit_label)}"></div>
        <div class="d-flex justify-content-between align-items-center mb-2">
          <span class="small fw-semibold">Form Fields (email consent checkbox required for approval)</span>
          <button type="button" id="addRegFieldBtn" class="btn btn-sm btn-outline-primary"><i class="bi bi-plus-lg me-1"></i>Add Field</button>
        </div>
        <div id="regFieldsEditor"></div>`;
      renderFormFieldsEditor();
      document.getElementById("addRegFieldBtn").addEventListener("click", () => {
        workingFormFields.push({ name: `custom_${workingFormFields.length + 1}`, label: "New Field", type: "text", required: false });
        renderFormFieldsEditor();
      });
    }

    editModal.show();
  }

  function collectModalContent() {
    if (activeAsset.asset_type === "ad_copy" && activeAsset.channel === "Google Search") {
      return {
        format: "google_search",
        headlines: Array.from(modalFieldsHost.querySelectorAll(".gh-input")).map((el) => el.value),
        descriptions: Array.from(modalFieldsHost.querySelectorAll(".gd-input")).map((el) => el.value),
        cta: document.getElementById("gCta").value,
      };
    }
    if (activeAsset.asset_type === "ad_copy" && activeAsset.channel === "Email Marketing") {
      return {
        format: "email",
        subject: document.getElementById("emSubject").value,
        preview_text: document.getElementById("emPreview").value,
        body: document.getElementById("emBody").value,
        cta: document.getElementById("emCta").value,
      };
    }
    if (activeAsset.asset_type === "ad_copy") {
      return {
        format: "social",
        headline: document.getElementById("socHeadline").value,
        primary_text: document.getElementById("socBody").value,
        cta: document.getElementById("socCta").value,
      };
    }
    if (activeAsset.asset_type === "landing_page") {
      return {
        hero_headline: document.getElementById("lpHero").value,
        subheadline: document.getElementById("lpSub").value,
        overview: document.getElementById("lpOverview").value,
        highlights: document.getElementById("lpHighlights").value.split("\n").map((s) => s.trim()).filter(Boolean),
        event_details: document.getElementById("lpDetails").value,
        cta_text: document.getElementById("lpCta").value,
      };
    }
    return {
      form_title: document.getElementById("rfTitle").value,
      intro_text: document.getElementById("rfIntro").value,
      submit_label: document.getElementById("rfSubmit").value,
      fields: workingFormFields,
    };
  }

  function replaceAssetInState(updated) {
    const idx = state.assets.findIndex((a) => a.id === updated.id);
    if (idx !== -1) state.assets[idx] = updated;
    renderAssets();
  }

  saveAssetBtn.addEventListener("click", async () => {
    if (!activeAsset) return;
    modalAlert.classList.add("d-none");
    saveAssetBtn.disabled = true;
    try {
      const updated = await window.edmoApi.request(`/api/assets/${activeAsset.id}`, {
        method: "PUT",
        body: JSON.stringify({
          title: editTitleInput.value.trim(),
          content_json: collectModalContent(),
        }),
      });
      replaceAssetInState(updated);
      editModal.hide();
      if (updated.validation_passed) {
        showAlert("success", `Saved '${updated.title}'. Status is Draft — click Approve once ready.`);
      } else {
        showAlert("warning", `Saved '${updated.title}', but server validation flagged issues that must be fixed before approval:`, updated.validation_errors);
      }
    } catch (err) {
      modalAlert.textContent = err.message || "Unable to save asset.";
      modalAlert.classList.remove("d-none");
    } finally {
      saveAssetBtn.disabled = false;
    }
  });

  async function handleRegenerate(assetId, btn) {
    hideAlert();
    btn.disabled = true;
    try {
      const updated = await window.edmoApi.request(`/api/assets/${assetId}/regenerate`, { method: "POST" });
      replaceAssetInState(updated);
      showAlert("success", `Regenerated '${updated.title}' (variant ${updated.variant_index + 1}). Status reset to Draft.`);
    } catch (err) {
      showAlert("danger", err.message || "Failed to regenerate asset.");
    } finally {
      btn.disabled = isLocked;
    }
  }

  async function handleApprove(assetId, btn) {
    hideAlert();
    btn.disabled = true;
    try {
      const approved = await window.edmoApi.request(`/api/assets/${assetId}/approve`, { method: "POST" });
      replaceAssetInState(approved);
      showAlert("success", `Approved '${approved.title}'.`);
    } catch (err) {
      // Refresh asset list so inline card validation badges reflect fresh backend errors
      try {
        const refreshed = await window.edmoApi.request(`/api/briefs/${briefId}/assets`);
        state.assets = refreshed.assets;
        renderAssets();
      } catch (_ignore) {}
      showAlert("danger", err.message || "Approval blocked by validation rules.", err.validationErrors || []);
    } finally {
      btn.disabled = isLocked;
    }
  }

  if (genAllBtn) {
    genAllBtn.addEventListener("click", async () => {
      hideAlert();
      genAllBtn.disabled = true;
      genAllBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Generating...';
      try {
        const resp = await window.edmoApi.request(`/api/briefs/${briefId}/assets/generate`, { method: "POST" });
        state.assets = resp.assets;
        renderAssets();
        showAlert("success", resp.message || "Draft assets generated.");
      } catch (err) {
        showAlert("danger", err.message || "Failed to generate assets.");
      } finally {
        genAllBtn.disabled = state.plan_status !== "approved";
        updateKpis();
      }
    });
  }

  renderAssets();
})();
