(function () {
  const root = document.getElementById("scheduling-app");
  if (!root) return;

  const availabilityUrl = root.dataset.availabilityUrl || "/availability.json";
  const bookingApi = root.dataset.bookingApi || "/api/book";
  const siteName = root.dataset.siteName || "M-Toi";
  const returnUrl = root.dataset.returnUrl || "";

  const elLoading = document.getElementById("sched-loading");
  const elError = document.getElementById("sched-error");
  const elPicker = document.getElementById("sched-picker");
  const elMonthLabel = document.getElementById("sched-month-label");
  const elPrevMonth = document.getElementById("sched-prev-month");
  const elNextMonth = document.getElementById("sched-next-month");
  const elCalendar = document.getElementById("sched-calendar");
  const elSlotsTitle = document.getElementById("sched-slots-title");
  const elSlots = document.getElementById("sched-slots");
  const elForm = document.getElementById("sched-form");
  const elSummary = document.getElementById("sched-selected-summary");
  const elMeetingMode = document.getElementById("sched-meeting-mode");
  const elPhone = document.getElementById("sched-phone");
  const elPhoneLabel = document.getElementById("sched-phone-label");
  const elPrivacy = document.getElementById("sched-privacy");
  const elSubmit = document.getElementById("sched-submit");
  const elConfirm = document.getElementById("sched-confirmation");
  const elConfirmText = document.getElementById("sched-confirm-text");
  const elReturnBtn = document.getElementById("sched-return-btn");

  const MONTHS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre"
  ];
  const DAYS_FR = [
    "dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"
  ];

  let daysByIso = {};
  let firstAvailableDate = null;
  let currentYear = new Date().getFullYear();
  let currentMonth = new Date().getMonth();
  let selectedDay = null;
  let selectedSlot = null;

  function showError(msg) {
    elError.textContent = msg;
    elError.hidden = false;
  }

  function formatPhone(raw) {
    const digits = (raw || "").replace(/\D/g, "").slice(0, 10);
    if (digits.length === 0) return "";
    if (digits.length <= 3) return `(${digits}`;
    if (digits.length <= 6) return `(${digits.slice(0, 3)})-${digits.slice(3)}`;
    return `(${digits.slice(0, 3)})-${digits.slice(3, 6)}-${digits.slice(6)}`;
  }

  function formatFrenchDate(isoDate) {
    const [y, m, d] = isoDate.split("-").map(Number);
    const dt = new Date(y, m - 1, d);
    const dayName = DAYS_FR[dt.getDay()];
    const dayNum = String(d).padStart(2, "0");
    const monthName = MONTHS_FR[m - 1];
    return `${dayName} le ${dayNum} ${monthName} ${y}`;
  }

  elPhone.addEventListener("input", () => {
    elPhone.value = formatPhone(elPhone.value);
  });

  function syncPhoneRequired() {
    const isPhone = elMeetingMode.value === "Téléphone";
    elPhone.required = isPhone;
    elPhoneLabel.textContent = isPhone ? "Numéro de téléphone *" : "Numéro de téléphone";
  }

  elMeetingMode.addEventListener("change", syncPhoneRequired);
  syncPhoneRequired();

  elPrivacy.addEventListener("invalid", () => {
    elPrivacy.setCustomValidity(
      "Vous devez prendre connaissance de la politique de confidentialité et cocher cette case"
    );
  });
  elPrivacy.addEventListener("change", () => {
    elPrivacy.setCustomValidity("");
  });

  function renderCalendar() {
    elMonthLabel.textContent = `${MONTHS_FR[currentMonth]} ${currentYear}`;
    elCalendar.innerHTML = "";

    const firstDay = new Date(currentYear, currentMonth, 1).getDay();
    const totalDays = new Date(currentYear, currentMonth + 1, 0).getDate();

    for (let i = 0; i < firstDay; i++) {
      const empty = document.createElement("div");
      empty.className = "sched-cal-cell is-empty";
      elCalendar.appendChild(empty);
    }

    for (let d = 1; d <= totalDays; d++) {
      const iso = `${currentYear}-${String(currentMonth + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
      const dayObj = daysByIso[iso];
      const cell = document.createElement("button");
      cell.type = "button";
      cell.className = "sched-cal-cell";
      cell.textContent = String(d);

      if (dayObj && dayObj.slots && dayObj.slots.length > 0) {
        cell.classList.add("is-available");
        if (selectedDay && selectedDay.date === iso) {
          cell.classList.add("is-selected");
        }
        cell.addEventListener("click", () => {
          selectedDay = dayObj;
          selectedSlot = null;
          elForm.hidden = true;
          renderCalendar();
          renderSlots(dayObj);
        });
      } else {
        cell.disabled = true;
      }

      elCalendar.appendChild(cell);
    }
  }

  function renderSlots(dayObj) {
    const firstSlot = dayObj.slots && dayObj.slots.length ? dayObj.slots[0].start : "";
    if (dayObj.date === firstAvailableDate && firstSlot) {
      elSlotsTitle.textContent = `Prochaine rencontre disponible : ${formatFrenchDate(dayObj.date)} à ${firstSlot}`;
    } else {
      elSlotsTitle.textContent = formatFrenchDate(dayObj.date);
    }
    elSlots.innerHTML = "";
    if (!dayObj.slots || !dayObj.slots.length) {
      elSlots.innerHTML = '<p class="sched-muted">Aucune plage disponible cette journée.</p>';
      return;
    }
    dayObj.slots.forEach((slot) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sched-chip";
      btn.textContent = `${slot.start} – ${slot.end}`;
      btn.addEventListener("click", () => {
        elSlots.querySelectorAll(".sched-chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        selectedSlot = slot;
        elSummary.textContent = `${formatFrenchDate(dayObj.date)} • ${slot.start} – ${slot.end}`;
        elForm.hidden = false;
        requestAnimationFrame(() => {
          window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
        });
      });
      elSlots.appendChild(btn);
    });
  }

  elPrevMonth.addEventListener("click", () => {
    currentMonth -= 1;
    if (currentMonth < 0) { currentMonth = 11; currentYear -= 1; }
    renderCalendar();
  });

  elNextMonth.addEventListener("click", () => {
    currentMonth += 1;
    if (currentMonth > 11) { currentMonth = 0; currentYear += 1; }
    renderCalendar();
  });

  elReturnBtn.addEventListener("click", () => {
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({ type: "close-scheduling-modal" }, "*");
    } else if (returnUrl) {
      window.location.href = returnUrl;
    } else {
      window.close();
    }
  });

  async function loadAvailability() {
    try {
      const resp = await fetch(availabilityUrl, { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      elLoading.hidden = true;
      if (!data.days || !data.days.length) {
        showError("Aucune disponibilité pour le moment. Veuillez réessayer bientôt.");
        return;
      }

      daysByIso = {};
      data.days.forEach((d) => { daysByIso[d.date] = d; });

      const first = data.days[0];
      firstAvailableDate = first.date;
      const [fy, fm] = first.date.split("-").map(Number);
      currentYear = fy;
      currentMonth = fm - 1;
      selectedDay = first;

      elPicker.hidden = false;
      renderCalendar();
      renderSlots(first);
    } catch (err) {
      elLoading.hidden = true;
      showError("Impossible de charger les disponibilités pour le moment.");
      console.error("Availability load failed:", err);
    }
  }

  elForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!selectedSlot) return;

    elError.hidden = true;

    const phoneDigits = (elPhone.value || "").replace(/\D/g, "");
    if (elMeetingMode.value === "Téléphone" && phoneDigits.length < 10) {
      showError("Veuillez entrer un numéro de téléphone complet au format (555)-555-5555.");
      elPhone.focus();
      return;
    }
    if (phoneDigits.length > 0 && phoneDigits.length < 10) {
      showError("Le numéro de téléphone doit contenir 10 chiffres : (555)-555-5555.");
      elPhone.focus();
      return;
    }
    if (!elPrivacy.checked) {
      showError("Veuillez accepter la Politique de confidentialité pour continuer.");
      return;
    }

    elSubmit.disabled = true;
    elSubmit.textContent = "Envoi en cours...";

    const fd = new FormData(elForm);
    const payload = {
      site: siteName,
      date: selectedDay.date,
      start: selectedSlot.start,
      end: selectedSlot.end,
      iso_start: selectedSlot.iso_start,
      iso_end: selectedSlot.iso_end,
      name: fd.get("name"),
      email: fd.get("email"),
      phone: formatPhone(fd.get("phone")),
      notes: `Mode de rencontre : ${elMeetingMode.value}`,
      meeting_mode: elMeetingMode.value,
      privacy_accepted: true,
      turnstile_token: fd.get("cf-turnstile-response") || "",
    };

    try {
      const resp = await fetch(bookingApi, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) {
        const text = await resp.text();
        throw new Error(text || `HTTP ${resp.status}`);
      }

      elPicker.hidden = true;
      elForm.hidden = true;
      elConfirm.hidden = false;
      elConfirmText.textContent =
        `Merci, ${payload.name}! Votre rencontre pour le ${formatFrenchDate(payload.date)} (${payload.start} - ${payload.end}) a été enregistrée.`;
    } catch (err) {
      showError("Impossible d'enregistrer la réservation : " + err.message);
      elSubmit.disabled = false;
      elSubmit.textContent = "Réserver!";
    }
  });

  window.addEventListener("pageshow", (ev) => {
    if (ev.persisted) loadAvailability();
  });

  loadAvailability();
})();
