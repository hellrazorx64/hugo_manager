"""Export and import Hugo Manager + Comms Hub configuration bundles (.tar.gz).

Includes:
- Selected Hugo Sites (with Text Blocks), Hugo Fonts, Hugo Folders, Hugo Publications
- Cloud Containers (with Forms, Weekly Schedule, Off Times, and encrypted secrets)
- Optional Hugo Deployments
- Comms Hub config: Comms Provider (with secrets) & Comms Number
- All referenced files (SVGs, logos, hero images, featured images, fonts)
- Site-specific theme directories

Excludes transactional/log data:
- Comms Call Log, Comms Message, Comms Message Media, Hugo Build Log, Leads, Contacts, Events
"""

import io
import json
import os
import re
import shutil
import tarfile
from pathlib import Path

import frappe
from frappe.utils import get_site_path, now_datetime

from hugo_manager.hugo_manager.hugo_engine import (
	build_site,
	ensure_site_structure,
	slugify,
	sync_all_for_site,
)

DEFAULT_SITES = [
	"menages-toi",
	"M-toi-Booking",
	"partenariat_formulaire",
	"contact_formulaire",
]

SYSTEM_FIELDS = {
	"creation",
	"modified",
	"modified_by",
	"owner",
	"docstatus",
	"idx",
	"_user_tags",
	"_comments",
	"_assign",
	"_liked_by",
	"last_build_status",
	"last_built_on",
	"workspace_path",
	"publish_dir",
	"last_sync_status",
	"last_synced_on",
	"last_sync_log",
}

FILE_URL_RE = re.compile(r"(/(?:private/)?files/[^\s\"'<>)\]]+)")


def _serialize_doc(doc, collected_files: set):
	"""Return a clean dict for a Frappe doc, including decrypted Password fields and child tables."""
	meta = frappe.get_meta(doc.doctype)
	data = {"doctype": doc.doctype, "name": doc.name}
	passwords = {}

	for df in meta.fields:
		fname = df.fieldname
		if fname in SYSTEM_FIELDS or df.fieldtype in (
			"Section Break",
			"Column Break",
			"Tab Break",
			"HTML",
			"Button",
			"Heading",
		):
			continue

		if df.fieldtype == "Password":
			val = doc.get_password(fname, raise_exception=False)
			if val:
				passwords[fname] = val
		elif df.fieldtype == "Table":
			rows = []
			for child in doc.get(fname) or []:
				c_meta = frappe.get_meta(child.doctype)
				c_row = {}
				for cdf in c_meta.fields:
					cfname = cdf.fieldname
					if cfname in SYSTEM_FIELDS or cdf.fieldtype in (
						"Section Break",
						"Column Break",
						"Tab Break",
						"HTML",
						"Button",
					):
						continue
					cval = child.get(cfname)
					if cval is not None:
						c_row[cfname] = cval
						if isinstance(cval, str):
							for m in FILE_URL_RE.findall(cval):
								collected_files.add(m)
				rows.append(c_row)
			data[fname] = rows
		else:
			val = doc.get(fname)
			if val is not None:
				# Convert datetime/date objects to ISO strings
				if hasattr(val, "isoformat"):
					val = val.isoformat()
				data[fname] = val
				if isinstance(val, str):
					if df.fieldtype in ("Attach", "Attach Image") and val.startswith(
						("/files/", "/private/files/")
					):
						collected_files.add(val)
					else:
						for m in FILE_URL_RE.findall(val):
							collected_files.add(m)

	if passwords:
		data["__passwords__"] = passwords
	return data


def _resolve_file_on_disk(file_url: str) -> tuple[str, Path] | None:
	"""Map /files/foo.svg or /private/files/foo.svg to (archive_rel_path, disk_path)."""
	if file_url.startswith("/private/files/"):
		rel = file_url[len("/private/files/") :].lstrip("/")
		disk = Path(get_site_path("private", "files", rel))
		if disk.is_file():
			return (f"files/private/{rel}", disk)
	elif file_url.startswith("/files/"):
		rel = file_url[len("/files/") :].lstrip("/")
		disk = Path(get_site_path("public", "files", rel))
		if disk.is_file():
			return (f"files/public/{rel}", disk)
	return None


def _sort_folders_parents_first(folder_docs: list[dict]) -> list[dict]:
	by_name = {d["name"]: d for d in folder_docs}
	ordered = []
	visited = set()

	def visit(name):
		if name in visited or name not in by_name:
			return
		parent = by_name[name].get("parent_hugo_folder")
		if parent and parent in by_name:
			visit(parent)
		visited.add(name)
		ordered.append(by_name[name])

	for d in folder_docs:
		visit(d["name"])
	return ordered


@frappe.whitelist()
def export_bundle(
	output_path: str | None = None,
	sites: list[str] | str | None = None,
	include_comms: int = 1,
	include_cloud_containers: int = 1,
	include_deployments: int = 0,
):
	"""Export Hugo Manager + Comms Hub config, secrets, files, and site themes to a .tar.gz archive."""
	if isinstance(sites, str):
		sites = [s.strip() for s in sites.split(",") if s.strip()]
	if not sites:
		sites = list(DEFAULT_SITES)
	elif sites == ["all"]:
		sites = frappe.get_all("Hugo Site", pluck="name")

	if not output_path:
		ts = now_datetime().strftime("%Y%m%d_%H%M%S")
		output_path = str(Path(get_site_path("private", "backups")) / f"hugo_comms_bundle_{ts}.tar.gz")

	out_file = Path(output_path)
	out_file.parent.mkdir(parents=True, exist_ok=True)

	collected_files: set[str] = set()
	bundle = {
		"version": 1,
		"exported_at": now_datetime().isoformat(),
		"source_site": frappe.local.site,
		"sites": sites,
		"docs": {
			"Hugo Font": [],
			"Hugo Site": [],
			"Hugo Folder": [],
			"Hugo Publication": [],
			"Cloud Container": [],
			"Hugo Deployment": [],
			"Comms Provider": [],
			"Comms Number": [],
		},
	}

	# 1. Hugo Fonts (all)
	for name in frappe.get_all("Hugo Font", pluck="name"):
		bundle["docs"]["Hugo Font"].append(_serialize_doc(frappe.get_doc("Hugo Font", name), collected_files))

	# 2. Hugo Sites, Folders, Publications
	valid_sites = []
	for sname in sites:
		if not frappe.db.exists("Hugo Site", sname):
			continue
		valid_sites.append(sname)
		bundle["docs"]["Hugo Site"].append(
			_serialize_doc(frappe.get_doc("Hugo Site", sname), collected_files)
		)

	if valid_sites:
		folders = []
		for fname in frappe.get_all("Hugo Folder", filters={"hugo_site": ["in", valid_sites]}, pluck="name"):
			folders.append(_serialize_doc(frappe.get_doc("Hugo Folder", fname), collected_files))
		bundle["docs"]["Hugo Folder"] = _sort_folders_parents_first(folders)

		for pname in frappe.get_all(
			"Hugo Publication", filters={"hugo_site": ["in", valid_sites]}, pluck="name"
		):
			bundle["docs"]["Hugo Publication"].append(
				_serialize_doc(frappe.get_doc("Hugo Publication", pname), collected_files)
			)

	# 3. Cloud Containers
	if int(include_cloud_containers):
		for cname in frappe.get_all("Cloud Container", pluck="name"):
			bundle["docs"]["Cloud Container"].append(
				_serialize_doc(frappe.get_doc("Cloud Container", cname), collected_files)
			)

	# 4. Hugo Deployments (optional)
	if int(include_deployments):
		for dname in frappe.get_all("Hugo Deployment", pluck="name"):
			bundle["docs"]["Hugo Deployment"].append(
				_serialize_doc(frappe.get_doc("Hugo Deployment", dname), collected_files)
			)

	# 5. Comms Hub config (Provider + Number only — NO call logs or messages)
	if int(include_comms):
		for dt in ("Comms Provider", "Comms Number"):
			if frappe.db.exists("DocType", dt):
				for name in frappe.get_all(dt, pluck="name"):
					bundle["docs"][dt].append(_serialize_doc(frappe.get_doc(dt, name), collected_files))

	# Write tar.gz
	files_added = 0
	themes_added = 0
	with tarfile.open(out_file, "w:gz") as tar:
		# bundle.json
		raw_json = json.dumps(bundle, ensure_ascii=False, indent=2).encode("utf-8")
		ti = tarfile.TarInfo("bundle.json")
		ti.size = len(raw_json)
		tar.addfile(ti, io.BytesIO(raw_json))

		# Referenced files (SVGs, images, fonts)
		for furl in sorted(collected_files):
			resolved = _resolve_file_on_disk(furl)
			if resolved:
				arcname, disk_path = resolved
				tar.add(disk_path, arcname=arcname)
				files_added += 1

		# Site-specific themes/ directories (in case a site has local theme customizations)
		for sname in valid_sites:
			site_slug = slugify(sname)
			themes_dir = Path(get_site_path("private", "files", "hugo_sites", site_slug, "themes"))
			if themes_dir.is_dir():
				tar.add(themes_dir, arcname=f"site_themes/{site_slug}/themes")
				themes_added += 1

	summary = {
		"ok": True,
		"output_path": str(out_file),
		"size_bytes": out_file.stat().st_size,
		"counts": {k: len(v) for k, v in bundle["docs"].items() if v},
		"files_added": files_added,
		"site_themes_added": themes_added,
	}
	return summary


def _upsert_doc(data: dict):
	"""Insert or update a single serialized doc, restoring Password fields cleanly."""
	doctype = data["doctype"]
	name = data["name"]
	passwords = data.get("__passwords__") or {}

	payload = {k: v for k, v in data.items() if k not in ("doctype", "name", "__passwords__")}
	# Avoid triggering Hugo build mid-import
	if doctype == "Hugo Site":
		orig_auto_build = payload.get("auto_build_on_publish", 1)
		payload["auto_build_on_publish"] = 0
	else:
		orig_auto_build = None

	if frappe.db.exists(doctype, name):
		doc = frappe.get_doc(doctype, name)
		for k, v in payload.items():
			if isinstance(v, list):
				doc.set(k, [])
				for row in v:
					doc.append(k, row)
			else:
				doc.set(k, v)
		for pfield, pval in passwords.items():
			doc.set(pfield, pval)
		doc.flags.ignore_permissions = True
		doc.save()
	else:
		doc_dict = {"doctype": doctype, **payload, **passwords}
		doc = frappe.get_doc(doc_dict)
		doc.flags.ignore_permissions = True
		doc.flags.ignore_links = True
		doc.insert(set_name=name)

	if doctype == "Hugo Site" and orig_auto_build is not None:
		frappe.db.set_value("Hugo Site", doc.name, "auto_build_on_publish", orig_auto_build, update_modified=False)

	return doc.name


@frappe.whitelist()
def import_bundle(bundle_path: str, rebuild: int = 1):
	"""Import a .tar.gz bundle created by export_bundle() into the current Frappe site."""
	bpath = Path(bundle_path)
	if not bpath.is_file():
		frappe.throw(f"Bundle not found: {bundle_path}")

	imported_counts = {}
	restored_files = 0
	restored_themes = 0

	with tarfile.open(bpath, "r:gz") as tar:
		# 1. Read bundle.json
		bundle_member = tar.getmember("bundle.json")
		bundle = json.loads(tar.extractfile(bundle_member).read().decode("utf-8"))

		# 2. Restore public & private files
		for member in tar.getmembers():
			if not member.isfile():
				continue
			if member.name.startswith("files/public/"):
				rel = member.name[len("files/public/") :]
				dest = Path(get_site_path("public", "files", rel))
				dest.parent.mkdir(parents=True, exist_ok=True)
				with tar.extractfile(member) as src, open(dest, "wb") as dst:
					shutil.copyfileobj(src, dst)
				restored_files += 1
			elif member.name.startswith("files/private/"):
				rel = member.name[len("files/private/") :]
				dest = Path(get_site_path("private", "files", rel))
				dest.parent.mkdir(parents=True, exist_ok=True)
				with tar.extractfile(member) as src, open(dest, "wb") as dst:
					shutil.copyfileobj(src, dst)
				restored_files += 1

		# 3. Upsert DocTypes in dependency order
		order = [
			"Hugo Font",
			"Hugo Site",
			"Hugo Folder",
			"Hugo Publication",
			"Cloud Container",
			"Hugo Deployment",
			"Comms Provider",
			"Comms Number",
		]
		docs_by_dt = bundle.get("docs") or {}
		for dt in order:
			items = docs_by_dt.get(dt) or []
			if not items or not frappe.db.exists("DocType", dt):
				continue
			for item in items:
				_upsert_doc(item)
			imported_counts[dt] = len(items)

		frappe.db.commit()

		# 4. Restore site-specific themes/
		for member in tar.getmembers():
			if not member.isfile() or not member.name.startswith("site_themes/"):
				continue
			rel = member.name[len("site_themes/") :]
			dest = Path(get_site_path("private", "files", "hugo_sites", rel))
			dest.parent.mkdir(parents=True, exist_ok=True)
			with tar.extractfile(member) as src, open(dest, "wb") as dst:
				shutil.copyfileobj(src, dst)
			restored_themes += 1

	# 5. Sync & rebuild imported Hugo Sites
	built = {}
	if int(rebuild):
		for item in (bundle.get("docs") or {}).get("Hugo Site") or []:
			sname = item["name"]
			if frappe.db.exists("Hugo Site", sname):
				site_doc = frappe.get_doc("Hugo Site", sname)
				ensure_site_structure(site_doc)
				sync_all_for_site(site_doc)
				res = build_site(sname, include_drafts=False)
				built[sname] = bool(res.get("success"))
		frappe.db.commit()

	return {
		"ok": True,
		"imported": imported_counts,
		"restored_files": restored_files,
		"restored_theme_files": restored_themes,
		"built": built,
	}
