// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Question Set", {
	refresh(frm) {
		if (!frm.doc.is_sample) return;
		frm.set_intro(
			frm.doc.kind === "Waiver"
				? __(
						"This text is a sample. Let your camp's own lawyer or insurance company read it, change what does not fit, and then tick Active. If your camp does not need it, choose Not Required under Needed For."
				  )
				: __(
						"These questions are a sample. Read them, change what does not fit your camp, and then tick Active."
				  ),
			"orange"
		);
	},
	kind(frm) {
		// What most waivers need. The camp changes it where it does not fit.
		if (frm.is_new() && frm.doc.kind === "Waiver")
			frm.set_value({ needed_for: "Every Camper", blocks_check_in: 1 });
	},
});
