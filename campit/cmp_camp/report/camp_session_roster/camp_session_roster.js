// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Camp Session Roster"] = {
	filters: [
		{
			fieldname: "session",
			label: __("Camp Week"),
			fieldtype: "Link",
			options: "Cmp Session",
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: ["Confirmed", "Pending", "Waitlisted", "Cancelled"],
			default: "Confirmed",
		},
	],
	onload: campit.choose_next_session,
};
