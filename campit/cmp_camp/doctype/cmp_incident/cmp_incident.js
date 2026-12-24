// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Incident", {
	refresh(frm) {
		const is_reviewer = frappe.user.has_role(["Camp Manager", "Camp Safeguarding"]);
		if (frm.is_new() || frm.doc.status !== "Open" || !is_reviewer) return;
		frm.add_custom_button(__("Mark as Reviewed"), () => mark_as_reviewed(frm));
	},
	after_save(frm) {
		if (!frm.doc.is_confidential || frappe.user.has_role("Camp Safeguarding")) return;
		// The browser still has what this user no longer reads.
		frappe.model.clear_doc(frm.doctype, frm.docname);
		frappe.set_route("List", frm.doctype);
		frappe.show_alert({
			message: __("Camp Safeguarding has the report. You can't open it any more."),
			indicator: "green",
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
