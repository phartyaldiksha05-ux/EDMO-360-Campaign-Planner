(function () {
  const form = document.getElementById("requestAccessForm");
  if (!form) return;

  const successCard = document.getElementById("requestSuccessCard");
  const successMsg = document.getElementById("requestSuccessMsg");
  const alertBox = document.getElementById("requestAlert");
  const alertIcon = document.getElementById("requestAlertIcon");
  const alertText = document.getElementById("requestAlertText");
  const submitBtn = document.getElementById("requestSubmitBtn");
  const spinner = document.getElementById("requestSpinner");
  const submitLabel = document.getElementById("requestSubmitLabel");
  const submitArrow = document.getElementById("requestSubmitArrow");

  const FIELDS = ["full_name", "email", "reason"];

  function showBanner(type, message) {
    alertBox.className = `alert alert-${type} d-flex align-items-start gap-2 small py-2 px-3 mb-3`;
    alertIcon.className =
      type === "warning"
        ? "bi bi-exclamation-triangle-fill mt-1 flex-shrink-0"
        : "bi bi-exclamation-circle-fill mt-1 flex-shrink-0";
    alertText.textContent = message;
  }

  function hideBanner() {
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
    if (fb) fb.classList.remove("d-block");
  }

  function setLoading(isLoading) {
    submitBtn.disabled = isLoading;
    spinner.classList.toggle("d-none", !isLoading);
    submitArrow.classList.toggle("d-none", isLoading);
    submitLabel.textContent = isLoading ? "Submitting request..." : "Submit Access Request";
  }

  function isValidEmail(val) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val);
  }

  FIELDS.forEach((name) => {
    const el = document.getElementById(name);
    if (el) {
      el.addEventListener("input", () => {
        clearFieldError(name);
        hideBanner();
      });
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    hideBanner();
    FIELDS.forEach(clearFieldError);

    const fullName = document.getElementById("full_name").value.trim();
    const email = document.getElementById("email").value.trim();
    const reason = document.getElementById("reason").value.trim();
    let firstInvalid = null;
    const mark = (name, msg) => {
      setFieldError(name, msg);
      if (!firstInvalid) firstInvalid = document.getElementById(name);
    };

    if (fullName.length < 2) {
      mark("full_name", "Please enter your full name (at least 2 characters).");
    }
    if (!email) {
      mark("email", "Please enter your university email address.");
    } else if (!isValidEmail(email)) {
      mark("email", "Please enter a valid email address (for example, name@connected.example.edu).");
    }
    if (reason.length < 10) {
      mark("reason", "Please provide a brief reason for access (at least 10 characters).");
    }

    if (firstInvalid) {
      showBanner("danger", "Please review the highlighted fields before submitting.");
      firstInvalid.focus();
      return;
    }

    setLoading(true);
    try {
      const data = await window.edmoApi.request("/api/access-requests", {
        method: "POST",
        body: JSON.stringify({ full_name: fullName, email, reason }),
        skipCsrf: true,
      });
      form.classList.add("d-none");
      successMsg.textContent =
        data.message ||
        "Your access request has been received and is pending review by a Marketing administrator.";
      successCard.classList.remove("d-none");
    } catch (err) {
      const fieldErrors = err.fieldErrors || {};
      Object.entries(fieldErrors).forEach(([field, msg]) => setFieldError(field, msg));
      if (err.status === 409) {
        showBanner("warning", err.message);
      } else {
        showBanner("danger", err.message || "Unable to submit your request. Please try again.");
      }
      setLoading(false);
    }
  });
})();
