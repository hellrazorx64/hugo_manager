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

function apply_grid_autocomplete(grid, cdn, fieldname, values) {
	if (!grid) return;
	grid.update_docfield_property(fieldname, "options", values.join("\n"));
	const grid_row = cdn ? grid.get_row(cdn) : null;
	if (!grid_row) return;
	const inline_ctrl = grid_row.on_grid_fields_dict && grid_row.on_grid_fields_dict[fieldname];
	if (inline_ctrl && inline_ctrl.set_data) {
		inline_ctrl.set_data(values);
	}
	const form_ctrl =
		grid_row.grid_form &&
		grid_row.grid_form.fields_dict &&
		grid_row.grid_form.fields_dict[fieldname];
	if (form_ctrl && form_ctrl.set_data) {
		form_ctrl.set_data(values);
	}
}

function sync_form_row_determining_values(frm, row) {
	if (!row) return;
	const dt = row.target_doctype || "Lead";
	const fieldname = row.determining_field || "custom_intake_form";
	load_determining_values(dt, fieldname, (vals) => {
		const grid = frm.fields_dict.forms && frm.fields_dict.forms.grid;
		apply_grid_autocomplete(grid, row.name, "determining_value", vals);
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

		// Pre-populate determining_value options for existing rows (or default custom_intake_form)
		if (Array.isArray(frm.doc.forms) && frm.doc.forms.length) {
			frm.doc.forms.forEach((row) => sync_form_row_determining_values(frm, row));
		} else {
			load_determining_values("Lead", "custom_intake_form", (vals) => {
				const grid = frm.fields_dict.forms && frm.fields_dict.forms.grid;
				apply_grid_autocomplete(grid, null, "determining_value", vals);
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
	forms_add(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		sync_form_row_determining_values(frm, row);
	},

	form_render(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		load_determining_fields(row.target_doctype || "Lead", (fields) => {
			const grid = frm.fields_dict.forms && frm.fields_dict.forms.grid;
			apply_grid_autocomplete(grid, cdn, "determining_field", fields);
		});
		sync_form_row_determining_values(frm, row);
	},

	target_doctype(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		load_determining_fields(row.target_doctype || "Lead", (fields) => {
			const grid = frm.fields_dict.forms && frm.fields_dict.forms.grid;
			apply_grid_autocomplete(grid, cdn, "determining_field", fields);
		});
		sync_form_row_determining_values(frm, row);
	},

	determining_field(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		sync_form_row_determining_values(frm, row);
	},
});
