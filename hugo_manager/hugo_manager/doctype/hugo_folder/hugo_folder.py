import frappe
from frappe.utils.nestedset import NestedSet

from hugo_manager.hugo_manager.hugo_engine import build_site, slugify, sync_folder_to_disk


class HugoFolder(NestedSet):
	nsm_parent_field = "parent_hugo_folder"

	def before_validate(self):
		if not self.slug and self.folder_name:
			self.slug = slugify(self.folder_name)
		elif self.slug:
			self.slug = slugify(self.slug)

	def on_update(self):
		super().on_update()
		sync_folder_to_disk(self)
		if self.hugo_site and frappe.db.get_value("Hugo Site", self.hugo_site, "auto_build_on_publish"):
			build_site(self.hugo_site, include_drafts=False)
