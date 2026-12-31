frappe.ui.form.on("Hugo Site", {
	refresh(frm) {
		frappe.call({
			method: "hugo_manager.hugo_manager.doctype.hugo_site.hugo_site.get_available_themes",
			args: { site_name: frm.is_new() ? "" : frm.doc.name },
			callback(r) {
				if (Array.isArray(r.message)) {
					if (frm.fields_dict.theme && frm.fields_dict.theme.set_data) {
						frm.fields_dict.theme.set_data(r.message);
					}
					frm.set_df_property("theme", "options", r.message.join("\n"));
				}
			},
		});

		if (frm.is_new()) return;

		frm.add_custom_button(__("Build Site"), () => {
			frappe.call({
				method: "hugo_manager.hugo_manager.doctype.hugo_site.hugo_site.trigger_build",
				args: { site_name: frm.doc.name, include_drafts: 0 },
				freeze: true,
				freeze_message: __("Building Hugo site..."),
				callback(r) {
					if (r.message && r.message.success) {
						frappe.show_alert({
							message: __("Build succeeded in {0}s", [r.message.duration]),
							indicator: "green",
						});
						frm.reload_doc();
					} else {
						frappe.msgprint({
							title: __("Build Failed"),
							indicator: "red",
							message: `<pre>${frappe.utils.escape_html(r.message?.error || "Unknown error")}</pre>`,
						});
					}
				},
			});
		}, __("Actions"));

		frm.add_custom_button(__("Build with Drafts"), () => {
			frappe.call({
				method: "hugo_manager.hugo_manager.doctype.hugo_site.hugo_site.trigger_build",
				args: { site_name: frm.doc.name, include_drafts: 1 },
				freeze: true,
				freeze_message: __("Building Hugo site (with drafts)..."),
				callback(r) {
					if (r.message && r.message.success) {
						frappe.show_alert({
							message: __("Draft build succeeded in {0}s", [r.message.duration]),
							indicator: "green",
						});
						window.open(r.message.preview_url, "_blank");
						frm.reload_doc();
					}
				},
			});
		}, __("Actions"));

		frm.add_custom_button(__("Install Theme"), () => {
			const presets = {
				"PaperMod (Clean Blog)": {
					url: "https://github.com/adityatelange/hugo-PaperMod.git",
					name: "PaperMod",
				},
				"Ananke (Official Starter)": {
					url: "https://github.com/theNewDynamic/gohugo-theme-ananke.git",
					name: "ananke",
				},
				"Terminal (Minimal Retro)": {
					url: "https://github.com/panr/hugo-theme-terminal.git",
					name: "terminal",
				},
				"Book (Documentation)": {
					url: "https://github.com/alex-shpak/hugo-book.git",
					name: "hugo-book",
				},
				"Custom Git URL": { url: "", name: "" },
			};
			const d = new frappe.ui.Dialog({
				title: __("Install Hugo Theme"),
				fields: [
					{
						label: "Preset Theme",
						fieldname: "preset",
						fieldtype: "Select",
						options: Object.keys(presets).join("\n"),
						default: "PaperMod (Clean Blog)",
						onchange() {
							const p = presets[d.get_value("preset")] || {};
							if (p.url) {
								d.set_value("repo_url", p.url);
								d.set_value("theme_name", p.name);
							}
						},
					},
					{
						label: "Git Repository URL",
						fieldname: "repo_url",
						fieldtype: "Data",
						default: "https://github.com/adityatelange/hugo-PaperMod.git",
						reqd: 1,
					},
					{
						label: "Theme Folder Name",
						fieldname: "theme_name",
						fieldtype: "Data",
						default: "PaperMod",
					},
				],
				primary_action_label: __("Install & Build"),
				primary_action(values) {
					d.hide();
					frappe.call({
						method: "hugo_manager.hugo_manager.doctype.hugo_site.hugo_site.install_hugo_theme",
						args: {
							site_name: frm.doc.name,
							repo_url: values.repo_url,
							theme_name: values.theme_name,
						},
						freeze: true,
						freeze_message: __("Cloning theme & rebuilding site..."),
						callback(r) {
							if (r.message && r.message.success) {
								frappe.show_alert({
									message: __("Theme '{0}' installed & built!", [r.message.theme]),
									indicator: "green",
								});
								frm.reload_doc();
							}
						},
					});
				},
			});
			d.show();
		}, __("Actions"));

		frm.add_custom_button(__("Open Preview"), () => {
			frappe.call({
				method: "hugo_manager.hugo_manager.doctype.hugo_site.hugo_site.get_preview_url",
				args: { site_name: frm.doc.name },
				callback(r) {
					if (r.message) window.open(r.message, "_blank");
				},
			});
		});
	},
});
