(function () {
  const root = document.getElementById("scheduling-app");
  if (!root) return;

  const availabilityUrl = root.dataset.availabilityUrl || "/availability.json";
  const bookingApi = root.dataset.bookingApi || "/api/book";
  const siteName = root.dataset.siteName || "Appointment";

  const elLoading = document.getElementById("sched-loading");
  const elError = document.getElementById("sched-error");
  const elPicker = document.getElementById("sched-picker");
  const elDays = document.getElementById("sched-days");
  const elSlots = document.getElementById("sched-slots");
  const elForm = document.getElementById("sched-form");
  const elSummary = document.getElementById("sched-selected-summary");
  const elSubmit = document.getElementById("sched-submit");
  const elConfirm = document.getElementById("sched-confirmation");
  const elConfirmText = document.getElementById("sched-confirm-text");
  const elGcalLink = document.getElementById("sched-gcal-link");
  const elIcsBtn = document.getElementById("sched-ics-btn");

  let selectedDay = null;
  let selectedSlot = null;

  function showError(msg) {
    elError.textContent = msg;
    elError.hidden = false;
  }

  function formatGcalDate(iso) {
    return new Date(iso).toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
  }

  function renderDays(days) {
    elDays.innerHTML = "";
    days.forEach((day, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sched-chip";
      const d = new Date(day.date + "T12:00:00");
      btn.textContent = d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
      btn.addEventListener("click", () => {
        elDays.querySelectorAll(".sched-chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        selectedDay = day;
        selectedSlot = null;
        elForm.hidden = true;
        renderSlots(day.slots);
      });
      elDays.appendChild(btn);
      if (idx === 0) btn.click();
    });
  }

  function renderSlots(slots) {
    elSlots.innerHTML = "";
    if (!slots || !slots.length) {
      elSlots.innerHTML = '<p class="sched-muted">No open slots on this day.</p>';
      return;
    }
    slots.forEach((slot) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sched-chip";
      btn.textContent = `${slot.start} – ${slot.end}`;
      btn.addEventListener("click", () => {
        elSlots.querySelectorAll(".sched-chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        selectedSlot = slot;
        elSummary.textContent = `${selectedDay.date} • ${slot.start} – ${slot.end}`;
        elForm.hidden = false;
      });
      elSlots.appendChild(btn);
    });
  }

  async function loadAvailability() {
    try {
      const resp = await fetch(availabilityUrl, { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      elLoading.hidden = true;
      if (!data.days || !data.days.length) {
        showError("No available time slots at the moment. Please check back soon.");
        return;
      }
      elPicker.hidden = false;
      renderDays(data.days);
    } catch (err) {
      elLoading.hidden = true;
      showError("Could not load availability right now. Please try again later.");
      console.error("Availability load failed:", err);
    }
  }

  elForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!selectedSlot) return;

    elError.hidden = true;
    elSubmit.disabled = true;
    elSubmit.textContent = "Submitting...";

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
      phone: fd.get("phone"),
      notes: fd.get("notes"),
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
      elConfirmText.textContent = `Thank you, ${payload.name}! Your request for ${payload.date} (${payload.start} – ${payload.end}) has been recorded.`;

      const gcalStart = formatGcalDate(payload.iso_start);
      const gcalEnd = formatGcalDate(payload.iso_end);
      const gcalParams = new URLSearchParams({
        action: "TEMPLATE",
        text: `${siteName} Appointment`,
        dates: `${gcalStart}/${gcalEnd}`,
        details: payload.notes || `Booked via ${siteName}`,
      });
      elGcalLink.href = `https://calendar.google.com/calendar/render?${gcalParams.toString()}`;

      elIcsBtn.onclick = () => {
        const ics = [
          "BEGIN:VCALENDAR",
          "VERSION:2.0",
          "BEGIN:VEVENT",
          `DTSTART:${gcalStart}`,
          `DTEND:${gcalEnd}`,
          `SUMMARY:${siteName} Appointment`,
          `DESCRIPTION:${(payload.notes || "").replace(/\n/g, "\\n")}`,
          "END:VEVENT",
          "END:VCALENDAR",
        ].join("\r\n");
        const blob = new Blob([ics], { type: "text/calendar;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `appointment-${payload.date}.ics`;
        a.click();
      };
    } catch (err) {
      showError("Could not submit reservation: " + err.message);
      elSubmit.disabled = false;
      elSubmit.textContent = "Confirm Reservation";
    }
  });

  loadAvailability();
})();
