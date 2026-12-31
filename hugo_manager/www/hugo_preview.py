import mimetypes
from pathlib import Path

import frappe
from werkzeug.wrappers import Response

from hugo_manager.hugo_manager.hugo_engine import get_site_workspace, slugify

no_cache = 1


def get_context(context):
	site_slug = frappe.form_dict.get("site_slug")
	subpath = frappe.form_dict.get("subpath") or ""

	if not site_slug:
		frappe.throw("Missing Hugo site name", frappe.DoesNotExistError)

	public_dir = (get_site_workspace(slugify(site_slug)) / "public").resolve()
	target = (public_dir / subpath.lstrip("/")).resolve()

	# Prevent directory traversal
	if not str(target).startswith(str(public_dir)):
		frappe.throw("Invalid path", frappe.PermissionError)

	if target.is_dir():
		target = target / "index.html"

	if not target.is_file():
		frappe.throw(
			"Preview file not found. Click 'Build Site' or 'Preview' in Hugo Manager first.",
			frappe.DoesNotExistError,
		)

	mime, _ = mimetypes.guess_type(str(target))
	mime = mime or "application/octet-stream"

	if mime == "text/html":
		context.rendered_html = target.read_text(encoding="utf-8", errors="replace")
		context.no_header = True
		context.no_footer = True
		return context

	# Serve static assets (CSS, JS, images) directly
	frappe.response["type"] = "binary"
	frappe.response["filename"] = target.name
	frappe.response["filecontent"] = target.read_bytes()
	frappe.response["content_type"] = mime
	return context
