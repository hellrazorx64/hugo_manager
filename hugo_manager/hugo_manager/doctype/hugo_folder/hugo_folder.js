frappe.ui.form.on("Hugo Folder", {
	folder_name(frm) {
		if (!frm.doc.slug && frm.doc.folder_name) {
			frm.set_value(
				"slug",
				frm.doc.folder_name
					.toLowerCase()
					.replace(/[^\w\s-]/g, "")
					.replace(/[-\s]+/g, "-")
					.replace(/^-+|-+$/g, "")
			);
		}
	},
	setup(frm) {
		frm.set_query("parent_hugo_folder", () => {
			if (!frm.doc.hugo_site) return {};
			return { filters: { hugo_site: frm.doc.hugo_site } };
		});
	},
});
