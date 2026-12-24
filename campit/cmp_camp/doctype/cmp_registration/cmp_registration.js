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

function offer_selections(frm) {
	if (!frm.doc.event) return;
	frappe.db.get_doc("Cmp Session", frm.doc.event).then((session) => {
		// An Autocomplete field reads its options only once, when the form is made.
		frm.fields_dict.selection.set_data(session.selections.map((row) => row.selection));
	});
}
