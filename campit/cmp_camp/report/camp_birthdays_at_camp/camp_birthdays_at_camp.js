// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Camp Birthdays at Camp"] = {
	filters: [
		{
			fieldname: "session",
			label: __("Camp Week"),
			fieldtype: "Link",
			options: "Cmp Session",
		},
	],
	onload: campit.choose_next_session,
};
