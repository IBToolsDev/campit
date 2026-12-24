// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Registration", {
	setup(frm) {
		frm.set_query("group_reservation", () => ({ filters: { event: frm.doc.event || "" } }));
	},
	refresh(frm) {
		// A session shares this table and shows there how many of an extra it has. Here one takes some.
		const grid = frm.fields_dict.items.grid;
		grid.update_docfield_property("my_quantity", "in_list_view", 1);
		["quantity_needed", "is_limited", "description"].forEach((field) =>
			grid.update_docfield_property(field, "hidden", 1)
		);
		grid.update_docfield_property("price", "hidden", frappe.boot.campit_paid ? 0 : 1);
		grid.update_docfield_property("price", "read_only", 1);
		grid.reset_grid();
		offer_selections(frm);
		if (!frm.is_new() && frm.perm[0].write) add_office_buttons(frm);
	},
	event: offer_selections,
});

// Only the buttons that fit the status. Each one calls a method of the registration.
function add_office_buttons(frm) {
	const { status, hold_expires_on } = frm.doc;
	const call = (method, args) => frm.call(method, args).then(() => frm.reload_doc());

	if (status === "Pending" && !hold_expires_on) {
		frm.add_custom_button(__("Approve"), () => call("approve")).addClass("btn-primary");
		frm.add_custom_button(__("Decline"), () =>
			frappe.prompt(
				{
					fieldname: "reason",
					fieldtype: "Small Text",
					label: __("Note for the Office"),
					description: __("The family does not see it."),
				},
				(values) => call("decline", values),
				__("Decline Registration"),
				__("Decline")
			)
		);
	}
	if (status === "Cancelled") {
		frm.add_custom_button(__("Reinstate"), () => call("reinstate"));
		return;
	}
	frm.add_custom_button(__("Move to Another Camp Week"), () => campit.open_move_dialog(frm));
	frm.add_custom_button(__("Cancel Registration"), () =>
		frappe.prompt(
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
			(values) => call("cancel", values),
			__("Cancel Registration"),
			__("Cancel Registration")
		)
	);
}
// What the family hears about this registration, and whom the office has to call instead.
frappe.ui.form.on("Cmp Registration", {
	refresh(frm) {
		if (frm.is_new()) return;
		const problems = frm.doc.__onload?.email_problems || [];
		frm.set_intro(problems.map(frappe.utils.escape_html).join("<br>"), "orange");
		if (frm.doc.status === "Cancelled" || !frm.perm[0].write) return;
		frm.add_custom_button(__("Send Confirmation Again"), () =>
			frm
				.call({ method: "send_confirmation", doc: frm.doc, freeze: true })
				.then(({ message }) =>
					frappe.show_alert({
						message: __("Sent to {0}", [
							message.map(frappe.utils.escape_html).join(", "),
						]),
						indicator: "green",
					})
				)
		);
	},
});

function offer_selections(frm) {
	// Camp Finance reads registrations, but no camp weeks.
	if (!frm.doc.event || !frappe.model.can_read("Cmp Session")) return;
	frappe.db.get_doc("Cmp Session", frm.doc.event).then((session) => {
		// An Autocomplete field reads its options only once, when the form is made.
		frm.fields_dict.selection.set_data(session.selections.map((row) => row.selection));
	});
}
