// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Group Reservation", {
	refresh(frm) {
		frm.set_query("event", () => ({
			filters: { start_date: [">=", frappe.datetime.get_today()] },
		}));
		if (frm.doc.status === "Open" && !frm.is_new()) {
			frm.add_custom_button(__("Copy Link for Families"), () =>
				frappe.utils.copy_to_clipboard(
					`${window.location.origin}/camp/join/${frm.doc.join_code}`
				)
			);
		}
	},
});
