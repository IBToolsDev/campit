// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// What a church or another group asked for at /camp/inquire (campit/inquiries.py).
frappe.ui.form.on("Cmp Form Response", {
	refresh(frm) {
		const get_answer = (question) =>
			(frm.doc.answers || []).find((row) => row.question === question)?.answer;
		if (frm.is_new() || frm.doc.group_reservation || !get_answer("organization")) return;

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
	},
});
