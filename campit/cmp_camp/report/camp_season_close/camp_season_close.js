// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Camp Season Close"] = {
	filters: [campit.get_season_filter()],

	onload: campit.choose_closing_season,

	formatter(value, row, column, data, default_formatter) {
		const text = default_formatter(value, row, column, data);
		if (column.fieldname !== "action" || !data?.link) return text;
		return `<a href="${frappe.utils.escape_html(data.link)}">${text}</a>`;
	},

	after_refresh: campit.show_note_in_the_middle,
};
