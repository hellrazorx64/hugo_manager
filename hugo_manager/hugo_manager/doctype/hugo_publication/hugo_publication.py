import frappe
from frappe.model.document import Document

from hugo_manager.hugo_manager.hugo_engine import (
	build_site,
	get_folder_rel_path,
	slugify,
	sync_publication_to_disk,
)


class HugoPublication(Document):
	def before_validate(self):
		if not self.slug and self.title:
			self.slug = slugify(self.title)
		elif self.slug:
			self.slug = slugify(self.slug)

		self.seo_score = self._compute_seo_score()
		self.preview_url = self._compute_preview_url()

	def on_update(self):
		sync_publication_to_disk(self)
		if self.status == "Published":
			auto_build = frappe.db.get_value("Hugo Site", self.hugo_site, "auto_build_on_publish")
			if auto_build:
				build_site(self.hugo_site, include_drafts=False)

	def _compute_seo_score(self) -> int:
		score = 0
		if self.title and 15 <= len(self.title) <= 70:
			score += 25
		elif self.title:
			score += 10
		if self.meta_description and 80 <= len(self.meta_description) <= 165:
			score += 25
		elif self.meta_description:
			score += 10
		if self.featured_image:
			score += 20
		if self.tags:
			score += 15
		if self.content and len(self.content.strip()) >= 150:
			score += 15
		return min(score, 100)

	def _compute_preview_url(self) -> str:
		if not self.hugo_site or not self.slug:
			return ""
		rel_folder = get_folder_rel_path(self.hugo_folder)
		folder_part = f"{rel_folder.as_posix()}/" if str(rel_folder) not in ("", ".") else ""
		return f"/hugo-preview/{slugify(self.hugo_site)}/{folder_part}{slugify(self.slug)}"


@frappe.whitelist()
def preview_publication(name: str):
	doc = frappe.get_doc("Hugo Publication", name)
	res = build_site(doc.hugo_site, include_drafts=True)
	res["page_url"] = doc.preview_url
	return res


@frappe.whitelist()
def publish_and_build(name: str):
	doc = frappe.get_doc("Hugo Publication", name)
	doc.status = "Published"
	doc.save()
	res = build_site(doc.hugo_site, include_drafts=False)
	res["page_url"] = doc.preview_url
	return res


@frappe.whitelist()
def create_translation(source_name: str, target_language: str, new_slug: str | None = None):
	src = frappe.get_doc("Hugo Publication", source_name)
	target_language = (target_language or "").strip().lower()
	if not target_language:
		frappe.throw("Please specify a target language code (e.g. en, fr, zh).")

	tkey = src.translation_key or src.slug
	if not src.translation_key:
		src.db_set("translation_key", tkey, update_modified=False)

	slug = slugify(new_slug or f"{target_language}-{src.slug}")
	new_doc = frappe.get_doc(
		{
			"doctype": "Hugo Publication",
			"title": f"[{target_language.upper()}] {src.title}",
			"slug": slug,
			"hugo_site": src.hugo_site,
			"hugo_folder": src.hugo_folder,
			"status": "Draft",
			"language": target_language,
			"translation_key": tkey,
			"weight": src.weight,
			"featured_image": src.featured_image,
			"summary": src.summary,
			"meta_description": src.meta_description,
			"tags": src.tags,
			"categories": src.categories,
			"content": src.content,
		}
	)
	new_doc.insert()
	return new_doc.name
