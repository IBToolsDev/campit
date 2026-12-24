// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// A teenager can be a junior counselor. The page of a younger child offers no staff check.
const YOUNGEST_STAFF = 13;

frappe.ui.form.on("Cmp Person", {
	refresh(frm) {
		const is_too_young = frm.doc.birth_date && frm.doc.age < YOUNGEST_STAFF;
		if (!frm.is_new() && !is_too_young && frappe.model.can_create("Cmp Background Check")) {
			frm.add_custom_button(__("Add Staff Check"), () =>
				frappe.new_doc("Cmp Background Check", { person: frm.doc.name })
			);
		}
		// Only a Camp Manager gets these names from the server.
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
