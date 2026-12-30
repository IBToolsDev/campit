// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/* The reports of the camp: names that read, and the next camp week or the last season chosen for them. */

frappe.provide("campit");

campit.choose_next_session = function (report) {
	if (report.get_filter_value("session")) return;
	frappe.db
		.get_list("Cmp Session", {
			filters: { end_date: [">=", frappe.datetime.get_today()] },
			order_by: "start_date asc, name asc",
			limit: 1,
		})
		.then(([next]) => next && report.set_filter_value("session", next.name));
};

campit.get_season_filter = () => ({
	fieldname: "season",
	label: __("Season"),
	fieldtype: "Select",
	options: [],
});

// The newest season with a camp week that is over, as campit/cmp_camp/seasons.py chooses it. Resolves to the seasons.
campit.choose_closing_season = async function (report) {
	const seasons = await frappe.xcall("campit.cmp_camp.seasons.get_seasons", {}, "GET");
	const filter = report.get_filter("season");
	filter.df.options = seasons.map(({ season, name }) => ({ value: season, label: name }));
	filter.set_options();
	// The address keeps the choice when someone loads the page again.
	const asked = frappe.utils.get_url_arg("season");
	const chosen =
		seasons.find(({ season }) => season === asked) ||
		seasons.find(({ has_past_week }) => has_past_week);
	await filter.set_value(chosen?.season || "");
	return seasons;
};

// What the report says when it has no row, in the place of Frappe's "Nothing to show". A link in it becomes a button.
campit.show_note_in_the_middle = function (report) {
	const note = report.$report_message;
	if (report.data?.length || !note.is(":visible")) return;
	note.hide();
	const link = note.find("a").detach();
	const actions = link
		.toArray()
		.map((a) => ({ label: a.textContent, href: a.href, variant: "subtle" }));
	const title = note.text().trim();
	report.toggle_message(true, frappe.ui.empty_state.html({ icon: "sheet", title, actions }));
	// Frappe opens such a link in a new tab.
	report.$message.find("a").removeAttr("target");
};

// A report about health has no print, PDF or export. This download keeps no file and is written down.
campit.add_health_download = function (report) {
	report.page.add_inner_button(__("Download"), () =>
		open_url_post(frappe.request.url, {
			cmd: "campit.cmp_health.reports.download_report",
			report: report.report_name,
			filters: report.get_filter_values(),
		})
	);
};

// A report row carries `_<fieldname>_link_title` (cmp_camp/reports.py). Hand it to the Link formatter,
// which then shows the title and keeps the link.
(function show_report_link_titles() {
	const formatters = frappe.form?.formatters;
	const format_link = formatters?.Link;
	if (!format_link) return;

	formatters.Link = function (value, docfield, options, doc) {
		const title = doc?.[`_${docfield?.fieldname}_link_title`];
		if (title)
			frappe.utils.add_link_title(docfield._options || docfield.options, value, title);
		return format_link(value, docfield, options, doc);
	};
})();
