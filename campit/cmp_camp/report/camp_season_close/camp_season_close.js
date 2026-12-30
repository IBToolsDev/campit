// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.query_reports["Camp Season Close"] = {
	filters: [campit.get_season_filter()],

	async onload(report) {
		this.seasons = await campit.choose_closing_season(report);
	},

	formatter(value, row, column, data, default_formatter) {
		const text = default_formatter(value, row, column, data);
		// On a phone, What to Do is out of sight until someone moves the table.
		const has_link =
			column.fieldname === "action" || (column.fieldname === "detail" && frappe.is_mobile());
		if (!has_link || !data?.link) return text;
		return `<a class="text-underline" href="${frappe.utils.escape_html(
			data.link
		)}">${text}</a>`;
	},

	after_refresh(report) {
		campit.show_note_in_the_middle(report);
		const label = __("Write the Thank You");
		const chosen = report.get_filter_value("season");
		const season = this.seasons?.find((row) => row.season === chosen);
		report.page.remove_inner_button(label);
		if (!season || season.has_week_to_come) return;
		report.page.add_inner_button(label, () =>
			frappe
				.xcall(
					"campit.cmp_camp.season_close.write_thank_you",
					{ season: chosen },
					"POST",
					{ freeze: true }
				)
				.then((message) => frappe.set_route("Form", "Cmp Message", message))
		);
	},
};
