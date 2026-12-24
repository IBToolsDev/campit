// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Camp Returning Campers"] = {
	filters: [
		campit.get_season_filter(),
		{
			fieldname: "by",
			label: __("By"),
			fieldtype: "Select",
			options: [
				{ value: "Camp Week", label: __("Camp Week") },
				{ value: "Grade", label: __("Grade") },
			],
			default: "Camp Week",
		},
	],

	onload: campit.choose_closing_season,

	formatter(value, row, column, data, default_formatter) {
		const text = default_formatter(value, row, column, data);
		return data?.is_total ? `<b>${text}</b>` : text;
	},
};
