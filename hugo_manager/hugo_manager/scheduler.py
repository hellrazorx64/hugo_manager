import frappe
from frappe.utils import now_datetime

from hugo_manager.hugo_manager.hugo_engine import build_site, sync_publication_to_disk


def publish_scheduled_posts():
	"""Publish any Hugo Publications whose publish_date has passed and rebuild affected sites."""
	due = frappe.get_all(
		"Hugo Publication",
		filters={"status": "Scheduled", "publish_date": ("<=", now_datetime())},
		fields=["name", "hugo_site"],
	)
	if not due:
		return

	sites_to_build = set()
	for row in due:
		doc = frappe.get_doc("Hugo Publication", row.name)
		doc.status = "Published"
		doc.save(ignore_permissions=True)
		sync_publication_to_disk(doc)
		sites_to_build.add(row.hugo_site)

	for site_name in sites_to_build:
		build_site(site_name, include_drafts=False)
