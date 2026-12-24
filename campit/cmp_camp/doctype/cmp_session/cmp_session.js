// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

const PRESET_TABLES = { selections: "selection", items: "item" };

frappe.ui.form.on("Cmp Session", {
	onload(frm) {
		// A duplicate has its type and rows already.
		if (frm.is_new() && !frm.doc.session_type) add_preset_rows(frm);
		frm.first_day = frm.doc.start_date;
	},
	refresh(frm) {
		// A grid column does not read the depends_on of its field, and the grid keeps its columns.
		["selections", "items"].forEach((table) => {
			const grid = frm.fields_dict[table].grid;
			grid.update_docfield_property("price", "hidden", frappe.boot.campit_paid ? 0 : 1);
			grid.reset_grid();
		});
		if (!frm.is_new() && frappe.model.can_create("Cmp Registration")) {
			frm.add_custom_button(__("Register a Camper"), () =>
				campit.open_register_dialog({ session: frm.doc.name })
			);
			const is_over = frm.doc.end_date < frappe.datetime.get_today();
			if (!is_over && frm.doc.selections.some((row) => row.is_staff)) {
				frm.add_custom_button(__("Add Staff"), () =>
					campit.open_staff_dialog({ session: frm.doc.name })
				);
			}
		}
		if (!frm.is_new() && frappe.user_roles.includes("Camp Manager")) {
			frm.add_custom_button(__("Cabin Board"), () =>
				frappe.set_route("camp-cabin-board", frm.doc.name)
			);
			frm.fields_dict.schedule.grid.add_custom_button(__("Fill Rotation"), () =>
				campit.open_rotation_dialog(frm)
			);
		}
		campit.add_print_buttons(frm);
	},
	session_type(frm) {
		if (frm.is_new() && frm.doc.session_type) add_preset_rows(frm);
	},
	start_date(frm) {
		if (frm.is_new() && frm.doc.start_date) move_schedule(frm);
	},
});

// A duplicate has the schedule of the first camp week, on its days.
function move_schedule(frm) {
	const { first_day, doc } = frm;
	frm.first_day = doc.start_date;
	const days = first_day ? frappe.datetime.get_day_diff(doc.start_date, first_day) : 0;
	const rows = (doc.schedule || []).filter((row) => row.start);
	if (!days || !rows.length) return;

	const move = (value) => {
		const [day, time] = value.split(" ");
		return `${frappe.datetime.add_days(day, days)} ${time}`;
	};
	for (const row of rows) {
		row.start = move(row.start);
		if (row.end) row.end = move(row.end);
	}
	frm.refresh_field("schedule");
	frappe.show_alert(__("The schedule is on the new days now."));
}

// The names in the tables, to tell the rows of a preset from rows that a person wrote.
function get_row_names(frm) {
	return JSON.stringify(
		Object.entries(PRESET_TABLES).map(([table, field]) =>
			(frm.doc[table] || []).map((row) => row[field])
		)
	);
}

function add_preset_rows(frm) {
	const names = get_row_names(frm);
	if (names !== "[[],[]]" && names !== frm.preset_names) return;

	frappe.call({
		method: "campit.cmp_camp.doctype.cmp_session.cmp_session.get_new_session_defaults",
		type: "GET",
		args: { session_type: frm.doc.session_type },
		callback: ({ message }) => {
			if (!frm.doc.session_type && message.session_type) {
				// The change of the type brings its rows.
				frm.set_value("session_type", message.session_type);
				return;
			}
			Object.keys(PRESET_TABLES).forEach((table) => {
				frm.clear_table(table);
				message[table].forEach((row) => frm.add_child(table, row));
				frm.refresh_field(table);
			});
			frm.preset_names = get_row_names(frm);
		},
	});
}
