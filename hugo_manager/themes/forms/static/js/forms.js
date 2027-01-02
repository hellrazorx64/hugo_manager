(function () {
  const root = document.getElementById("hugo-form-app");
  if (!root) return;

  const formKey = (root.dataset.formKey || "contact").trim();
  const formApiBase = (root.dataset.formApi || "/api/form").replace(/\/+$/, "");
  const siteName = root.dataset.siteName || "";
  const returnUrl = root.dataset.returnUrl || "";

  const endpoint = formApiBase.endsWith("/" + formKey)
    ? formApiBase
    : `${formApiBase}/${encodeURIComponent(formKey)}`;

  const elForm = document.getElementById("hugo-dynamic-form");
  const elError = document.getElementById("hugo-form-error");
  const elPrivacy = document.getElementById("hugo-form-privacy");
  const elSubmit = document.getElementById("hugo-form-submit");
  const elConfirm = document.getElementById("hugo-form-confirmation");
  const elReturnBtn = document.getElementById("hugo-form-return-btn");

  const defaultSubmitText = elSubmit ? elSubmit.textContent.trim() : "Envoyer";

  function showError(msg) {
    if (!elError) return;
    elError.textContent = msg;
    elError.hidden = false;
    elError.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function clearError() {
    if (!elError) return;
    elError.hidden = true;
    elError.textContent = "";
  }

  function formatPhone(raw) {
    const digits = (raw || "").replace(/\D/g, "").slice(0, 10);
    if (digits.length === 0) return "";
    if (digits.length <= 3) return `(${digits}`;
    if (digits.length <= 6) return `(${digits.slice(0, 3)}) ${digits.slice(3)}`;
    return `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}`;
  }

  elForm.querySelectorAll('input[data-phone-mask="true"]').forEach((input) => {
    input.addEventListener("input", () => {
      input.value = formatPhone(input.value);
    });
  });

  if (elReturnBtn) {
    elReturnBtn.addEventListener("click", () => {
      if (window.parent && window.parent !== window) {
        window.parent.postMessage({ type: "close-form-modal" }, "*");
        window.parent.postMessage({ type: "close-scheduling-modal" }, "*");
      } else if (returnUrl) {
        window.location.href = returnUrl;
      } else {
        window.close();
      }
    });
  }

  elForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearError();

    // Validate required inputs & radio/checkbox groups
    const requiredFieldsets = elForm.querySelectorAll('fieldset[data-required="true"]');
    for (const fs of requiredFieldsets) {
      const checked = fs.querySelector("input:checked");
      if (!checked) {
        const label = fs.dataset.fieldLabel || "Ce champ";
        showError(`Veuillez sélectionner une option pour « ${label} ».`);
        fs.scrollIntoView({ behavior: "smooth", block: "center" });
        return;
      }
    }

    if (!elForm.checkValidity()) {
      const firstInvalid = elForm.querySelector(":invalid");
      if (firstInvalid === elPrivacy) {
        showError("Veuillez accepter la Politique de confidentialité pour continuer.");
      } else {
        const wrapper = firstInvalid && firstInvalid.closest("[data-field-label]");
        const label = wrapper ? wrapper.dataset.fieldLabel : "";
        showError(
          label
            ? `Veuillez remplir correctement le champ « ${label} ».`
            : "Veuillez remplir tous les champs obligatoires."
        );
      }
      if (firstInvalid) firstInvalid.focus();
      return;
    }

    // Validate optional phone format if partially filled
    const phoneInputs = elForm.querySelectorAll('input[data-phone-mask="true"]');
    for (const pInput of phoneInputs) {
      const digits = (pInput.value || "").replace(/\D/g, "");
      if (digits.length > 0 && digits.length < 10) {
        showError("Le numéro de téléphone doit contenir 10 chiffres : (450) 555-5555.");
        pInput.focus();
        return;
      }
    }

    if (elPrivacy && !elPrivacy.checked) {
      showError("Veuillez accepter la Politique de confidentialité pour continuer.");
      return;
    }

    const fd = new FormData(elForm);
    const fieldsMap = {};
    const summaryLines = [];

    elForm.querySelectorAll("[data-field-name]").forEach((el) => {
      const fname = el.dataset.fieldName;
      const flabel = el.dataset.fieldLabel || fname;
      const values = fd.getAll(fname).map((v) => String(v).trim()).filter(Boolean);
      const val = values.length > 1 ? values : (values[0] || "");
      fieldsMap[fname] = val;
      if (values.length > 0) {
        summaryLines.push(`${flabel} : ${values.join(", ")}`);
      }
    });

    const payload = {
      form_key: formKey,
      site: siteName,
      name: String(fd.get("name") || fd.get("full_name") || "").trim(),
      email: String(fd.get("email") || "").trim(),
      phone: formatPhone(String(fd.get("phone") || "")),
      message: summaryLines.join("\n"),
      fields: fieldsMap,
      privacy_accepted: true,
      turnstile_token: String(fd.get("cf-turnstile-response") || ""),
    };

    elSubmit.disabled = true;
    elSubmit.textContent = "Envoi en cours...";

    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) {
        const text = await resp.text();
        throw new Error(text || `HTTP ${resp.status}`);
      }

      elForm.hidden = true;
      elConfirm.hidden = false;
      elConfirm.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      showError("Impossible d'envoyer le formulaire : " + err.message);
      elSubmit.disabled = false;
      elSubmit.textContent = defaultSubmitText;
    }
  });
})();
