// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.listview_settings["Cmp Session"] = {
	hide_name_column: true,
	add_fields: [
		"publish",
		"allow_sign_ups",
		"sign_ups_open_on",
		"sign_ups_close_on",
		"start_date",
		"end_date",
	],
	onload(listview) {
		if (!frappe.model.can_create("Cmp Session")) return;
		listview.page.add_inner_button(__("Copy Season"), campit.open_copy_season_dialog);
	},
	get_indicator(doc) {
		const now = frappe.datetime.now_datetime();
		if (!doc.publish) return [__("Draft"), "gray", "publish,=,0"];
		if (doc.end_date < frappe.datetime.get_today())
			return [__("Over"), "gray", "publish,=,1|end_date,<,Today"];
		const is_closed =
			!doc.allow_sign_ups ||
			(doc.sign_ups_open_on && doc.sign_ups_open_on > now) ||
			(doc.sign_ups_close_on
				? doc.sign_ups_close_on < now
				: doc.start_date <= frappe.datetime.get_today());
		if (is_closed) return [__("Closed"), "orange", "publish,=,1|end_date,>=,Today"];
		return [__("Open"), "green", "publish,=,1|end_date,>=,Today"];
	},
};
