import mimetypes
from pathlib import Path

import frappe
from werkzeug.wrappers import Response

from frappe.website.page_renderers.base_renderer import BaseRenderer
from hugo_manager.hugo_manager.hugo_engine import get_site_workspace, slugify

DEV_OVERLAY_SNIPPET = """
<!-- Hugo Manager DEV Click-to-Edit Overlay (Preview Only — Never in Production) -->
<style>
  #hm-dev-toggle {
    position: fixed; top: 14px; right: 14px; z-index: 99999;
    padding: 7px 14px; font-family: system-ui, -apple-system, sans-serif;
    font-size: 12px; font-weight: 700; letter-spacing: 0.08em;
    border: 1.5px solid #0f172a; background: #ffffff; color: #0f172a;
    cursor: grab; touch-action: none; user-select: none;
    box-shadow: 0 6px 20px rgba(0,0,0,0.22);
    transition: background 0.2s ease, color 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
  }
  #hm-dev-toggle:active { cursor: grabbing; }
  #hm-dev-toggle.hm-on {
    background: #ef4444; color: #ffffff; border-color: #ef4444;
    box-shadow: 0 0 0 3px rgba(239,68,68,0.25), 0 6px 20px rgba(0,0,0,0.25);
  }
  body.hm-dev-active [data-hm-editable]:hover,
  body.hm-dev-active h1:hover, body.hm-dev-active h2:hover, body.hm-dev-active h3:hover,
  body.hm-dev-active p:hover, body.hm-dev-active li:hover, body.hm-dev-active blockquote:hover,
  body.hm-dev-active summary:hover {
    outline: 2px dashed #ef4444 !important;
    outline-offset: 3px !important;
    cursor: alias !important;
  }
  #hm-dev-tip {
    position: fixed; z-index: 99998; pointer-events: none; display: none;
    background: #0f172a; color: #f8fafc; padding: 5px 10px;
    font-family: system-ui, sans-serif; font-size: 11px; font-weight: 600;
    box-shadow: 0 4px 14px rgba(0,0,0,0.3);
  }
</style>
<button id="hm-dev-toggle" title="Toggle Click-to-Edit in Frappe Desk">DEV: OFF</button>
<div id="hm-dev-tip"></div>
<script>
(function() {
  const SITE_SLUG = "__SITE_SLUG__";
  const CSRF_TOKEN = "__CSRF_TOKEN__";
  const AVAILABLE_FONTS = __AVAILABLE_FONTS__;
  const BLOCK_STYLES = __BLOCK_STYLES__;
  const btn = document.getElementById("hm-dev-toggle");
  const tip = document.getElementById("hm-dev-tip");
  let active = sessionStorage.getItem("hm-dev-mode") === "1";

  function syncUI() {
    document.body.classList.toggle("hm-dev-active", active);
    btn.classList.toggle("hm-on", active);
    btn.textContent = active ? "DEV: ON (Click text to edit)" : "DEV: OFF";
    if (!active) tip.style.display = "none";
  }

  // Make DEV toggle freely draggable (mouse + touch) and persist position
  let dragging = false, moved = false, startX = 0, startY = 0, origLeft = 0, origTop = 0;
  function clampPos(x, y) {
    const maxX = Math.max(8, window.innerWidth - btn.offsetWidth - 8);
    const maxY = Math.max(8, window.innerHeight - btn.offsetHeight - 8);
    return [Math.min(Math.max(8, x), maxX), Math.min(Math.max(8, y), maxY)];
  }
  function applyPos(x, y) {
    const [cx, cy] = clampPos(x, y);
    btn.style.left = cx + "px";
    btn.style.top = cy + "px";
    btn.style.right = "auto";
    btn.style.bottom = "auto";
    return [cx, cy];
  }
  try {
    const saved = JSON.parse(sessionStorage.getItem("hm-dev-pos") || "null");
    if (saved && typeof saved.x === "number" && typeof saved.y === "number") {
      applyPos(saved.x, saved.y);
    }
  } catch (e) {}

  btn.addEventListener("pointerdown", (e) => {
    if (e.button !== undefined && e.button !== 0) return;
    dragging = true;
    moved = false;
    const rect = btn.getBoundingClientRect();
    startX = e.clientX;
    startY = e.clientY;
    origLeft = rect.left;
    origTop = rect.top;
    if (btn.setPointerCapture) btn.setPointerCapture(e.pointerId);
  });
  btn.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    if (!moved && Math.hypot(dx, dy) > 4) moved = true;
    if (moved) applyPos(origLeft + dx, origTop + dy);
  });
  btn.addEventListener("pointerup", (e) => {
    if (!dragging) return;
    dragging = false;
    if (btn.releasePointerCapture) { try { btn.releasePointerCapture(e.pointerId); } catch (err) {} }
    if (moved) {
      const rect = btn.getBoundingClientRect();
      sessionStorage.setItem("hm-dev-pos", JSON.stringify({ x: Math.round(rect.left), y: Math.round(rect.top) }));
    }
  });
  window.addEventListener("resize", () => {
    if (btn.style.left && btn.style.top) {
      applyPos(parseFloat(btn.style.left), parseFloat(btn.style.top));
    }
  });

  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (moved) { moved = false; return; }
    active = !active;
    sessionStorage.setItem("hm-dev-mode", active ? "1" : "0");
    syncUI();
  });

  function resolveTarget(el) {
    // 0. Inline Editable Text Block (data-frappe-block)
    const blk = el.closest("[data-frappe-block]");
    if (blk) {
      const key = blk.getAttribute("data-frappe-block");
      return { type: "block", key, el: blk, label: `Inline Block: ${key}` };
    }
    // 1. Explicit data-frappe-doc stamped on element or ancestor
    const tagged = el.closest("[data-frappe-doc]");
    if (tagged) {
      const dt = tagged.getAttribute("data-frappe-doctype") || "Hugo Publication";
      const doc = tagged.getAttribute("data-frappe-doc");
      const route = dt.toLowerCase().replace(/\\s+/g, "-");
      return { type: "link", label: `${dt}: ${doc}`, url: `/app/${route}/${encodeURIComponent(doc)}` };
    }
    // 2. Universal inline text match on ANY theme (including leaf <div>, <strong>, <em>, etc.)
    const leafEl = (el && el !== btn && el.children.length === 0 && (el.textContent || "").trim()) ? el : null;
    const textEl = leafEl || el.closest("h1,h2,h3,h4,h5,h6,p,span,a,li,blockquote,button,summary,td,th");
    if (textEl && textEl !== btn) {
      const txt = (textEl.textContent || "").trim();
      if (txt.length > 0 && txt.length <= 500) {
        const preview = txt.length > 34 ? txt.slice(0, 34) + "…" : txt;
        return { type: "block", key: "text::" + txt, el: textEl, label: `Inline Text: "${preview}"` };
      }
    }
    // 3. Fallback to Hugo Site
    return { type: "link", label: `Hugo Site: ${SITE_SLUG}`, url: `/app/hugo-site/${encodeURIComponent(SITE_SLUG)}` };
  }

  function openBlockEditor(t) {
    const existing = document.getElementById("hm-inline-modal");
    if (existing) existing.remove();
    const modal = document.createElement("div");
    modal.id = "hm-inline-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:100000;background:rgba(15,23,42,0.55);display:grid;place-items:center;padding:1rem;";
    modal.innerHTML = `
      <div style="background:#fff;color:#0f172a;width:100%;max-width:540px;padding:1.5rem;box-shadow:0 24px 60px rgba(0,0,0,0.35);font-family:system-ui,sans-serif;">
        <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.1em;color:#64748b;margin-bottom:6px;">Inline Edit · ${t.key}</div>
        <textarea id="hm-inline-ta" rows="4" style="width:100%;padding:0.75rem;font-size:15px;border:1px solid #cbd5e1;font-family:inherit;margin-bottom:0.75rem;"></textarea>
        <div style="display:grid;grid-template-columns:1fr 90px 100px;gap:0.6rem;margin-bottom:1rem;">
          <div>
            <label style="display:block;font-size:11px;font-weight:700;text-transform:uppercase;color:#64748b;margin-bottom:4px;">Font Override</label>
            <select id="hm-inline-font" style="width:100%;padding:0.5rem;border:1px solid #cbd5e1;font-size:13px;">
              <option value="">— Inherit Default —</option>
              ${AVAILABLE_FONTS.map(f => `<option value="${f}">${f}</option>`).join("")}
            </select>
          </div>
          <div>
            <label style="display:block;font-size:11px;font-weight:700;text-transform:uppercase;color:#64748b;margin-bottom:4px;">Size (pt)</label>
            <input id="hm-inline-size" type="number" min="0" max="160" placeholder="Auto" style="width:100%;padding:0.5rem;border:1px solid #cbd5e1;font-size:13px;">
          </div>
          <div>
            <label style="display:block;font-size:11px;font-weight:700;text-transform:uppercase;color:#64748b;margin-bottom:4px;">Color</label>
            <input id="hm-inline-color" type="text" placeholder="Auto/#hex" style="width:100%;padding:0.5rem;border:1px solid #cbd5e1;font-size:13px;">
          </div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">
          <button id="hm-inline-hide" style="padding:0.55rem 0.9rem;border:1px solid #ef4444;background:#fef2f2;color:#b91c1c;font-weight:600;cursor:pointer;">Hide / Remove</button>
          <div style="display:flex;gap:0.5rem;">
            <button id="hm-inline-cancel" style="padding:0.55rem 1rem;border:1px solid #cbd5e1;background:#fff;cursor:pointer;">Cancel</button>
            <button id="hm-inline-save" style="padding:0.55rem 1.2rem;border:none;background:#0f172a;color:#fff;font-weight:600;cursor:pointer;">Save &amp; Rebuild</button>
          </div>
        </div>
      </div>`;
    document.body.appendChild(modal);
    const ta = document.getElementById("hm-inline-ta");
    const fontSel = document.getElementById("hm-inline-font");
    const sizeInp = document.getElementById("hm-inline-size");
    const colorInp = document.getElementById("hm-inline-color");
    const saved = BLOCK_STYLES[t.key] || {};
    if (saved.font) fontSel.value = saved.font;
    if (saved.size) sizeInp.value = saved.size;
    if (saved.color) colorInp.value = saved.color;
    ta.value = t.el.textContent.trim();
    ta.focus();
    document.getElementById("hm-inline-cancel").onclick = () => modal.remove();
    async function saveVal(val, hideEl) {
      const saveBtn = document.getElementById("hm-inline-save");
      saveBtn.textContent = "Saving...";
      const res = await fetch("/api/method/hugo_manager.hugo_manager.doctype.hugo_site.hugo_site.update_text_block", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": CSRF_TOKEN },
        body: JSON.stringify({
          site_name: SITE_SLUG,
          block_key: t.key,
          content: val,
          font_override: (document.getElementById("hm-inline-font")?.value || ""),
          font_size_pt: parseInt(document.getElementById("hm-inline-size")?.value || "0", 10) || 0,
          color_override: (document.getElementById("hm-inline-color")?.value || "").trim(),
        }),
      });
      if (res.ok) {
        const newSize = parseInt(sizeInp.value || "0", 10) || 0;
        const newFont = fontSel.value || "";
        const newColor = (colorInp.value || "").trim();
        BLOCK_STYLES[t.key] = { font: newFont, size: newSize, color: newColor };
        if (hideEl) {
          t.el.remove();
        } else {
          t.el.textContent = val;
          if (newSize > 0) t.el.style.setProperty("font-size", newSize + "pt", "important");
          if (newFont) t.el.style.setProperty("font-family", `'${newFont}', sans-serif`, "important");
          if (newColor) t.el.style.setProperty("color", newColor, "important");
        }
        modal.remove();
      } else {
        const errText = await res.text().catch(() => "");
        alert("Save failed (" + res.status + "): " + errText.slice(0, 200));
        saveBtn.textContent = "Save & Rebuild";
      }
    }
    document.getElementById("hm-inline-save").onclick = () => saveVal(ta.value.trim() || "__HIDDEN__", !ta.value.trim());
    document.getElementById("hm-inline-hide").onclick = () => saveVal("__HIDDEN__", true);
  }

  document.addEventListener("mousemove", (e) => {
    if (!active || e.target === btn || e.target.closest("#hm-inline-modal")) return;
    const t = resolveTarget(e.target);
    tip.textContent = "✏️ " + t.label;
    tip.style.display = "block";
    tip.style.left = Math.min(e.clientX + 14, window.innerWidth - 260) + "px";
    tip.style.top = (e.clientY + 14) + "px";
  });

  document.addEventListener("click", (e) => {
    if (!active || e.target === btn || btn.contains(e.target) || e.target.closest("#hm-inline-modal")) return;
    e.preventDefault();
    e.stopPropagation();
    const t = resolveTarget(e.target);
    if (t.type === "block") {
      openBlockEditor(t);
    } else {
      window.open(t.url, "_blank");
    }
  }, true);

  syncUI();
})();
</script>
"""


class HugoPreviewRenderer(BaseRenderer):
	def can_render(self):
		path = (self.path or "").strip("/")
		return path == "hugo-preview" or path.startswith("hugo-preview/")

	def render(self):
		path = (self.path or "").strip("/")
		parts = path.split("/", 2)
		if len(parts) < 2 or not parts[1]:
			return Response("Missing Hugo site name", status=404, mimetype="text/plain")

		site_slug = slugify(parts[1])
		subpath = parts[2] if len(parts) > 2 else ""

		public_dir = (get_site_workspace(site_slug) / "public").resolve()
		target = (public_dir / subpath.lstrip("/")).resolve()

		if not str(target).startswith(str(public_dir)):
			return Response("Forbidden", status=403, mimetype="text/plain")

		if target.is_dir():
			target = target / "index.html"

		if not target.is_file():
			return Response(
				"Preview file not found. Click 'Build Site' in Hugo Manager first.",
				status=404,
				mimetype="text/plain",
			)

		mime, _ = mimetypes.guess_type(str(target))
		mime = mime or "application/octet-stream"
		headers = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}

		if mime == "text/html":
			html = target.read_text(encoding="utf-8", errors="replace")
			import json as _json
			csrf = frappe.sessions.get_csrf_token() if frappe.session and frappe.session.user != "Guest" else ""
			fonts = frappe.get_all("Hugo Font", pluck="name") if frappe.db.exists("DocType", "Hugo Font") else []
			block_styles = {}
			if frappe.db.exists("Hugo Site", site_slug):
				for r in frappe.get_all(
					"Hugo Text Block",
					filters={"parent": site_slug},
					fields=["block_key", "font_override", "font_size_pt", "color_override"],
				):
					if r.block_key:
						block_styles[r.block_key] = {
							"font": r.font_override or "",
							"size": int(r.font_size_pt or 0),
							"color": r.color_override or "",
						}
			overlay = (
				DEV_OVERLAY_SNIPPET.replace("__SITE_SLUG__", site_slug)
				.replace("__CSRF_TOKEN__", csrf)
				.replace("__AVAILABLE_FONTS__", _json.dumps(fonts))
				.replace("__BLOCK_STYLES__", _json.dumps(block_styles))
			)
			if "</body>" in html:
				html = html.replace("</body>", overlay + "\n</body>", 1)
			else:
				html += overlay
			return Response(html.encode("utf-8"), status=200, mimetype=mime, headers=headers)

		return Response(target.read_bytes(), status=200, mimetype=mime, headers=headers)
