// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Payment", {
	setup(frm) {
		frm.set_query("group_reservation", () => ({
			filters: { organization: frm.doc.organization || "" },
		}));
	},
	refresh(frm) {
		// A card payment comes from the family, never from this form.
		const { options } = frappe.meta.get_docfield("Cmp Payment", "payment_method");
		const methods = options.split("\n").filter((method) => method !== "Online");
		frm.set_df_property("payment_method", "options", frm.is_new() ? methods : options);
	},
});
