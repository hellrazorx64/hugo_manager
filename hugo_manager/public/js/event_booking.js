frappe.ui.form.on("Event", {
	refresh(frm) {
		if (frm.is_new()) return;
		const subject = frm.doc.subject || "";
		if (subject.startsWith("[Pending]") && frm.doc.status !== "Cancelled") {
			frm.add_custom_button(__("Accept Booking"), () => {
				frappe.call({
					method: "hugo_manager.hugo_manager.doctype.cloud_container.cloud_container.accept_booking_event",
					args: { event_name: frm.doc.name },
					callback(r) {
						if (r.message && r.message.ok) {
							frappe.msgprint(
								r.message.emailed
									? __("Booking accepted and confirmation email (.ics) sent.")
									: __("Booking accepted and slot kept reserved.")
							);
							frm.reload_doc();
						}
					},
				});
			}, __("Booking"));

			frm.add_custom_button(__("Reject & Free Slot"), () => {
				frappe.confirm(
					__("Cancel this booking and immediately re-open the slot in Cloudflare R2?"),
					() => {
						frappe.call({
							method: "hugo_manager.hugo_manager.doctype.cloud_container.cloud_container.reject_booking_event",
							args: { event_name: frm.doc.name },
							callback(r) {
								if (r.message && r.message.ok) {
									frappe.msgprint(
										__("Booking rejected. Refreshed availability on: {0}", [
											(r.message.containers_refreshed || []).join(", ") || "none",
										])
									);
									frm.reload_doc();
								}
							},
						});
					}
				);
			}, __("Booking"));
		}
	},
});
