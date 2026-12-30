(function () {
  const FIELD_LABELS = {
    email: "Email address",
    password: "Password",
    event_type: "Event type",
    program: "Program",
    title: "Event title",
    event_date: "Event date",
    event_time: "Event time",
    target_audience: "Target audience",
    registration_goal: "Registration goal",
    paid_budget: "Paid marketing budget",
    budget: "Campaign budget",
    campaigns: "Campaign selection",
    full_name: "Full name",
    reason: "Reason for access",
    role: "Assigned role",
    review_note: "Review note",
  };

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") || "" : "";
  }

  function humanizeFieldName(raw) {
    if (!raw || raw === "body") return "";
    if (FIELD_LABELS[raw]) return FIELD_LABELS[raw];
    return String(raw)
      .replace(/_/g, " ")
      .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }

  function humanizeValidationItem(item) {
    const loc = Array.isArray(item.loc) ? item.loc : [];
    const rawField = loc.length ? String(loc[loc.length - 1]) : "";
    const label = humanizeFieldName(rawField);
    const type = String(item.type || "");
    let msg = String(item.msg || "").replace(/^Value error,\s*/i, "").trim();

    if (type === "missing" || /field required/i.test(msg)) {
      msg = label ? `${label} is required.` : "Please fill in all required fields.";
    } else if (type === "string_too_short") {
      if (rawField === "password") {
        msg = "Please enter your password.";
      } else if (item.ctx && item.ctx.min_length === 1) {
        msg = label ? `${label} is required.` : "This field is required.";
      } else if (item.ctx && item.ctx.min_length) {
        msg = label
          ? `${label} must be at least ${item.ctx.min_length} characters.`
          : `Must be at least ${item.ctx.min_length} characters.`;
      }
    } else if (type === "string_too_long" && item.ctx && item.ctx.max_length) {
      msg = label
        ? `${label} must be ${item.ctx.max_length} characters or fewer.`
        : `Must be ${item.ctx.max_length} characters or fewer.`;
    } else if (type === "greater_than" && item.ctx && item.ctx.gt !== undefined) {
      msg = label ? `${label} must be greater than ${item.ctx.gt}.` : msg;
    } else if (type === "greater_than_equal" && item.ctx && item.ctx.ge !== undefined) {
      msg = label ? `${label} must be ${item.ctx.ge} or higher.` : msg;
    } else if (type === "int_parsing" || type === "int_type") {
      msg = label ? `${label} must be a whole number.` : "Please enter a whole number.";
    } else if (type === "float_parsing" || type === "float_type") {
      msg = label ? `${label} must be a valid number.` : "Please enter a valid number.";
    } else if (msg) {
      msg = msg.charAt(0).toUpperCase() + msg.slice(1);
      if (!/[.!?]$/.test(msg)) msg += ".";
      if (label && !msg.toLowerCase().includes(label.toLowerCase())) {
        msg = `${label}: ${msg}`;
      }
    } else {
      msg = label ? `Please enter a valid ${label.toLowerCase()}.` : "Please check your input and try again.";
    }

    return { field: rawField, message: msg };
  }

  function statusFallbackMessage(status) {
    if (status === 400) return "We could not process that request. Please review your input and try again.";
    if (status === 401) return "Invalid email or password. Please check your credentials and try again.";
    if (status === 403) return "You do not have permission to perform this action.";
    if (status === 404) return "The requested record could not be found.";
    if (status === 409) return "This action is not allowed in the current state.";
    if (status === 422) return "Please check the highlighted fields and try again.";
    if (status >= 500) return "A server error occurred. Please try again in a moment.";
    return "Something went wrong. Please try again.";
  }

  function parseApiError(data, status) {
    const fieldErrors = {};
    const detail = data && data.detail !== undefined ? data.detail : null;

    if (typeof detail === "string" && detail.trim()) {
      return { message: detail.trim(), fieldErrors };
    }

    if (Array.isArray(detail) && detail.length > 0) {
      const messages = [];
      for (const item of detail) {
        if (item && typeof item === "object") {
          const parsed = humanizeValidationItem(item);
          if (parsed.field && !fieldErrors[parsed.field]) {
            fieldErrors[parsed.field] = parsed.message;
          }
          if (!messages.includes(parsed.message)) {
            messages.push(parsed.message);
          }
        } else if (typeof item === "string" && item.trim()) {
          messages.push(item.trim());
        }
      }
      if (messages.length > 0) {
        return { message: messages.join(" "), fieldErrors };
      }
    }

    if (detail && typeof detail === "object" && typeof detail.message === "string") {
      const validationErrors = Array.isArray(detail.errors) ? detail.errors : [];
      return { message: detail.message, fieldErrors, validationErrors };
    }

    return { message: statusFallbackMessage(status), fieldErrors, validationErrors: [] };
  }

  async function request(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      options.headers || {}
    );

    if (!options.skipCsrf && !["GET", "HEAD", "OPTIONS"].includes(method)) {
      const csrf = getCsrfToken();
      if (csrf) {
        headers["X-CSRF-Token"] = csrf;
      }
    }

    let response;
    try {
      response = await fetch(url, {
        ...options,
        method,
        headers,
        credentials: "same-origin",
      });
    } catch (_networkErr) {
      const err = new Error("Unable to reach the server. Please check that the application is running and try again.");
      err.status = 0;
      err.fieldErrors = {};
      throw err;
    }

    let data = null;
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      try {
        data = await response.json();
      } catch (_parseErr) {
        data = null;
      }
    }

    if (!response.ok) {
      const parsed = parseApiError(data, response.status);
      const err = new Error(parsed.message);
      err.status = response.status;
      err.fieldErrors = parsed.fieldErrors;
      err.validationErrors = parsed.validationErrors || [];
      err.payload = data;
      throw err;
    }

    return data;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async () => {
        logoutBtn.disabled = true;
        try {
          await request("/api/auth/logout", { method: "POST" });
        } finally {
          window.location.href = "/login";
        }
      });
    }
  });

  window.edmoApi = { request, getCsrfToken, parseApiError };
})();
