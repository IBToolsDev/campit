// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/*
 * The two dialogs in which the office puts a camper into a camp week: Register a Camper, and Move to Camp Week.
 * The server says in words what the office passes, and a reason passes it.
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

// The fields that both dialogs have: the camp week, the selection, what is passed and the reason.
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
			const names = doc.selections.map((row) => row.selection);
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
