frappe.ui.form.on("Hugo Deployment", {
	refresh(frm) {
		if (frm.is_new()) return;

		frm.add_custom_button(__("Build All Sites"), () => {
			frappe.call({
				method: "hugo_manager.hugo_manager.doctype.hugo_deployment.hugo_deployment.build_deployment",
				args: { name: frm.doc.name },
				freeze: true,
				freeze_message: __("Building unified multi-site deployment..."),
				callback(r) {
					if (r.message && r.message.success) {
						frappe.show_alert({ message: __("Unified build succeeded!"), indicator: "green" });
						frm.reload_doc();
					}
				},
			});
		}, __("Deploy"));

		frm.add_custom_button(__("Download Production ZIP"), () => {
			const url = `/api/method/hugo_manager.hugo_manager.doctype.hugo_deployment.hugo_deployment.download_deployment_zip?name=${encodeURIComponent(frm.doc.name)}`;
			window.open(url, "_blank");
		}, __("Deploy"));

		frm.add_custom_button(__("Generate Deploy Key"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Generate ED25519 SSH Deploy Key"),
				fields: [
					{
						label: __("Protect with auto-generated 256-bit passphrase"),
						fieldname: "use_passphrase",
						fieldtype: "Check",
						default: 1,
						description: __("Uncheck for a passwordless deploy key (still encrypted at rest in Frappe)."),
					},
					{
						label: __("Do NOT save passphrase on server (one-time view)"),
						fieldname: "dont_store_passphrase",
						fieldtype: "Check",
						default: 0,
						depends_on: "eval:doc.use_passphrase==1",
						description: __("Highest isolation: you save the passphrase in your password manager and enter it on each push."),
					},
				],
				primary_action_label: __("Generate Key"),
				primary_action(values) {
					d.hide();
					frappe.call({
						method: "hugo_manager.hugo_manager.doctype.hugo_deployment.hugo_deployment.generate_deploy_key",
						args: {
							name: frm.doc.name,
							use_passphrase: values.use_passphrase ? 1 : 0,
							store_passphrase: values.dont_store_passphrase ? 0 : 1,
						},
						freeze: true,
						callback(r) {
							if (r.message && r.message.public_key) {
								frm.reload_doc();
								const fp = r.message.fingerprint
									? `<p><b>Fingerprint:</b> <code>${frappe.utils.escape_html(r.message.fingerprint)}</code></p>`
									: "";
								const otp = r.message.one_time_passphrase
									? `<div style="margin-top:12px; padding:12px; border:1px solid #ef4444; background:#fef2f2; color:#991b1b; border-radius:6px;"><b>⚠️ ONE-TIME PASSPHRASE (NOT STORED ON SERVER):</b><br><code style="font-size:1.05em; word-break:break-all; user-select:all;">${frappe.utils.escape_html(r.message.one_time_passphrase)}</code><br><small>Copy this into your password manager now — it will never be shown again.</small></div>`
									: "";
								frappe.msgprint({
									title: __("SSH Deploy Key Generated"),
									indicator: "green",
									message: `<p>Add this public key to your repo's <b>Deploy Keys</b> (with <b>Write access</b>):</p><pre style="white-space:pre-wrap;word-break:break-all;">${frappe.utils.escape_html(r.message.public_key)}</pre>${fp}${otp}`,
								});
							}
						},
					});
				},
			});
			d.show();
		}, __("Deploy"));

		if (frm.doc.git_repo_url) {
			frm.add_custom_button(__("Build & Push to Git"), () => {
				const needsPrompt = Boolean(frm.doc.ssh_private_key && !frm.doc.ssh_passphrase);
				const d = new frappe.ui.Dialog({
					title: __("Build & Push to Git"),
					fields: [
						{
							fieldtype: "HTML",
							options: `<p>Build all mounted sites and force-push to branch <b>${frappe.utils.escape_html(frm.doc.git_branch || "main")}</b>?</p>`,
						},
						{
							label: __("Commit Message"),
							fieldname: "commit_message",
							fieldtype: "Small Text",
							placeholder: __("e.g. Updated pricing page and added FR/EN/ZH translations"),
							description: __("Optional multi-line commit message. Defaults to timestamp if left blank."),
						},
						{
							label: __("SSH Key Passphrase (if not stored on server)"),
							fieldname: "runtime_passphrase",
							fieldtype: "Password",
							hidden: needsPrompt ? 0 : 1,
							description: __("Used in-memory only for this push — never saved."),
						},
					],
					primary_action_label: __("Build & Push"),
					primary_action(values) {
						d.hide();
						frappe.call({
							method: "hugo_manager.hugo_manager.doctype.hugo_deployment.hugo_deployment.push_deployment_to_git",
							args: {
								name: frm.doc.name,
								runtime_passphrase: values.runtime_passphrase || "",
								commit_message: values.commit_message || "",
							},
							freeze: true,
							freeze_message: __("Building & pushing to Git..."),
							callback(r) {
								if (r.message && r.message.success) {
									frappe.show_alert({
										message: __("Pushed to branch {0}!", [r.message.branch]),
										indicator: "green",
									});
									frm.reload_doc();
								}
							},
						});
					},
				});
				d.show();
			}, __("Deploy"));
		}
	},
});
