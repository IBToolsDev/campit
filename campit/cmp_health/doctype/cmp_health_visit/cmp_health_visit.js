// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Health Visit", {
	refresh(frm) {
		// The title is a link, for which Frappe writes the number of the person.
		const name = frappe.utils.get_link_title("Cmp Person", frm.doc.person);
		if (name) frm.page.set_title(name);
		if (frm.doc.status !== "Closed") return;
		// What comes later is a comment. Not disable_form: the next visit would open locked too.
		frm.set_read_only();
		frm.disable_save();
	},
});
