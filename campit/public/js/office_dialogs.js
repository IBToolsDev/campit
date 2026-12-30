// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/*
 * The dialogs in which the office puts someone into a camp week: Register a Camper, Move to Camp Week and Add
 * Staff. The server says in words what the office passes. A reason passes it, and for staff a tick.
 * And Copy Season, for the list of camp weeks (campit/cmp_camp/copy_season.py).
 */

frappe.provide("campit");

campit.open_register_dialog = function ({ session, household }) {
	const order_key = frappe.utils.get_random(32);
	let chosen_household = household;
	// Asked of the household, because a child in two names only one of them on their own page.
	let members;
	const load_members = () => {
		members = undefined;
		if (!chosen_household) return;
		frappe.db.get_doc("Cmp Household", chosen_household).then((doc) => {
			members = doc.members.map((row) => row.member);
		});
	};
	const dialog = make_camp_week_dialog({
		title: __("Register a Camper"),
		session,
		fields: [
			{
				fieldname: "household",
				fieldtype: "Link",
				options: "Cmp Household",
				label: __("Household"),
				default: household,
				onchange: () => {
					// A link field reports a change again when it loses the focus.
					if (dialog.get_value("household") === chosen_household) return;
					chosen_household = dialog.get_value("household");
					dialog.set_value("attendee", "");
					load_members();
				},
			},
			{
				fieldname: "attendee",
				fieldtype: "Link",
				options: "Cmp Person",
				label: __("Camper"),
				reqd: 1,
				get_query: () => (members ? { filters: { name: ["in", members] } } : {}),
				description: __(
					"For a counselor or a volunteer, open the camp week and choose Add Staff."
				),
				onchange: () => dialog.show_exceptions(),
			},
		],
		action: __("Register"),
		submit: (values) =>
			frappe
				.xcall("campit.office.register_camper", { ...values, order_key })
				.then((name) => {
					dialog.hide();
					frappe.set_route("Form", "Cmp Registration", name);
				}),
	});
	load_members();
	dialog.show();
};

campit.open_move_dialog = function (frm) {
	const dialog = make_camp_week_dialog({
		title: __("Move to Another Camp Week"),
		registration: frm.doc.name,
		attendee: frm.doc.attendee,
		current: frm.doc.event,
		selection: frm.doc.selection,
		is_staff: frm.doc.is_staff,
		fields: [],
		action: __("Move"),
		submit: (values) =>
			frm.call("move", values).then(({ message }) => {
				dialog.hide();
				if (message) frappe.msgprint(frappe.utils.escape_html(message));
				frm.reload_doc();
			}),
	});
	dialog.show();
};

// One person and one position in several camp weeks. The camp weeks do not have to be open or published.
campit.open_staff_dialog = function ({ session }) {
	const order_key = frappe.utils.get_random(32);
	let asked;
	const dialog = new frappe.ui.Dialog({
		title: __("Add Staff"),
		fields: [
			{
				fieldname: "person",
				fieldtype: "Link",
				options: "Cmp Person",
				label: __("Person"),
				reqd: 1,
				onchange: () => show_warnings(),
			},
			{
				fieldname: "selection",
				fieldtype: "Select",
				label: __("Position"),
				reqd: 1,
				onchange: () => offer_weeks(),
			},
			{
				fieldname: "sessions",
				fieldtype: "MultiCheck",
				label: __("Camp Weeks"),
				reqd: 1,
				select_all: 1,
				sort_options: false,
				on_change: () => show_warnings(),
			},
			{ fieldname: "warnings", fieldtype: "HTML" },
			{ fieldname: "questions", fieldtype: "MultiCheck", hidden: 1 },
		],
		primary_action_label: __("Add Staff"),
		primary_action: add,
	});

	frappe.db.get_doc("Cmp Session", session).then((doc) => {
		const positions = doc.selections.filter((row) => row.is_staff).map((row) => row.selection);
		dialog.set_df_property("selection", "options", positions);
		dialog.set_value("selection", positions[0]);
	});
	dialog.show();

	// The camp weeks that have the position and are not over.
	function offer_weeks() {
		const position = dialog.get_value("selection");
		if (!position) return;
		frappe.db
			.get_list("Cmp Session", {
				filters: [
					["end_date", ">=", frappe.datetime.get_today()],
					["Cmp Session Selection", "selection", "=", position],
					["Cmp Session Selection", "is_staff", "=", 1],
				],
				fields: ["name", "title", "start_date", "end_date"],
				order_by: "start_date asc, title asc",
				limit: 0,
			})
			.then((weeks) => {
				const ticked = [session, ...(dialog.get_value("sessions") || [])];
				dialog.set_df_property(
					"sessions",
					"options",
					weeks.map(({ name, title, start_date, end_date }) => ({
						value: name,
						label: frappe.utils.escape_html(
							`${title}, ${format_days(start_date, end_date)}`
						),
						checked: ticked.includes(name),
					}))
				);
				show_warnings();
			});
	}

	function show_warnings() {
		const { person, selection, sessions } = get_values();
		const question = JSON.stringify([person, selection, sessions]);
		if (question === asked) return;
		asked = question;
		if (!person || !selection || !sessions.length) return show({});
		return frappe
			.xcall(
				"campit.cmp_camp.staff.get_staff_warnings",
				{ person, selection, sessions },
				"GET"
			)
			.then((warnings) => {
				// The user can have chosen something else by now.
				if (question === asked) show(warnings);
			});
	}

	function show({ refusals = [], needs, notes = [], questions = {} }) {
		const get_lines = (sentences, look) =>
			sentences.map((text) => `<p ${look}>${frappe.utils.escape_html(text)}</p>`);
		dialog.fields_dict.warnings.$wrapper.html(
			[
				...get_lines(refusals, 'class="text-danger"'),
				...get_lines(needs ? [needs] : [], 'class="text-muted"'),
				...get_lines(notes, 'style="color: var(--ink-amber-8)"'),
			].join("")
		);
		dialog.set_df_property("questions", "hidden", $.isEmptyObject(questions) ? 1 : 0);
		dialog.set_df_property(
			"questions",
			"options",
			Object.entries(questions).map(([value, sentence]) => ({
				value,
				label: frappe.utils.escape_html(sentence),
			}))
		);
	}

	function get_values() {
		const { person, selection, sessions = [] } = dialog.get_values(true);
		return { person, selection, sessions };
	}

	function add() {
		const { person, selection, sessions } = get_values();
		const confirmed = dialog.get_value("questions") || [];
		if (confirmed.length < dialog.fields_dict.questions.options.length) {
			frappe.msgprint(__("Read the lines above the button, and tick each box to go on."));
			return;
		}
		dialog.disable_primary_action();
		frappe
			.xcall("campit.cmp_camp.staff.add_staff", {
				person,
				selection,
				sessions,
				order_key,
				confirmed,
			})
			.then((names) => {
				dialog.hide();
				frappe.show_alert({
					message: __("Camp weeks added: {0}", [names.length]),
					indicator: "green",
				});
			})
			.catch(() => {
				dialog.enable_primary_action();
				// What the server asks can be new.
				asked = undefined;
				show_warnings();
			});
	}
};

// The camp weeks of a season once more, a year later. The server knows their new days and titles.
campit.open_copy_season_dialog = async function () {
	const { escape_html } = frappe.utils;
	const read = (method, args) => frappe.xcall(`campit.cmp_camp.${method}`, args, "GET");
	const [seasons, proposed] = await Promise.all([
		read("seasons.get_seasons"),
		read("copy_season.get_season_to_copy"),
	]);
	if (!proposed.sessions.length) {
		frappe.msgprint(__("There is no camp week to copy yet."));
		return;
	}

	let offer, asked;
	const dialog = new frappe.ui.Dialog({
		title: __("Copy Season"),
		fields: [
			{
				fieldname: "season",
				fieldtype: "Select",
				label: __("Season"),
				options: seasons.map(({ season, name }) => ({ value: season, label: name })),
				onchange: () => {
					const season = dialog.get_value("season");
					if (season !== offer.season) load({ season });
				},
			},
			{ fieldtype: "Column Break" },
			{
				fieldname: "first_day",
				fieldtype: "Date",
				label: __("First Day of the First Camp Week"),
				reqd: 1,
				onchange: () => {
					const first_day = dialog.get_value("first_day");
					if (first_day && first_day !== offer.first_day)
						load({ season: offer.season, first_day });
				},
			},
			{ fieldtype: "Section Break" },
			{
				fieldname: "sessions",
				fieldtype: "MultiCheck",
				label: __("Camp Weeks to Copy"),
				select_all: 1,
				sort_options: false,
			},
			{ fieldname: "copies", fieldtype: "HTML" },
			{ fieldname: "left_out", fieldtype: "HTML" },
			{
				fieldname: "note",
				fieldtype: "HTML",
				options: `<p>${
					frappe.boot.campit_paid
						? __(
								"Look at the prices, the ages and the texts of each camp week before you publish it."
						  )
						: __(
								"Look at the ages and the texts of each camp week before you publish it."
						  )
				}</p>`,
			},
		],
		primary_action_label: __("Copy Season"),
		primary_action: copy,
	});
	show(proposed);
	dialog.show();

	async function load(args) {
		asked = args;
		dialog.disable_primary_action();
		const answer = await read("copy_season.get_season_to_copy", args).catch(() => offer);
		// The user can have chosen something else by now.
		if (args === asked) show(answer);
	}

	function show(answer) {
		// Only what the user has unticked: a day that was past can be another one now.
		const past = offer?.sessions
			.filter(({ is_past }) => is_past)
			.map(({ session }) => session);
		const unticked =
			offer?.season === answer.season
				? dialog.fields_dict.sessions
						.get_unchecked_options()
						.filter((session) => !past.includes(session))
				: [];
		offer = answer;
		dialog.set_values({ season: offer.season, first_day: offer.first_day });
		dialog.set_df_property(
			"first_day",
			"description",
			__("A {0}. The other camp weeks move with it.", [
				moment(offer.first_day).format("dddd"),
			])
		);

		const [copied, open] = [true, false].map((has_copy) =>
			offer.sessions.filter(({ copy }) => Boolean(copy) === has_copy)
		);
		dialog.set_df_property("sessions", "hidden", open.length ? 0 : 1);
		dialog.set_df_property(
			"sessions",
			"options",
			open.map((week) => ({
				value: week.session,
				label: get_line(
					escape_html(week.new_title),
					week,
					week.is_past && __("Its first day is over, so there is no tick.")
				),
				checked: !week.is_past && !unticked.includes(week.session),
			}))
		);
		show_links(
			"copies",
			__("Copied Already"),
			copied.map((week) => ({ ...week, session: week.copy, title: week.new_title }))
		);
		show_links(
			"left_out",
			__("Not in This List"),
			offer.left_out,
			__("It was copied within one season. To make it again, open it and choose Duplicate.")
		);
		dialog.set_df_property("note", "hidden", open.length ? 0 : 1);
		dialog.get_primary_btn().toggle(Boolean(open.length));
		dialog.enable_primary_action();
	}

	function show_links(field, heading, weeks, note) {
		const lines = weeks.map((week) => {
			const link = frappe.utils.get_form_link("Cmp Session", week.session);
			const title = `<a href="${link}">${escape_html(week.title)}</a>`;
			return `<li class="mb-2">${get_line(title, week, note)}</li>`;
		});
		dialog.fields_dict[field].$wrapper.html(
			lines.length
				? `<p class="control-label">${heading}</p><ul class="list-unstyled">${lines.join(
						""
				  )}</ul>`
				: ""
		);
	}

	function get_line(title, { start_date, end_date }, note) {
		const days = [start_date, end_date].map(
			(day) => `${moment(day).format("ddd")}, ${frappe.datetime.str_to_user(day)}`
		);
		const dates = start_date === end_date ? days[0] : __("{0} to {1}", days);
		const lines = [dates, note].filter(Boolean).join("<br>");
		return `<span>${title}<br><span class="text-muted">${lines}</span></span>`;
	}

	async function copy() {
		const sessions = dialog.get_value("sessions");
		if (!sessions.length) {
			frappe.msgprint(__("Tick the camp weeks to copy."));
			return;
		}
		dialog.disable_primary_action();
		try {
			const names = await frappe.xcall("campit.cmp_camp.copy_season.copy_season", {
				season: offer.season,
				sessions,
				first_day: dialog.get_value("first_day"),
			});
			dialog.hide();
			frappe.show_alert({
				message: __("Camp weeks copied: {0}", [names.length]),
				indicator: "green",
			});
			frappe.set_route("List", "Cmp Session", { name: ["in", names] });
		} catch {
			dialog.enable_primary_action();
		}
	}
};

function format_days(start, end) {
	const days = [start, end].map((day) => frappe.datetime.str_to_user(day));
	return start === end ? days[0] : __("{0} to {1}", days);
}

// The fields that the other two dialogs have: the camp week, the selection, what is passed and the reason.
function make_camp_week_dialog(options) {
	const dialog = new frappe.ui.Dialog({
		title: options.title,
		fields: [
			...options.fields,
			{
				fieldname: "session",
				fieldtype: "Link",
				options: "Cmp Session",
				label: __("Camp Week"),
				reqd: 1,
				default: options.session,
				get_query: () => ({
					filters: {
						end_date: [">=", frappe.datetime.get_today()],
						name: ["!=", options.current || ""],
					},
				}),
				onchange: () => offer_selections(),
			},
			{
				fieldname: "selection",
				fieldtype: "Select",
				label: __("Selection"),
				onchange: () => dialog.show_exceptions(),
			},
			{ fieldname: "exceptions", fieldtype: "HTML" },
			{
				fieldname: "override_reason",
				fieldtype: "Small Text",
				label: __("Reason for an Exception"),
				hidden: 1,
			},
		],
		primary_action_label: options.action,
		primary_action: (values) => options.submit(values),
	});

	// A link field reports a change again when it loses the focus, and each redraw would empty what
	// is being typed as the reason. So the dialog asks only when an answer can differ.
	let offered, asked;

	function offer_selections() {
		const session = dialog.get_value("session");
		if (!session || session === offered) return;
		offered = session;
		frappe.db.get_doc("Cmp Session", session).then((doc) => {
			const names = doc.selections
				.filter((row) => !row.is_staff === !options.is_staff)
				.map((row) => row.selection);
			dialog.set_df_property("selection", "options", names);
			dialog.set_df_property("selection", "hidden", names.length ? 0 : 1);
			const kept = names.includes(options.selection) ? options.selection : names[0];
			dialog.set_value("selection", kept || "").then(() => dialog.show_exceptions());
		});
	}

	dialog.show_exceptions = function () {
		const session = dialog.get_value("session");
		const attendee = options.attendee || dialog.get_value("attendee");
		const selection = dialog.get_value("selection");
		const question = JSON.stringify([session, attendee, selection]);
		if (question === asked) return;
		asked = question;
		if (!session || !attendee) return show({ passes: [] });
		return frappe
			.xcall(
				"campit.office.get_exceptions",
				{
					session,
					attendee,
					selection,
					registration: options.registration,
				},
				"GET"
			)
			.then(show);
	};

	function show({ refusal, passes, is_reason_required }) {
		const sentences = refusal ? [refusal] : passes;
		const color = refusal ? "danger" : "warning";
		dialog.fields_dict.exceptions.$wrapper.html(
			sentences
				.map((text) => `<p class="text-${color}">${frappe.utils.escape_html(text)}</p>`)
				.join("")
		);
		dialog.set_df_property("override_reason", "hidden", passes?.length ? 0 : 1);
		dialog.set_df_property("override_reason", "reqd", is_reason_required ? 1 : 0);
		if (!passes?.length) dialog.set_value("override_reason", "");
	}

	offer_selections();
	return dialog;
}
