import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import frappe
from frappe.utils import get_site_path, now_datetime


DEFAULT_HUGO_BIN = "/home/frappe-user/.local/bin/hugo"

STARTER_BASEOF_HTML = """<!DOCTYPE html>
<html lang="{{ .Site.LanguageCode | default "en-us" }}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ if not .IsHome }}{{ .Title }} | {{ end }}{{ .Site.Title }}</title>
  {{ with .Params.description }}<meta name="description" content="{{ . }}">{{ end }}
  <style>
    :root { --bg: #0f172a; --card: #1e293b; --text: #f8fafc; --muted: #94a3b8; --accent: #38bdf8; --border: #334155; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); line-height: 1.65; }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    header { border-bottom: 1px solid var(--border); padding: 1.25rem 1.5rem; background: rgba(15,23,42,0.9); position: sticky; top: 0; }
    .container { max-width: 820px; margin: 0 auto; padding: 2rem 1.5rem; }
    .nav { max-width: 820px; margin: 0 auto; display: flex; justify-content: space-between; align-items: center; }
    .brand { font-weight: 700; font-size: 1.2rem; color: var(--text); }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 1.25rem 1.5rem; margin-bottom: 1rem; }
    .meta { color: var(--muted); font-size: 0.875rem; margin-bottom: 0.5rem; }
    .tag { display: inline-block; background: #0ea5e922; color: var(--accent); padding: 0.15rem 0.55rem; border-radius: 999px; font-size: 0.78rem; margin-right: 0.35rem; }
    img { max-width: 100%; border-radius: 8px; }
    pre { background: #020617; padding: 1rem; border-radius: 8px; overflow-x: auto; }
    footer { text-align: center; color: var(--muted); padding: 2rem 1rem; border-top: 1px solid var(--border); margin-top: 3rem; font-size: 0.85rem; }
  </style>
</head>
<body>
  <header>
    <div class="nav">
      <a class="brand" href="{{ .Site.BaseURL | strings.TrimSuffix "/" }}">{{ .Site.Title }}</a>
      <nav>
        {{ range .Site.Sections }}
          <a href="{{ .RelPermalink | strings.TrimSuffix "/" }}" style="margin-left:1rem;">{{ .Title }}</a>
        {{ end }}
      </nav>
    </div>
  </header>
  <main class="container">
    {{ block "main" . }}{{ end }}
  </main>
  <footer>Built with Hugo Manager for Frappe</footer>
</body>
</html>
"""

STARTER_INDEX_HTML = """{{ define "main" }}
  <h1>{{ .Site.Title }}</h1>
  {{ with .Content }}<div style="margin-bottom:2rem;">{{ . }}</div>{{ end }}
  {{ range .Site.RegularPages }}
    <article class="card">
      <h2 style="margin-top:0;"><a href="{{ .RelPermalink | strings.TrimSuffix "/" }}">{{ .Title }}</a></h2>
      <div class="meta">
        {{ .Date.Format "Jan 2, 2006" }}
        {{ if .Draft }} · <span style="color:#fbbf24;">DRAFT</span>{{ end }}
      </div>
      {{ with .Params.summary }}<p>{{ . }}</p>{{ else }}<p>{{ .Summary }}</p>{{ end }}
      {{ range .Params.tags }}<span class="tag">#{{ . }}</span>{{ end }}
    </article>
  {{ else }}
    <p class="meta">No publications yet. Create a Hugo Publication in Frappe to see it here.</p>
  {{ end }}
{{ end }}
"""

STARTER_LIST_HTML = """{{ define "main" }}
  <h1>{{ .Title }}</h1>
  {{ with .Content }}<div style="margin-bottom:1.5rem;">{{ . }}</div>{{ end }}
  {{ range .Pages }}
    <article class="card">
      <h2 style="margin-top:0;"><a href="{{ .RelPermalink | strings.TrimSuffix "/" }}">{{ .Title }}</a></h2>
      <div class="meta">
        {{ .Date.Format "Jan 2, 2006" }}
        {{ if .Draft }} · <span style="color:#fbbf24;">DRAFT</span>{{ end }}
      </div>
      {{ with .Params.summary }}<p>{{ . }}</p>{{ else }}<p>{{ .Summary }}</p>{{ end }}
    </article>
  {{ end }}
{{ end }}
"""

STARTER_SINGLE_HTML = """{{ define "main" }}
  <article>
    <h1>{{ .Title }}</h1>
    <div class="meta">
      {{ .Date.Format "Jan 2, 2006" }}
      {{ with .Params.author }} · By {{ . }}{{ end }}
      {{ if .Draft }} · <span style="color:#fbbf24;">DRAFT</span>{{ end }}
    </div>
    {{ with .Params.featured_image }}
      <p><img src="{{ . }}" alt="{{ $.Title }}"></p>
    {{ end }}
    <div style="margin-top:1.5rem;">{{ .Content }}</div>
    {{ with .Params.tags }}
      <div style="margin-top:2rem;">
        {{ range . }}<span class="tag">#{{ . }}</span>{{ end }}
      </div>
    {{ end }}
  </article>
{{ end }}
"""


def _normalize_color(raw: str) -> str:
	c = (raw or "").strip().lower()
	if not c:
		return ""
	# Common aliases / shorthand
	aliases = {
		"back": "black",
		"teal": "#2dd4bf",
		"emerald": "#22c55e",
		"cyan": "#38bdf8",
		"violet": "#a78bfa",
		"alert": "#ff4b3e",
	}
	if c in aliases:
		return aliases[c]
	# Pure hex digits (3, 4, 6, or 8 chars) -> prepend #
	if re.fullmatch(r"[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8}", c):
		return f"#{c}"
	if re.fullmatch(r"#[0-9a-f]{3,8}", c) or re.fullmatch(r"[a-z]+", c):
		return c
	return ""


def parse_styled_text(text: str) -> str:
	"""Convert inline markup like *Secorall*#color:teal **VPN**#color:22c55e into safe HTML."""
	if not text:
		return ""
	import html as _html

	escaped = _html.escape(text)

	def _repl_bold(m):
		inner, color = m.group(1), _normalize_color(m.group(2) or "")
		style = f' style="color:{color}"' if color else ""
		return f"<strong{style}>{inner}</strong>"

	def _repl_italic(m):
		inner, color = m.group(1), _normalize_color(m.group(2) or "")
		style = f' style="color:{color}"' if color else ""
		return f"<em{style}>{inner}</em>"

	def _repl_bracket(m):
		inner, color = m.group(1), _normalize_color(m.group(2) or "")
		style = f' style="color:{color}"' if color else ""
		return f"<span{style}>{inner}</span>"

	# **bold**#color:xxx
	escaped = re.sub(r"\*\*([^*]+)\*\*(?:#color:([#\w]+))?", _repl_bold, escaped)
	# *italic*#color:xxx
	escaped = re.sub(r"\*([^*]+)\*(?:#color:([#\w]+))?", _repl_italic, escaped)
	# [text]#color:xxx
	escaped = re.sub(r"\[([^\]]+)\]#color:([#\w]+)", _repl_bracket, escaped)
	return escaped


def strip_styled_text(text: str) -> str:
	"""Strip inline style tokens for plain SEO <title> and slugs."""
	if not text:
		return ""
	t = re.sub(r"\*\*([^*]+)\*\*(?:#color:[#\w]+)?", r"\1", text)
	t = re.sub(r"\*([^*]+)\*(?:#color:[#\w]+)?", r"\1", t)
	t = re.sub(r"\[([^\]]+)\]#color:[#\w]+", r"\1", t)
	return t.strip()


def slugify(text: str) -> str:
	text = strip_styled_text(text or "").strip().lower()
	text = re.sub(r"[^\w\s-]", "", text)
	text = re.sub(r"[-\s]+", "-", text).strip("-")
	return text or "untitled"


def get_hugo_binary(site_doc=None) -> str:
	if site_doc and site_doc.get("hugo_binary_path") and os.path.isfile(site_doc.hugo_binary_path):
		return site_doc.hugo_binary_path
	found = shutil.which("hugo")
	if found:
		return found
	if os.path.isfile(DEFAULT_HUGO_BIN):
		return DEFAULT_HUGO_BIN
	frappe.throw("Hugo binary not found. Please set a valid Hugo Binary Path on the Hugo Site.")


def get_site_workspace(site_name: str) -> Path:
	safe_name = slugify(site_name)
	base = Path(get_site_path("private", "files", "hugo_sites", safe_name)).resolve()
	return base


def ensure_site_structure(site_doc) -> Path:
	workspace = get_site_workspace(site_doc.site_name)
	for sub in ["content", "static", "layouts/_default", "assets", "data", "themes"]:
		(workspace / sub).mkdir(parents=True, exist_ok=True)

	# Write starter layouts if no custom theme is configured and layouts don't exist
	if not site_doc.theme:
		defaults = {
			"layouts/_default/baseof.html": STARTER_BASEOF_HTML,
			"layouts/index.html": STARTER_INDEX_HTML,
			"layouts/_default/list.html": STARTER_LIST_HTML,
			"layouts/_default/single.html": STARTER_SINGLE_HTML,
		}
		for rel, html in defaults.items():
			target = workspace / rel
			if not target.exists():
				target.write_text(html, encoding="utf-8")

	write_hugo_config(site_doc, workspace)
	return workspace


def parse_site_languages(languages_str: str | None) -> list[tuple[str, str]]:
	"""Parse 'fr:Français, en:English, zh:中文' into [('fr', 'Français'), ...]."""
	result = []
	for part in (languages_str or "").split(","):
		part = part.strip()
		if not part:
			continue
		if ":" in part:
			code, label = part.split(":", 1)
			result.append((code.strip().lower(), label.strip()))
		else:
			code = part.lower()
			result.append((code, code.upper()))
	return result


def write_hugo_config(site_doc, workspace: Path):
	preview_base = f"/hugo-preview/{slugify(site_doc.site_name)}/"
	base_url = site_doc.base_url or preview_base
	plain_title = strip_styled_text(site_doc.title or site_doc.site_name)
	styled_title = parse_styled_text(site_doc.title or site_doc.site_name)
	langs = parse_site_languages(site_doc.get("languages"))

	lines = [
		f'baseURL = "{base_url}"',
		f'languageCode = "{site_doc.language_code or "en-us"}"',
		f'title = "{plain_title.replace(chr(34), chr(92) + chr(34))}"',
	]
	if langs:
		lines.append(f'defaultContentLanguage = "{langs[0][0]}"')
		lines.append("defaultContentLanguageInSubdir = false")
	if site_doc.theme:
		lines.append(f'theme = "{site_doc.theme}"')
	lines.append("")
	lines.append("[markup.goldmark.renderer]")
	lines.append("  unsafe = true")

	if langs:
		for idx, (code, label) in enumerate(langs, start=1):
			lines.append("")
			lines.append(f"[languages.{code}]")
			lines.append(f'  languageName = "{label}"')
			lines.append(f"  weight = {idx}")

	# Copy site_logo & hero_image into static/images/ if attached
	logo_rel = ""
	hero_img_rel = ""
	if site_doc.get("site_logo") or site_doc.get("hero_image"):
		static_img_dir = workspace / "static" / "images"
		static_img_dir.mkdir(parents=True, exist_ok=True)
		if site_doc.get("site_logo"):
			copied = _copy_frappe_file_to_bundle(site_doc.site_logo, static_img_dir)
			if copied:
				logo_rel = f"images/{copied}" if not copied.startswith(("http://", "https://")) else copied
		if site_doc.get("hero_image"):
			copied = _copy_frappe_file_to_bundle(site_doc.hero_image, static_img_dir)
			if copied:
				hero_img_rel = f"images/{copied}" if not copied.startswith(("http://", "https://")) else copied

	# Auto-populate mainSections & contentTypeName so themes like Terminal/PaperMod list posts on home
	top_folders = frappe.get_all(
		"Hugo Folder",
		filters={"hugo_site": site_doc.name, "parent_hugo_folder": ("in", ["", None])},
		pluck="slug",
	)
	if (top_folders or logo_rel or styled_title) and "[params]" not in (site_doc.extra_config or ""):
		lines.append("")
		lines.append("[params]")
		if styled_title:
			lines.append(f'  title_html = "{styled_title.replace(chr(34), chr(92) + chr(34))}"')
		if top_folders:
			sections_toml = ", ".join(f'"{slugify(s)}"' for s in top_folders)
			lines.append(f"  mainSections = [{sections_toml}]")
			lines.append(f'  contentTypeName = "{slugify(top_folders[0])}"')
		if logo_rel:
			lines.append(f'  logo = "{logo_rel}"')
		if hero_img_rel:
			lines.append(f'  hero_image = "{hero_img_rel}"')

	if site_doc.extra_config:
		lines.append("")
		lines.append(site_doc.extra_config.strip())

	(workspace / "hugo.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")

	# Export editable text_blocks to data/blocks.json
	blocks = {}
	for row in site_doc.get("text_blocks") or []:
		if row.block_key:
			blocks[row.block_key] = row.content or ""
	(workspace / "data").mkdir(parents=True, exist_ok=True)
	(workspace / "data" / "blocks.json").write_text(
		json.dumps(blocks, ensure_ascii=False, indent=2), encoding="utf-8"
	)


def get_folder_rel_path(folder_name: str | None) -> Path:
	if not folder_name:
		return Path("")
	parts = []
	current = folder_name
	visited = set()
	while current and current not in visited:
		visited.add(current)
		doc = frappe.db.get_value(
			"Hugo Folder", current, ["slug", "parent_hugo_folder"], as_dict=True
		)
		if not doc:
			break
		parts.append(slugify(doc.slug or current))
		current = doc.parent_hugo_folder
	parts.reverse()
	return Path(*parts) if parts else Path("")


def _yaml_escape(val: str) -> str:
	return (val or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def _wrap_alignment(content: str, alignment: str | None) -> str:
	align_map = {"Left": "left", "Right": "right", "Centered": "center", "Justified": "justify"}
	css_val = align_map.get((alignment or "").strip(), "")
	if not content or not css_val or css_val == "left":
		return content or ""
	return f'<div style="text-align:{css_val};">\n\n{content}\n\n</div>'


def sync_folder_to_disk(folder_doc):
	site_doc = frappe.get_doc("Hugo Site", folder_doc.hugo_site)
	workspace = ensure_site_structure(site_doc)
	rel_path = get_folder_rel_path(folder_doc.name)
	folder_dir = workspace / "content" / rel_path
	folder_dir.mkdir(parents=True, exist_ok=True)

	fm_lines = [
		"---",
		f'title: "{_yaml_escape(folder_doc.folder_name)}"',
		f"weight: {int(folder_doc.weight or 0)}",
	]
	if folder_doc.description:
		fm_lines.append(f'description: "{_yaml_escape(folder_doc.description)}"')
	fm_lines.append("---")
	fm_lines.append("")
	if folder_doc.content:
		fm_lines.append(_wrap_alignment(folder_doc.content, folder_doc.get("text_alignment")))

	(folder_dir / "_index.md").write_text("\n".join(fm_lines) + "\n", encoding="utf-8")


def sync_publication_to_disk(pub_doc):
	site_doc = frappe.get_doc("Hugo Site", pub_doc.hugo_site)
	workspace = ensure_site_structure(site_doc)
	rel_folder = get_folder_rel_path(pub_doc.hugo_folder)
	langs = parse_site_languages(site_doc.get("languages"))
	lang_code = (pub_doc.get("language") or "").strip().lower()
	tkey = slugify(pub_doc.get("translation_key") or pub_doc.slug or pub_doc.title)

	if langs and lang_code:
		bundle_dir = workspace / "content" / rel_folder / tkey
		md_filename = f"index.{lang_code}.md"
	else:
		bundle_dir = workspace / "content" / rel_folder / slugify(pub_doc.slug or pub_doc.title)
		md_filename = "index.md"
	bundle_dir.mkdir(parents=True, exist_ok=True)

	featured_rel = ""
	if pub_doc.featured_image:
		featured_rel = _copy_frappe_file_to_bundle(pub_doc.featured_image, bundle_dir)

	tags = [t.strip() for t in (pub_doc.tags or "").split(",") if t.strip()]
	categories = [c.strip() for c in (pub_doc.categories or "").split(",") if c.strip()]
	is_draft = pub_doc.status != "Published"
	pub_date = pub_doc.publish_date or now_datetime()
	date_str = pub_date.strftime("%Y-%m-%dT%H:%M:%SZ") if hasattr(pub_date, "strftime") else str(pub_date)

	fm_lines = [
		"---",
		f'title: "{_yaml_escape(strip_styled_text(pub_doc.title))}"',
		f'title_html: "{_yaml_escape(parse_styled_text(pub_doc.title))}"',
		f'frappe_doc: "{_yaml_escape(pub_doc.name)}"',
		f"date: {date_str}",
		f"draft: {'true' if is_draft else 'false'}",
		f"weight: {int(pub_doc.weight or 0)}",
	]
	if pub_doc.author:
		fm_lines.append(f'author: "{_yaml_escape(pub_doc.author)}"')
	if pub_doc.summary:
		fm_lines.append(f'summary: "{_yaml_escape(pub_doc.summary)}"')
	if pub_doc.meta_description:
		fm_lines.append(f'description: "{_yaml_escape(pub_doc.meta_description)}"')
	if featured_rel:
		fm_lines.append(f'featured_image: "{featured_rel}"')
	if tags:
		fm_lines.append("tags:")
		for t in tags:
			fm_lines.append(f'  - "{_yaml_escape(t)}"')
	if categories:
		fm_lines.append("categories:")
		for c in categories:
			fm_lines.append(f'  - "{_yaml_escape(c)}"')
	if langs and lang_code:
		fm_lines.append(f'translationKey: "{tkey}"')
		fm_lines.append(f'slug: "{slugify(pub_doc.slug or pub_doc.title)}"')
	fm_lines.append("---")
	fm_lines.append("")
	fm_lines.append(_wrap_alignment(pub_doc.content or "", pub_doc.get("text_alignment")))

	(bundle_dir / md_filename).write_text("\n".join(fm_lines) + "\n", encoding="utf-8")


def _copy_frappe_file_to_bundle(file_url: str, bundle_dir: Path) -> str:
	if not file_url:
		return ""
	if file_url.startswith("http://") or file_url.startswith("https://"):
		return file_url
	# Resolve /files/... or /private/files/...
	clean = file_url.lstrip("/")
	if clean.startswith("files/"):
		src = Path(get_site_path("public", clean))
	elif clean.startswith("private/files/"):
		src = Path(get_site_path(clean))
	else:
		return file_url

	if src.is_file():
		dest = bundle_dir / src.name
		shutil.copy2(src, dest)
		return src.name
	return file_url


def sync_all_for_site(site_doc):
	workspace = ensure_site_structure(site_doc)
	content_dir = workspace / "content"
	if content_dir.exists():
		shutil.rmtree(content_dir)
	content_dir.mkdir(parents=True, exist_ok=True)

	folders = frappe.get_all("Hugo Folder", filters={"hugo_site": site_doc.name}, pluck="name")
	for fname in folders:
		sync_folder_to_disk(frappe.get_doc("Hugo Folder", fname))

	pubs = frappe.get_all("Hugo Publication", filters={"hugo_site": site_doc.name}, pluck="name")
	for pname in pubs:
		sync_publication_to_disk(frappe.get_doc("Hugo Publication", pname))


def install_theme(site_name: str, repo_url: str, theme_name: str | None = None) -> dict:
	site_doc = frappe.get_doc("Hugo Site", site_name)
	workspace = ensure_site_structure(site_doc)

	repo_url = (repo_url or "").strip()
	if not repo_url.startswith(("https://", "http://", "git@")):
		frappe.throw("Please provide a valid Git repository URL (https://...)")

	if not theme_name:
		theme_name = repo_url.rstrip("/").split("/")[-1]
		if theme_name.endswith(".git"):
			theme_name = theme_name[:-4]
	theme_name = slugify(theme_name)

	theme_dir = workspace / "themes" / theme_name
	if theme_dir.exists():
		shutil.rmtree(theme_dir)

	proc = subprocess.run(
		["git", "clone", "--depth", "1", repo_url, str(theme_dir)],
		capture_output=True,
		text=True,
		timeout=120,
	)
	if proc.returncode != 0:
		frappe.throw(f"Failed to clone theme:\n{proc.stderr or proc.stdout}")

	# Remove starter layouts so the installed theme renders the site
	layouts_dir = workspace / "layouts"
	if layouts_dir.exists():
		shutil.rmtree(layouts_dir)
		layouts_dir.mkdir(parents=True, exist_ok=True)

	site_doc.theme = theme_name
	site_doc.save(ignore_permissions=True)
	res = build_site(site_doc.name, include_drafts=False)
	res["theme"] = theme_name
	return res


def apply_text_overrides(site_doc, output_dir: Path):
	"""Apply universal build-time 'text::' overrides (text + font/size/color) to static HTML."""
	import html as _html

	overrides = []
	for row in site_doc.get("text_blocks") or []:
		if row.block_key and row.block_key.startswith("text::"):
			orig = row.block_key[len("text::"):].strip()
			if orig:
				overrides.append((
					orig,
					row.content or "",
					(row.get("font_override") or "").strip(),
					int(row.get("font_size_pt") or 0),
					(row.get("color_override") or "").strip(),
				))
	if not overrides or not output_dir.exists():
		return

	for html_file in output_dir.rglob("*.html"):
		try:
			src = html_file.read_text(encoding="utf-8", errors="replace")
			body_idx = src.lower().find("<body")
			if body_idx != -1:
				head_part, body_part = src[:body_idx], src[body_idx:]
			else:
				head_part, body_part = "", src
			updated_body = body_part
			for orig, repl, bfont, bsize, bcolor in overrides:
				if repl == "__HIDDEN__":
					safe_repl = ""
				else:
					safe_repl = _html.escape(repl)
					styles = []
					if bfont:
						styles.append(f"font-family:'{bfont}',sans-serif")
					if bsize > 0:
						styles.append(f"font-size:{bsize}pt")
					if bcolor:
						styles.append(f"color:{bcolor}")
					if styles:
						safe_repl = f'<span style="{";".join(styles)}">{safe_repl}</span>'
				for candidate in dict.fromkeys((orig, _html.escape(orig))):
					updated_body = updated_body.replace(f">{candidate}<", f">{safe_repl}<")
			updated = head_part + updated_body
			if updated != src:
				html_file.write_text(updated, encoding="utf-8")
		except Exception:
			pass


def apply_custom_fonts(site_doc, output_dir: Path, base_url: str):
	"""Bundle uploaded Hugo Fonts into output_dir/fonts/ and inject @font-face + font-size cascade CSS."""
	used_fonts = set()
	heading_font = site_doc.get("default_heading_font")
	heading_size = int(site_doc.get("default_heading_font_size") or 0)
	body_font = site_doc.get("default_body_font")
	body_size = int(site_doc.get("default_body_font_size") or 0)
	primary_color = (site_doc.get("primary_color") or "").strip()
	secondary_color = (site_doc.get("secondary_color") or "").strip()
	tertiary_color = (site_doc.get("tertiary_color") or "").strip()
	if heading_font:
		used_fonts.add(heading_font)
	if body_font:
		used_fonts.add(body_font)

	block_overrides = []
	hidden_blocks = []
	for row in site_doc.get("text_blocks") or []:
		bkey = row.get("block_key") or ""
		bfont = row.get("font_override") or ""
		bsize = int(row.get("font_size_pt") or 0)
		bcolor = (row.get("color_override") or "").strip()
		if bkey and not bkey.startswith("text::") and (row.get("content") or "").strip() == "__HIDDEN__":
			hidden_blocks.append(bkey)
		if (bfont or bsize > 0 or bcolor) and bkey:
			if bfont:
				used_fonts.add(bfont)
			block_overrides.append((bkey, bfont, bsize, bcolor))

	if not (used_fonts or heading_size or body_size or primary_color or secondary_color or tertiary_color or block_overrides or hidden_blocks) or not output_dir.exists():
		return

	css_lines = []
	if used_fonts:
		fonts_dir = output_dir / "fonts"
		fonts_dir.mkdir(parents=True, exist_ok=True)
		clean_base = (base_url or "").rstrip("/")

		for fname in sorted(used_fonts):
			fdoc = frappe.db.get_value(
				"Hugo Font", fname, ["font_name", "font_file", "font_weight", "font_style"], as_dict=True
			)
			if not fdoc or not fdoc.font_file:
				continue
			copied = _copy_frappe_file_to_bundle(fdoc.font_file, fonts_dir)
			if not copied:
				continue
			font_url = copied if copied.startswith(("http://", "https://")) else f"{clean_base}/fonts/{copied}"
			css_lines.append(
				f"@font-face {{ font-family: '{fdoc.font_name}'; src: url('{font_url}'); "
				f"font-weight: {fdoc.font_weight or '100 900'}; font-style: {fdoc.font_style or 'normal'}; font-display: swap; }}"
			)

	if body_font or body_size:
		rules = []
		if body_font:
			rules.append(f"font-family: '{body_font}', system-ui, sans-serif !important;")
		if body_size:
			rules.append(f"font-size: {body_size}pt !important;")
		css_lines.append(f"body {{ {' '.join(rules)} }}")

	if heading_font or heading_size:
		rules = []
		if heading_font:
			rules.append(f"font-family: '{heading_font}', Georgia, serif !important;")
		if heading_size:
			rules.append(f"font-size: {heading_size}pt !important;")
		css_lines.append(f"h1, h2, h3, .serif {{ {' '.join(rules)} }}")

	color_vars = []
	if primary_color:
		color_vars.append(f"--sage:{primary_color};--accent:{primary_color};--teal:{primary_color};--cyan:{primary_color};--gold:{primary_color};")
	if secondary_color:
		color_vars.append(f"--clay:{secondary_color};--sage-dark:{secondary_color};--accent-dark:{secondary_color};--violet:{secondary_color};")
	if color_vars:
		css_lines.append(f":root {{ {' '.join(color_vars)} }}")
	if tertiary_color:
		css_lines.append(f':root:not([data-theme="dark"]) {{ --bg-sage:{tertiary_color};--bg-alt:{tertiary_color}; }}')

	for bkey, bfont, bsize, bcolor in block_overrides:
		if not bkey.startswith("text::"):
			safe_key = bkey.replace('"', '\\"')
			rules = []
			if bfont:
				rules.append(f"font-family: '{bfont}', sans-serif !important;")
			if bsize:
				rules.append(f"font-size: {bsize}pt !important;")
			if bcolor:
				rules.append(f"color: {bcolor} !important;")
			if rules:
				css_lines.append(f'[data-frappe-block="{safe_key}"] {{ {" ".join(rules)} }}')

	for hkey in hidden_blocks:
		safe_key = hkey.replace('"', '\\"')
		css_lines.append(f'[data-frappe-block="{safe_key}"] {{ display: none !important; }}')

	if not css_lines:
		return

	style_tag = '<style id="hm-custom-fonts">\n' + "\n".join(css_lines) + "\n</style>"
	for html_file in output_dir.rglob("*.html"):
		try:
			src = html_file.read_text(encoding="utf-8", errors="replace")
			if "</head>" in src:
				html_file.write_text(src.replace("</head>", style_tag + "\n</head>", 1), encoding="utf-8")
			elif "<body" in src:
				html_file.write_text(src.replace("<body", style_tag + "<body", 1), encoding="utf-8")
		except Exception:
			pass


def build_site(site_name: str, include_drafts: bool = False) -> dict:
	site_doc = frappe.get_doc("Hugo Site", site_name)
	sync_all_for_site(site_doc)
	workspace = get_site_workspace(site_doc.site_name)
	hugo_bin = get_hugo_binary(site_doc)

	preview_base = f"/hugo-preview/{slugify(site_doc.site_name)}/"
	cmd = [hugo_bin, "--minify", "--baseURL", preview_base]
	if include_drafts:
		cmd.append("-D")

	log = frappe.get_doc(
		{
			"doctype": "Hugo Build Log",
			"hugo_site": site_doc.name,
			"status": "Queued",
			"include_drafts": 1 if include_drafts else 0,
			"started_at": now_datetime(),
			"command": " ".join(cmd),
		}
	)
	log.insert(ignore_permissions=True)

	start = time.time()
	proc = subprocess.run(
		cmd,
		cwd=str(workspace),
		capture_output=True,
		text=True,
		timeout=120,
	)
	duration = round(time.time() - start, 2)

	success = proc.returncode == 0
	if success:
		apply_text_overrides(site_doc, workspace / "public")
		apply_custom_fonts(site_doc, workspace / "public", preview_base)
	log.status = "Success" if success else "Failed"
	log.duration_seconds = duration
	log.output = proc.stdout
	log.error_log = proc.stderr
	log.save(ignore_permissions=True)

	frappe.db.set_value(
		"Hugo Site",
		site_doc.name,
		{
			"last_build_status": "Success" if success else "Failed",
			"last_built_on": now_datetime(),
			"workspace_path": str(workspace),
			"publish_dir": str(workspace / "public"),
		},
		update_modified=False,
	)
	frappe.db.commit()

	return {
		"success": success,
		"log": log.name,
		"duration": duration,
		"preview_url": preview_base.rstrip("/"),
		"output": proc.stdout,
		"error": proc.stderr,
	}
