// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// No dragging: it moves a camp week that families registered for, and Frappe saves a last day one too late.
frappe.views.calendar["Cmp Session"] = {
	field_map: {
		start: "start_date",
		end: "end_date",
		id: "name",
		title: "title",
		editable: "no_drag",
	},
	options: { editable: false },
	get_events_method: "frappe.desk.calendar.get_events",
};
