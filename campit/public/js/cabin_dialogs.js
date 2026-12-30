// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/*
 * Choose a Cabin, for the cabin board and for a registration, and Fill Rotation for the schedule of a camp week.
 * campit/cmp_camp/cabins.py decides who sleeps where, and says in words what it refuses.
 */

frappe.provide("campit");

campit.get_board = (session) =>
	frappe.xcall("campit.cmp_camp.cabins.get_board", { session }, "GET");

// How many of the beds of a cabin are taken, or the number of people where it has no limit.
campit.get_bed_count = ({ taken, capacity }) =>
	capacity ? __("{0} of {1}", [taken, capacity]) : String(taken);

/*
 * Move `people`, rows of the board, into `cabin` or out of theirs. The server gets the cabin in which this page shows
 * each of them, and refuses whoever somebody else has moved.
 */
campit.place_people = async function ({ session, people, cabin }) {
	people = people.filter((person) => (person.cabin || "") !== (cabin || ""));
	if (!people.length) return { placed: [], refused: [] };
	const registrations = Object.fromEntries(
		people.map((person) => [person.registration, person.cabin || null])
	);
	const { placed, refused } = await frappe.xcall("campit.cmp_camp.cabins.place", {
		session,
		registrations,
		cabin: cabin || null,
	});
	if (placed.length) {
		frappe.show_alert({
			message: cabin
				? __("Moved to {0}: {1}", [frappe.utils.escape_html(cabin), placed.length])
				: __("Taken out of their cabin: {0}", [placed.length]),
			indicator: "green",
		});
	}
	if (refused.length) {
		const names = Object.fromEntries(
			people.map((person) => [person.registration, person.name])
		);
		const lines = refused.map(({ registration, why }) => {
			const [name, reason] = [names[registration], why].map(frappe.utils.escape_html);
			return `<li><b>${name}</b><br>${reason}</li>`;
		});
		frappe.msgprint({
			title: __("Not Moved: {0}", [refused.length]),
			indicator: "orange",
			message: `<ul class="list-unstyled">${lines.join("")}</ul>`,
		});
	}
	return { placed, refused };
};

// `board` is what the cabin board shows already. `on_done` runs after each answer of the server.
campit.open_cabin_dialog = async function ({ session, registrations, board, on_done }) {
	board ||= await campit.get_board(session);
	const people = board.people.filter((person) => registrations.includes(person.registration));
	const names = people.map((person) => person.name).join(", ");
	const requests = people.filter((person) => person.roommate_request);
	const options = board.cabins
		.filter((cabin) => cabin.is_active)
		.map((cabin) => ({ value: cabin.name, label: get_cabin_label(cabin) }));
	const dialog = new frappe.ui.Dialog({
		title: __("Choose a {0}", [__(board.cabin_label)]),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${frappe.utils.escape_html(names)}</p>`,
			},
			{
				fieldname: "cabin",
				fieldtype: "Select",
				label: __(board.cabin_label),
				options: [{ value: "", label: __("None") }, ...options],
				default: people.length === 1 ? people[0].cabin : undefined,
				description: requests
					.map(({ name, roommate_request }) =>
						frappe.utils.escape_html(
							__("{0} would like to stay with: {1}", [name, roommate_request])
						)
					)
					.join("<br>"),
			},
		],
		primary_action_label: __("Save"),
		primary_action: async ({ cabin }) => {
			dialog.hide();
			on_done(await campit.place_people({ session, people, cabin }));
		},
	});
	dialog.show();
};

// Such as "Eagle: 10 of 12, Girls · Ages 8 to 10".
function get_cabin_label(cabin) {
	const about = [
		campit.get_bed_count(cabin),
		cabin.is_staff_housing ? __("Staff Housing") : cabin.who,
	];
	return `${cabin.name}: ${about.filter(Boolean).join(", ")}`;
}

/*
 * The cabins of a camp week take turns at its activities. The second dialog shows the lines before anything is saved.
 */
campit.open_rotation_dialog = async function (frm) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save the camp week first."));
		return;
	}
	const { cabins } = await campit.get_board(frm.doc.name);
	const offered = cabins.filter((cabin) => cabin.is_active && !cabin.is_staff_housing);
	if (!offered.length) {
		frappe.msgprint(__("Add your cabins first."));
		return;
	}
	const is_any_used = offered.some((cabin) => cabin.taken);
	const before = get_last_rotation(frm);
	const dialog = new frappe.ui.Dialog({
		title: __("Fill Rotation"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__(
					"The cabins take turns at the activities. At each time, every cabin goes on to its next activity, and the next day goes on where the last one stopped."
				)}</p>`,
			},
			{
				fieldname: "days",
				fieldtype: "MultiCheck",
				label: __("Days"),
				select_all: 1,
				sort_options: false,
				columns: 2,
				options: get_days(frm).map((day) => ({
					value: day,
					label: get_day_label(day),
					checked: true,
				})),
			},
			{
				fieldname: "blocks",
				fieldtype: "Table",
				label: __("Times"),
				in_place_edit: true,
				cannot_delete_all_rows: true,
				data: before.blocks,
				fields: [
					{
						fieldname: "start",
						fieldtype: "Camp Time",
						label: __("Start"),
						in_list_view: 1,
					},
					{
						fieldname: "end",
						fieldtype: "Camp Time",
						label: __("End"),
						in_list_view: 1,
					},
				],
			},
			{
				fieldname: "cabins",
				fieldtype: "MultiCheck",
				label: __("Cabins"),
				select_all: 1,
				sort_options: false,
				columns: 2,
				options: offered.map((cabin) => ({
					value: cabin.name,
					label: frappe.utils.escape_html(cabin.name),
					checked: !is_any_used || Boolean(cabin.taken),
				})),
			},
			{
				fieldname: "activities",
				fieldtype: "Small Text",
				label: __("Activities"),
				default: before.activities.join("\n"),
				description: __("One on each line, as many as there are cabins or more."),
			},
			{
				fieldname: "allow_sharing",
				fieldtype: "Check",
				label: __("Two cabins may be at one activity together"),
			},
		],
		primary_action_label: __("Show Result"),
		primary_action: async () => {
			const values = dialog.get_values(true);
			const rotation = {
				session: frm.doc.name,
				days: values.days || [],
				blocks: (values.blocks || [])
					.filter((row) => row.start && row.end)
					.map(({ start, end }) => ({ start, end })),
				cabins: values.cabins || [],
				activities: (values.activities || "")
					.split("\n")
					.map((line) => line.trim())
					.filter(Boolean),
				allow_sharing: Boolean(values.allow_sharing),
			};
			const lines = await fill(rotation, true);
			dialog.hide();
			show_result(frm, dialog, rotation, lines);
		},
	});
	dialog.show();
};

const fill = (rotation, preview) =>
	frappe.xcall("campit.cmp_camp.cabins.fill_rotation", { ...rotation, preview });

function show_result(frm, dialog, rotation, lines) {
	const { escape_html } = frappe.utils;
	const head = ["", ...rotation.cabins].map((name) => `<th>${escape_html(name)}</th>`);
	// The lines of one time follow each other, one for each cabin.
	const rows = [];
	for (let first = 0; first < lines.length; first += rotation.cabins.length) {
		const turn = lines.slice(first, first + rotation.cabins.length);
		const cells = turn.map((line) => `<td>${escape_html(line.description)}</td>`);
		rows.push(
			`<tr><th class="text-nowrap">${get_time_label(turn[0])}</th>${cells.join("")}</tr>`
		);
	}
	const result = new frappe.ui.Dialog({
		title: __("Fill Rotation"),
		size: "extra-large",
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__(
					"Nothing is saved yet. Save writes these lines into the schedule. It replaces what Fill Rotation wrote before for these cabins on these days, and keeps every line that you typed."
				)}</p>
				<div class="table-responsive"><table class="table table-bordered">
					<thead><tr>${head.join("")}</tr></thead><tbody>${rows.join("")}</tbody>
				</table></div>`,
			},
		],
		primary_action_label: __("Save"),
		primary_action: async () => {
			await fill(rotation, false);
			result.hide();
			frm.reload_doc();
		},
		secondary_action_label: __("Back"),
		secondary_action: () => {
			result.hide();
			dialog.show();
		},
	});
	result.show();
}

const get_day_label = (day) =>
	`${moment(day).format("dddd")}, ${frappe.datetime.str_to_user(day)}`;

// A time of day without seconds, with the picker of the browser. The fieldtype Time shows them on most sites.
frappe.ui.form.ControlCampTime = class extends frappe.ui.form.ControlData {
	static input_type = "time";
};

const get_time = (moment) => moment.split(" ")[1].slice(0, 5);

function get_time_label({ start, end }) {
	const times = [start, end].map(get_time);
	return `${get_day_label(start.split(" ")[0])}<br>${__("{0} to {1}", times)}`;
}

function get_days(frm) {
	const { start_date, end_date } = frm.doc;
	const length = frappe.datetime.get_day_diff(end_date, start_date) + 1;
	return Array.from({ length }, (_value, number) =>
		frappe.datetime.add_days(start_date, number)
	);
}

// What the last rotation of this camp week had, so that a second one starts from it.
function get_last_rotation(frm) {
	const rows = (frm.doc.schedule || []).filter((row) => row.is_rotation);
	const get_unique = (values) => [...new Set(values)];
	const blocks = get_unique(rows.map((row) => [row.start, row.end].map(get_time).join())).map(
		(block) => {
			const [start, end] = block.split(",");
			return { start, end };
		}
	);
	return {
		blocks: blocks.length ? blocks : [{ start: "10:00", end: "11:00" }],
		activities: get_unique(rows.map((row) => row.description)),
	};
}
