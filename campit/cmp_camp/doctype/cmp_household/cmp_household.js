// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Household", {
	setup(frm) {
		frm.set_query("primary_contact", () => ({
			filters: { name: ["in", (frm.doc.members || []).map((row) => row.member)] },
		}));
	},
});

// Whom the camp cannot reach by email, so that the office calls them.
frappe.ui.form.on("Cmp Household", {
	refresh(frm) {
		const problems = frm.doc.__onload?.email_problems || [];
		frm.set_intro(problems.map(frappe.utils.escape_html).join("<br>"), "orange");
	},
});
