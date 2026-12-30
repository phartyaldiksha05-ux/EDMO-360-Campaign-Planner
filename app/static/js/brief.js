(function () {
  const form = document.getElementById("briefForm");
  if (!form) return;

  const alertBox = document.getElementById("briefAlert");
  const alertText = document.getElementById("briefAlertText");
  const alertIcon = document.getElementById("briefAlertIcon");
  const saveBtn = document.getElementById("saveBriefBtn");
  const briefId = form.dataset.briefId;
  const isEdit = Boolean(briefId);

  const FIELDS = [
    "event_type",
    "program",
    "title",
    "event_date",
    "event_time",
    "target_audience",
    "registration_goal",
    "paid_budget",
  ];

  function showAlert(type, message) {
    alertBox.className = `alert alert-${type} d-flex align-items-start gap-2 small mb-3`;
    alertIcon.className =
      type === "success"
        ? "bi bi-check-circle-fill mt-1 flex-shrink-0"
        : "bi bi-exclamation-circle-fill mt-1 flex-shrink-0";
    alertText.textContent = message;
    alertBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function hideAlert() {
    alertBox.classList.add("d-none");
    alertBox.classList.remove("d-flex");
  }

  function setFieldError(name, message) {
    const input = document.getElementById(name);
    const fb = form.querySelector(`[data-feedback="${name}"]`);
    if (input) {
      input.classList.add("is-invalid");
      input.setAttribute("aria-invalid", "true");
    }
    if (fb) {
      fb.textContent = message;
      fb.classList.add("d-block");
    }
  }

  function clearFieldError(name) {
    const input = document.getElementById(name);
    const fb = form.querySelector(`[data-feedback="${name}"]`);
    if (input) {
      input.classList.remove("is-invalid");
      input.removeAttribute("aria-invalid");
    }
    if (fb) {
      fb.classList.remove("d-block");
    }
  }

  function clearAllErrors() {
    hideAlert();
    FIELDS.forEach(clearFieldError);
  }

  FIELDS.forEach((name) => {
    const el = document.getElementById(name);
    if (!el) return;
    el.addEventListener("input", () => clearFieldError(name));
    el.addEventListener("change", () => clearFieldError(name));
  });

  function validateFormClientSide() {
    let firstInvalid = null;
    const mark = (name, msg) => {
      setFieldError(name, msg);
      if (!firstInvalid) firstInvalid = document.getElementById(name);
    };

    const eventType = document.getElementById("event_type").value.trim();
    const program = document.getElementById("program").value.trim();
    const title = document.getElementById("title").value.trim();
    const eventDate = document.getElementById("event_date").value.trim();
    const eventTime = document.getElementById("event_time").value.trim();
    const audience = document.getElementById("target_audience").value.trim();
    const goalRaw = document.getElementById("registration_goal").value.trim();
    const budgetRaw = document.getElementById("paid_budget").value.trim();

    if (!eventType) mark("event_type", "Please select an event type.");
    if (program.length < 2) mark("program", "Please enter the academic program (at least 2 characters).");
    if (title.length < 3) mark("title", "Please enter an event title (at least 3 characters).");
    if (!eventDate) mark("event_date", "Please select a valid event date.");
    if (!eventTime) mark("event_time", "Please select a valid event time.");
    if (audience.length < 5) mark("target_audience", "Please describe the target audience (at least 5 characters).");

    const goal = Number(goalRaw);
    if (!goalRaw || !Number.isInteger(goal) || goal <= 0) {
      mark("registration_goal", "Registration goal must be a whole number of at least 1.");
    }

    const budget = Number(budgetRaw);
    if (budgetRaw === "" || Number.isNaN(budget) || budget < 0) {
      mark("paid_budget", "Paid marketing budget must be $0.00 or higher.");
    }

    if (firstInvalid) {
      showAlert("danger", "Please review the highlighted fields before saving.");
      firstInvalid.focus();
      return null;
    }

    return {
      event_type: eventType,
      program,
      title,
      event_date: eventDate,
      event_time: eventTime,
      target_audience: audience,
      registration_goal: goal,
      paid_budget: Math.round(budget * 100) / 100,
    };
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearAllErrors();

    const payload = validateFormClientSide();
    if (!payload) return;

    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Saving...';
    }

    try {
      const url = isEdit ? `/api/briefs/${briefId}` : "/api/briefs";
      const method = isEdit ? "PUT" : "POST";
      const saved = await window.edmoApi.request(url, {
        method,
        body: JSON.stringify(payload),
      });

      if (!isEdit) {
        window.location.href = `/briefs/${saved.id}/campaigns`;
        return;
      }

      const resetNote =
        saved.plan_status === "draft"
          ? "Event brief saved. Plan status is Draft — approve the campaign plan before generating content."
          : "Event brief updated successfully.";
      showAlert("success", resetNote);
    } catch (err) {
      const fieldErrors = err.fieldErrors || {};
      Object.entries(fieldErrors).forEach(([field, msg]) => setFieldError(field, msg));
      showAlert("danger", err.message || "Unable to save event brief. Please check your inputs and try again.");
    } finally {
      if (saveBtn) {
        saveBtn.disabled = false;
        saveBtn.innerHTML = isEdit
          ? '<i class="bi bi-check2 me-1"></i>Save Changes'
          : '<i class="bi bi-check2 me-1"></i>Create Brief &amp; Continue';
      }
    }
  });
})();
