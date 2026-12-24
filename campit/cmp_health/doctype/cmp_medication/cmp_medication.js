// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

const GIVE_BACK = "campit.cmp_health.medicines.give_back";

frappe.ui.form.on("Cmp Medication", {
	refresh(frm) {
		campit.add_print_buttons(frm);
		if (frm.doc.registration) return show_copy(frm);
		// One spelling for one medicine makes the lists of the nurse short.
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

// What the camp has for one camp week. Nobody changes it here, but it can go home after the last day.
function show_copy(frm) {
	// Not disable_form: the next medicine would open locked too.
	frm.set_read_only();
	frm.disable_save();
	if (!["Accepted", "Stopped"].includes(frm.doc.status)) return;
	frm.add_custom_button(__("Returned"), () => {
		const fields = [
			{
				fieldname: "count_returned",
				fieldtype: "Float",
				label: __("How many go home?"),
				default: frm.doc.count_left,
				non_negative: 1,
			},
		];
		// Nobody counts a cream.
		if (!frm.doc.count_per_dose)
			return frappe.confirm(__("Did this medicine go home?"), () => give_back(frm));
		frappe.prompt(fields, (values) => give_back(frm, values), __("Returned"), __("Save"));
	});
	frm.add_custom_button(__("Not Returned"), () =>
		frappe.prompt(
			[
				{
					fieldname: "not_returned",
					fieldtype: "Small Text",
					label: __("Where is it?"),
					description: __("Such as: thrown away, or the family will come for it."),
					reqd: 1,
				},
			],
			(values) => give_back(frm, values),
			__("Not Returned"),
			__("Save")
		)
	);
}

function give_back(frm, values) {
	frappe.xcall(GIVE_BACK, { medication: frm.doc.name, ...values }).then(() => frm.reload_doc());
}
