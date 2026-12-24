// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Background Check", {
	setup(frm) {
		frm.set_query("check_type", () => ({ filters: { is_active: 1 } }));
	},
});
