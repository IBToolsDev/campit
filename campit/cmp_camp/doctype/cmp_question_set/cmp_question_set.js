// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Question Set", {
	kind(frm) {
		// What most waivers need. The camp changes it where it does not fit.
		if (frm.is_new() && frm.doc.kind === "Waiver")
			frm.set_value({ needed_for: "Every Camper", blocks_check_in: 1 });
	},
});
