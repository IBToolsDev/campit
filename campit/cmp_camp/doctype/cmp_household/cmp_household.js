// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Household", {
	setup(frm) {
		frm.set_query("primary_contact", () => ({
			filters: { name: ["in", (frm.doc.members || []).map((row) => row.member)] },
		}));
	},
	refresh(frm) {
		if (!frm.is_new() && frappe.model.can_create("Cmp Registration")) {
			frm.add_custom_button(__("Register a Camper"), () =>
				campit.open_register_dialog({ household: frm.doc.name })
			);
		}
	},
});
