function load_determining_fields(doctype, callback) {
	if (!doctype) return;
	frappe.call({
		method: "hugo_manager.hugo_manager.doctype.cloud_container.cloud_container.get_doctype_fields",
		args: { doctype },
		callback(r) {
			if (Array.isArray(r.message)) {
				callback(r.message);
			}
		},
	});
}

function load_determining_values(doctype, fieldname, callback) {
	if (!doctype || !fieldname) return;
	frappe.call({
		method: "hugo_manager.hugo_manager.doctype.cloud_container.cloud_container.get_determining_field_values",
		args: { doctype, fieldname },
		callback(r) {
			if (Array.isArray(r.message)) {
				callback(r.message);
			}
		},
	});
}

frappe.ui.form.on("Cloud Container", {
	refresh(frm) {
		const booking_dt = frm.doc.booking_target_doctype || "Lead";
		load_determining_fields(booking_dt, (fields) => {
			if (frm.fields_dict.booking_determining_field && frm.fields_dict.booking_determining_field.set_data) {
				frm.fields_dict.booking_determining_field.set_data(fields);
			}
			const grid = frm.fields_dict.forms && frm.fields_dict.forms.grid;
			if (grid) {
				grid.update_docfield_property("determining_field", "options", fields.join("\n"));
			}
		});

		if (frm.doc.booking_determining_field) {
			load_determining_values(booking_dt, frm.doc.booking_determining_field, (vals) => {
				if (frm.fields_dict.booking_determining_value && frm.fields_dict.booking_determining_value.set_data) {
					frm.fields_dict.booking_determining_value.set_data(vals);
				}
			});
		}

		if (!frm.is_new()) {
			frm.add_custom_button(__("Test Connection"), () => {
				frm.call("test_connection").then((r) => {
					if (r.message && r.message.ok) {
						frappe.msgprint(
							__("Connected! Found {0} object(s) in bucket.", [r.message.object_count])
						);
						frm.reload_doc();
					}
				});
			}, __("R2 Actions"));

			frm.add_custom_button(__("Push Availability JSON"), () => {
				frm.call("push_availability").then((r) => {
					if (r.message && r.message.ok) {
						frappe.msgprint(
							__("Pushed {0} open slot(s) across {1} day(s) to {2}.", [
								r.message.slots,
								r.message.days,
								r.message.key,
							])
						);
						frm.reload_doc();
					}
				});
			}, __("R2 Actions"));

			frm.add_custom_button(__("Pull Pending Leads"), () => {
				frm.call("pull_pending_leads").then((r) => {
					if (r.message && r.message.ok) {
						frappe.msgprint(
							__("Imported {0} item(s) ({1} failed).", [
								r.message.imported,
								r.message.failed,
							])
						);
						frm.reload_doc();
					}
				});
			}, __("R2 Actions"));
		}
	},

	booking_target_doctype(frm) {
		load_determining_fields(frm.doc.booking_target_doctype || "Lead", (fields) => {
			if (frm.fields_dict.booking_determining_field && frm.fields_dict.booking_determining_field.set_data) {
				frm.fields_dict.booking_determining_field.set_data(fields);
			}
		});
	},

	booking_determining_field(frm) {
		load_determining_values(
			frm.doc.booking_target_doctype || "Lead",
			frm.doc.booking_determining_field,
			(vals) => {
				if (frm.fields_dict.booking_determining_value && frm.fields_dict.booking_determining_value.set_data) {
					frm.fields_dict.booking_determining_value.set_data(vals);
				}
			}
		);
	},
});

frappe.ui.form.on("Cloud Container Form", {
	target_doctype(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		load_determining_fields(row.target_doctype || "Lead", (fields) => {
			const grid = frm.fields_dict.forms && frm.fields_dict.forms.grid;
			if (grid) {
				grid.update_docfield_property("determining_field", "options", fields.join("\n"));
			}
		});
	},

	determining_field(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		load_determining_values(row.target_doctype || "Lead", row.determining_field, (vals) => {
			const grid = frm.fields_dict.forms && frm.fields_dict.forms.grid;
			if (grid) {
				grid.update_docfield_property("determining_value", "options", vals.join("\n"));
				const grid_row = grid.get_row(cdn);
				if (grid_row && grid_row.on_grid_fields_dict && grid_row.on_grid_fields_dict.determining_value) {
					const ctrl = grid_row.on_grid_fields_dict.determining_value;
					if (ctrl.set_data) ctrl.set_data(vals);
				}
			}
		});
	},
});
