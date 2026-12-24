// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Person", {
	// Only a Camp Manager gets these names from the server.
	refresh(frm) {
		const links = (frm.doc.__onload?.pickup_restrictions || []).map((name) =>
			frappe.utils.get_form_link("Cmp Pickup Restriction", name, true, __("Open it"))
		);
		frm.set_intro(
			links.length
				? `${__("There is someone who must not collect this child.")} ${links.join(" ")}`
				: "",
			"red"
		);
	},
});
