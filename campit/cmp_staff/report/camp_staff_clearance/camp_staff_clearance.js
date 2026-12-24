// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Camp Staff Clearance"] = {
	filters: [
		{
			fieldname: "session",
			label: __("Camp Week"),
			fieldtype: "Link",
			options: "Cmp Session",
		},
		{
			fieldname: "only_not_cleared",
			label: __("Only Who Is Not Cleared"),
			fieldtype: "Check",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		const text = default_formatter(value, row, column, data);
		const state = data?.states[column.fieldname];
		if (!state) return text;
		const color = { Done: "green", "Call the Camp": "red" }[state] || "orange";
		return `<span class="indicator-pill ${color}">${text}</span>`;
	},
};
