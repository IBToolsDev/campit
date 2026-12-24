// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Communication Consent", {
	refresh(frm) {
		if (frm.is_new()) return;

		frm.set_intro(
			__(
				"An answer stays as it was given. When the person changes their mind, add a new one."
			),
			"blue"
		);
		if (frappe.model.can_create(frm.doctype)) {
			frm.add_custom_button(__("Add a New Answer"), () =>
				frappe.new_doc(frm.doctype, {
					person: frm.doc.person,
					channel: frm.doc.channel,
					purpose: frm.doc.purpose,
					status: frm.doc.status === "Given" ? "Withdrawn" : "Given",
				})
			);
		}
	},
});
