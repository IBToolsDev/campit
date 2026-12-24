// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Camp Health Log"] = {
	filters: [
		{
			fieldname: "session",
			label: __("Camp Week"),
			fieldtype: "Link",
			options: "Cmp Session",
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
		},
		{
			fieldname: "show",
			label: __("Show"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("Visits and Doses") },
				{ value: "Visits", label: __("Visits") },
				{ value: "Doses", label: __("Doses") },
			],
		},
	],
	onload: campit.add_health_download,
};
