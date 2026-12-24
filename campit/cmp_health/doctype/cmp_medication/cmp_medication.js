// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Medication", {
	// One spelling for one medicine makes the lists of the nurse short.
	refresh(frm) {
		frappe.db
			.get_list("Cmp Medication", {
				fields: ["medication_name"],
				group_by: "medication_name",
				order_by: "medication_name",
				limit: 0,
			})
			.then((rows) =>
				frm.fields_dict.medication_name.set_data(rows.map((row) => row.medication_name))
			);
	},
});
