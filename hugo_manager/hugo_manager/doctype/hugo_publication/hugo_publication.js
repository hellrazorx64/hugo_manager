frappe.ui.form.on("Hugo Publication", {
	setup(frm) {
		frm.set_query("hugo_folder", () => {
			if (!frm.doc.hugo_site) return {};
			return { filters: { hugo_site: frm.doc.hugo_site } };
		});
	},
	title(frm) {
		if (!frm.doc.slug && frm.doc.title) {
			frm.set_value(
				"slug",
				frm.doc.title
					.toLowerCase()
					.replace(/[^\w\s-]/g, "")
					.replace(/[-\s]+/g, "-")
					.replace(/^-+|-+$/g, "")
			);
		}
	},
	refresh(frm) {
		if (frm.is_new()) return;

		// SEO Health Indicator
		const score = frm.doc.seo_score || 0;
		const color = score >= 80 ? "green" : score >= 50 ? "orange" : "red";
		frm.dashboard.set_headline(
			__("SEO Health Score: <strong style='color:{0}'>{1}%</strong>", [color, score])
		);

		// Shortcode Picker
		frm.add_custom_button(__("Insert Shortcode"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Insert Hugo Shortcode"),
				fields: [
					{
						label: "Shortcode",
						fieldname: "shortcode",
						fieldtype: "Select",
						options: "Action Button (Email / Page / URL)\nYouTube Embed\nFigure with Caption\nCode Block\nCallout Note",
						reqd: 1,
					},
					{
						label: "Button Label (for Action Button)",
						fieldname: "btn_label",
						fieldtype: "Data",
						depends_on: "eval:doc.shortcode=='Action Button (Email / Page / URL)'",
						default: "Prendre rendez-vous →",
					},
					{
						label: "Open Mode",
						fieldname: "btn_mode",
						fieldtype: "Select",
						options: "Normal Link\nIframe Modal (Stay on Page)",
						default: "Normal Link",
						depends_on: "eval:doc.shortcode=='Action Button (Email / Page / URL)'",
					},
					{
						label: "Value / ID / URL (e.g. mailto:info@site.ca, /partenariat, https://...)",
						fieldname: "val",
						fieldtype: "Data",
						reqd: 1,
					},
				],
				primary_action_label: __("Insert"),
				primary_action(values) {
					let snippet = "";
					if (values.shortcode === "Action Button (Email / Page / URL)") {
						const lbl = (values.btn_label || "En savoir plus →").replace(/"/g, "'");
						const modeAttr = values.btn_mode === "Iframe Modal (Stay on Page)" ? ' mode="iframe"' : "";
						snippet = `\n{{< button label="${lbl}" href="${values.val}"${modeAttr} >}}\n`;
					} else if (values.shortcode === "YouTube Embed") {
						snippet = `\n{{< youtube ${values.val} >}}\n`;
					} else if (values.shortcode === "Figure with Caption") {
						snippet = `\n{{< figure src="${values.val}" caption="Caption here" >}}\n`;
					} else if (values.shortcode === "Code Block") {
						snippet = `\n\`\`\`${values.val}\n// code here\n\`\`\`\n`;
					} else {
						snippet = `\n> **Note:** ${values.val}\n`;
					}
					frm.set_value("content", (frm.doc.content || "") + snippet);
					d.hide();
				},
			});
			d.show();
		});

		// Create Translation
		frm.add_custom_button(__("Create Translation"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Create Translation"),
				fields: [
					{
						label: "Target Language Code",
						fieldname: "target_language",
						fieldtype: "Data",
						description: "e.g. en, fr, zh",
						reqd: 1,
					},
					{
						label: "Translated Slug (optional)",
						fieldname: "new_slug",
						fieldtype: "Data",
					},
				],
				primary_action_label: __("Create Draft"),
				primary_action(values) {
					d.hide();
					frappe.call({
						method: "hugo_manager.hugo_manager.doctype.hugo_publication.hugo_publication.create_translation",
						args: {
							source_name: frm.doc.name,
							target_language: values.target_language,
							new_slug: values.new_slug,
						},
						callback(r) {
							if (r.message) {
								frappe.set_route("Form", "Hugo Publication", r.message);
							}
						},
					});
				},
			});
			d.show();
		});

		// Preview Draft
		frm.add_custom_button(__("Preview"), () => {
			frappe.call({
				method: "hugo_manager.hugo_manager.doctype.hugo_publication.hugo_publication.preview_publication",
				args: { name: frm.doc.name },
				freeze: true,
				freeze_message: __("Building draft preview..."),
				callback(r) {
					if (r.message && r.message.success) {
						window.open(r.message.page_url || r.message.preview_url, "_blank");
					} else {
						frappe.msgprint({
							title: __("Preview Build Failed"),
							indicator: "red",
							message: `<pre>${frappe.utils.escape_html(r.message?.error || "Unknown error")}</pre>`,
						});
					}
				},
			});
		});

		// One-click Publish & Build
		if (frm.doc.status !== "Published") {
			frm.add_custom_button(__("Publish & Build"), () => {
				frappe.call({
					method: "hugo_manager.hugo_manager.doctype.hugo_publication.hugo_publication.publish_and_build",
					args: { name: frm.doc.name },
					freeze: true,
					freeze_message: __("Publishing & building Hugo site..."),
					callback(r) {
						if (r.message && r.message.success) {
							frappe.show_alert({
								message: __("Published and built in {0}s", [r.message.duration]),
								indicator: "green",
							});
							frm.reload_doc();
						}
					},
				});
			}).addClass("btn-primary");
		}
	},
});
