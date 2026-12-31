from pathlib import Path
import shutil

import frappe
from frappe.model.document import Document

from hugo_manager.hugo_manager.hugo_engine import (
	build_site,
	ensure_site_structure,
	install_theme,
	slugify,
	sync_all_for_site,
)


class HugoSite(Document):
	def _ensure_builtin_theme(self, workspace: Path):
		if not self.theme:
			return
		dest = workspace / "themes" / self.theme
		if dest.exists():
			return
		builtin = Path(frappe.get_app_path("hugo_manager")) / "themes" / self.theme
		if builtin.is_dir():
			dest.parent.mkdir(parents=True, exist_ok=True)
			shutil.copytree(builtin, dest)

	def after_insert(self):
		workspace = ensure_site_structure(self)
		self._ensure_builtin_theme(workspace)
		self.db_set("workspace_path", str(workspace), update_modified=False)
		self.db_set("publish_dir", str(workspace / "public"), update_modified=False)

	def on_update(self):
		workspace = ensure_site_structure(self)
		self._ensure_builtin_theme(workspace)
		if self.workspace_path != str(workspace):
			self.db_set("workspace_path", str(workspace), update_modified=False)
			self.db_set("publish_dir", str(workspace / "public"), update_modified=False)
		if self.auto_build_on_publish:
			build_site(self.name, include_drafts=False)


@frappe.whitelist()
def get_available_themes(site_name: str | None = None):
	"""Return sorted list of built-in and site-installed Hugo theme names."""
	themes = set()

	builtin_dir = Path(frappe.get_app_path("hugo_manager")) / "themes"
	if builtin_dir.is_dir():
		for p in builtin_dir.iterdir():
			if p.is_dir() and not p.name.startswith("."):
				themes.add(p.name)

	sites_root = Path(frappe.get_site_path("private", "files", "hugo_sites"))
	if sites_root.is_dir():
		if site_name:
			site_themes = sites_root / slugify(site_name) / "themes"
			if site_themes.is_dir():
				for p in site_themes.iterdir():
					if p.is_dir() and not p.name.startswith("."):
						themes.add(p.name)
		for site_dir in sites_root.iterdir():
			tdir = site_dir / "themes"
			if tdir.is_dir():
				for p in tdir.iterdir():
					if p.is_dir() and not p.name.startswith("."):
						themes.add(p.name)

	return sorted(themes)


@frappe.whitelist()
def trigger_build(site_name: str, include_drafts: int = 0):
	return build_site(site_name, include_drafts=bool(int(include_drafts)))


@frappe.whitelist()
def sync_site(site_name: str):
	site_doc = frappe.get_doc("Hugo Site", site_name)
	sync_all_for_site(site_doc)
	return {"status": "ok", "workspace": site_doc.workspace_path}


@frappe.whitelist()
def get_preview_url(site_name: str):
	return f"/hugo-preview/{slugify(site_name)}"


@frappe.whitelist()
def install_hugo_theme(site_name: str, repo_url: str, theme_name: str | None = None):
	return install_theme(site_name, repo_url, theme_name)


@frappe.whitelist()
def update_text_block(site_name: str, block_key: str, content: str, font_override: str | None = None, font_size_pt: int | None = None, color_override: str | None = None):
	site_doc = frappe.get_doc("Hugo Site", site_name)
	site_doc.check_permission("write")
	size_val = int(font_size_pt or 0)
	found = False
	for row in site_doc.text_blocks:
		if row.block_key == block_key:
			row.content = content
			if font_override is not None:
				row.font_override = font_override
			if font_size_pt is not None:
				row.font_size_pt = size_val
			if color_override is not None:
				row.color_override = color_override
			found = True
			break
	if not found:
		site_doc.append(
			"text_blocks",
			{"block_key": block_key, "content": content, "font_override": font_override or "", "font_size_pt": size_val, "color_override": color_override or ""},
		)
	site_doc.save()
	res = build_site(site_doc.name, include_drafts=False)
	return {"success": res["success"], "block_key": block_key, "content": content}
