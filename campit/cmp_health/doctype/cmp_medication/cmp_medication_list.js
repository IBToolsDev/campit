// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.listview_settings["Cmp Medication"] = {
	hide_name_column: true,
	onload(listview) {
		listview.page.add_actions_menu_item(__("Returned"), () => give_back(listview), false);
	},
};

// Everything that is left goes home. What the camp does not have stays as it is.
async function give_back(listview) {
	const kept = listview
		.get_checked_items()
		.filter(({ status }) => ["Accepted", "Stopped"].includes(status));
	try {
		for (const { name } of kept)
			await frappe.xcall("campit.cmp_health.medicines.give_back", { medication: name });
		frappe.show_alert({ message: __("Returned: {0}", [kept.length]), indicator: "green" });
	} finally {
		listview.clear_checked_items();
		listview.refresh();
	}
}
