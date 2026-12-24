// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.listview_settings["Cmp Registration"] = {
	hide_name_column: true,
	onload(listview) {
		if (!frappe.model.can_write("Cmp Registration")) return;
		listview.page.add_actions_menu_item(__("Approve"), () => approve(listview), false);
	},
};

function approve(listview) {
	const names = listview.get_checked_items(true);
	frappe
		.xcall("campit.office.approve_registrations", { names })
		.then(({ approved, refused }) => {
			const sentences = [__("Approved: {0}", [approved]), ...refused];
			frappe.msgprint(sentences.map(frappe.utils.escape_html).join("<br>"));
			listview.clear_checked_items();
			listview.refresh();
		});
}
