// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Camp Household Account"] = {
	filters: [
		{
			fieldname: "household",
			label: __("Household"),
			fieldtype: "Link",
			options: "Cmp Household",
		},
	],
};
