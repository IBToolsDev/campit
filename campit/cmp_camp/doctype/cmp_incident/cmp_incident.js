// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Incident", {
	refresh(frm) {
		const is_reviewer = frappe.user.has_role(["Camp Manager", "Camp Safeguarding"]);
		frm.toggle_enable("status", is_reviewer);
		if (frm.is_new()) return;
		if (is_reviewer) {
			if (frm.doc.status === "Open")
				frm.add_custom_button(__("Mark as Reviewed"), () => mark_as_reviewed(frm));
		} else if (frm.doc.reported_by !== frappe.session.user) {
			// A nurse changes only what she reported herself (cmp_incident.py).
			frm.disable_form();
		}
	},
	after_save(frm) {
		if (!frm.doc.is_confidential || frappe.user.has_role("Camp Safeguarding")) return;
		const { doctype, docname } = frm;
		frappe.set_route("List", doctype).then(() => {
			// The browser still has what this user no longer reads. Any earlier, Frappe would ask for it again.
			frappe.model.clear_doc(doctype, docname);
			frappe.show_alert({
				message: __("Camp Safeguarding has the report. You can't open it any more."),
				indicator: "green",
			});
		});
	},
});

function mark_as_reviewed(frm) {
	frappe.confirm(
		__(
			"After this nobody can change what the incident says. You can still add comments. Go on?"
		),
		() => frm.set_value("status", "Reviewed").then(() => frm.save())
	);
}
