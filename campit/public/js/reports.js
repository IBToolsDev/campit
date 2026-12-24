// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/* The reports of the camp: names that read, and the next camp week chosen for them. */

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
