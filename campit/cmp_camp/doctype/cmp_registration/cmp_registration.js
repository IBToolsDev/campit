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
		["price", "quantity_needed", "is_limited", "description"].forEach((field) =>
			grid.update_docfield_property(field, "hidden", 1)
		);
		grid.reset_grid();
		offer_selections(frm);
	},
	event: offer_selections,
});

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
	if (!frm.doc.event) return;
	frappe.db.get_doc("Cmp Session", frm.doc.event).then((session) => {
		// An Autocomplete field reads its options only once, when the form is made.
		frm.fields_dict.selection.set_data(session.selections.map((row) => row.selection));
	});
}
