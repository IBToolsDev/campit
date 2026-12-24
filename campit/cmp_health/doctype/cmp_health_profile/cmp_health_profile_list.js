// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.listview_settings["Cmp Health Profile"] = {
	hide_name_column: true,
	add_fields: ["review_status"],
	// Without this a Yes is green, as if all were well.
	formatters: { needs_epinephrine: (value) => __(value) },
	get_indicator({ review_status }) {
		const colors = { Reviewed: "green", "Needs Follow-Up": "red", "Not Reviewed": "orange" };
		return [__(review_status), colors[review_status], `review_status,=,${review_status}`];
	},
};
