// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Settings", {
	// Camp Money shows and goes with Payments, and only a new load of the page brings the menus.
	after_save(frm) {
		if ((frm.doc.payment_mode !== "Free") !== frappe.boot.campit_paid)
			window.location.reload();
	},
});
