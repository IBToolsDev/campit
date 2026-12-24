// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Form Response", {
	refresh(frm) {
		if (frm.is_new()) return;
		add_correction_button(frm);
		add_reservation_button(frm);
	},
});

// Send the form back to the family, with a note that they read in the camp app.
function add_correction_button(frm) {
	if (!frm.doc.subject || frm.doc.status === "Needs Correction") return;
	frm.add_custom_button(__("Needs Correction"), () =>
		frappe.prompt(
			{
				fieldname: "note",
				fieldtype: "Small Text",
				label: __("What to Correct"),
				description: __(
					"The family reads this in the camp app and fills in the form again."
				),
				reqd: 1,
			},
			({ note }) =>
				frappe
					.call({
						method: "campit.cmp_camp.required_forms.mark_for_correction",
						args: { response: frm.doc.name, note },
						freeze: true,
					})
					.then(() => frm.reload_doc()),
			__("Needs Correction"),
			__("Send Back")
		)
	);
}

// What a church or another group asked for at /camp/inquire (campit/inquiries.py).
function add_reservation_button(frm) {
	const get_answer = (question) =>
		(frm.doc.answers || []).find((row) => row.question === question)?.answer;
	if (frm.doc.group_reservation || !get_answer("organization")) return;

	frm.add_custom_button(__("Make Reservation"), () =>
		frappe.prompt(
			[
				{
					fieldname: "event",
					fieldtype: "Link",
					label: __("Session"),
					options: "Cmp Session",
					reqd: 1,
					default: frm.doc.event,
					get_query: () => ({
						filters: { start_date: [">=", frappe.datetime.get_today()] },
					}),
				},
				{
					fieldname: "spots_held",
					fieldtype: "Int",
					label: __("Places Held"),
					non_negative: 1,
					default: cint(get_answer("group_size")),
					description: __("None are held before you set the reservation to Open."),
				},
			],
			(values) =>
				frm
					.call({
						method: "make_reservation",
						doc: frm.doc,
						args: values,
						freeze: true,
					})
					.then(({ message }) =>
						frappe.set_route("Form", "Cmp Group Reservation", message)
					),
			__("Make Reservation"),
			__("Make")
		)
	);
}
