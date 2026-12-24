// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Form Response", {
	refresh(frm) {
		offer_status(frm);
		if (frm.is_new()) return;
		add_correction_button(frm);
		add_reservation_button(frm);
		show_warnings(frm);
		show_referees(frm);
		if (frm.doc.kind === "Reference" && frm.doc.status === "Requested")
			frm.add_custom_button(__("Ask Again"), () => ask_again(frm, frm.doc));
		frm.add_custom_button(__("Delete for Good"), () => delete_response(frm), __("Actions"));
	},
});

// Campit alone sets and ends Requested.
function offer_status(frm) {
	const options = frappe.meta.get_docfield("Cmp Form Response", "status").options.split("\n");
	const is_requested = frm.doc.status === "Requested";
	frm.set_df_property(
		"status",
		"options",
		options.filter((option) => (option === "Requested") === is_requested)
	);
}

// What a Camp Manager has to know before they hire this person. Nobody else gets it from the server.
function show_warnings(frm) {
	const { restrictions = [], people = [] } = frm.doc.__onload?.warnings || {};
	const lines = restrictions.map(
		(name) =>
			`${__("A pickup restriction names this person.")} ${frappe.utils.get_form_link(
				"Cmp Pickup Restriction",
				name,
				true,
				__("Open it")
			)}`
	);
	for (const person of people) {
		const link = frappe.utils.get_form_link(
			"Cmp Person",
			person.person,
			true,
			frappe.utils.escape_html(person.full_name)
		);
		const is_applicant = person.person === frm.doc.person;
		if (person.is_not_cleared)
			lines.push(
				is_applicant
					? __("{0} has a staff check that is Not Cleared.", [link])
					: __("Someone with this name has a staff check that is Not Cleared: {0}.", [
							link,
					  ])
			);
		if (person.is_not_hired)
			lines.push(
				is_applicant
					? __("{0} applied before and was Not Hired.", [link])
					: __("Someone with this name applied and was Not Hired: {0}.", [link])
			);
	}
	frm.set_intro(lines.join("<br>"), "red");
}

function show_referees(frm) {
	const referees = frm.doc.__onload?.referees || [];
	if (!referees.length) return;
	const $rows = $('<div class="campit-referees">');
	for (const referee of referees) {
		const [text, color] = get_referee_state(referee);
		const $row = $(
			'<div class="flex align-center" style="gap: 12px; padding: 6px 0;">'
		).appendTo($rows);
		$('<div style="flex: 1; min-width: 0;">')
			.append(
				frappe.utils.get_form_link(
					"Cmp Form Response",
					referee.name,
					true,
					frappe.utils.escape_html(referee.full_name)
				),
				$('<div class="text-muted small">').text(referee.relationship)
			)
			.appendTo($row);
		$(`<span class="indicator-pill ${color}">`).text(text).appendTo($row);
		if (referee.status === "Requested" && frm.doc.stage !== "Withdrawn")
			$('<button class="btn btn-xs btn-default">')
				.text(__("Ask Again"))
				.on("click", () => ask_again(frm, referee))
				.appendTo($row);
	}
	frm.dashboard.add_section($rows, __("Referees"));
	frm.dashboard.show();
}

function get_referee_state(referee) {
	if (referee.status !== "Requested") return [__("Answered"), "green"];
	if (!referee.requested_on) return [__("Got no email"), "red"];
	const day = frappe.datetime.str_to_user(referee.requested_on, false, true);
	return [__("Waiting since {0}", [day]), "orange"];
}

// A new email with a new link. The link in the earlier one ends.
function ask_again(frm, referee) {
	frappe.prompt(
		{
			fieldname: "email",
			fieldtype: "Data",
			options: "Email",
			label: __("Email of the Referee"),
			default: referee.email,
			description: __("The link in the earlier email stops working."),
			reqd: 1,
		},
		({ email }) =>
			frappe
				.call({
					method: "campit.references.ask_again",
					args: { reference: referee.name, email },
					freeze: true,
				})
				.then(() => {
					frappe.show_alert({
						message: __("The email is on its way."),
						indicator: "green",
					});
					frm.reload_doc();
				}),
		__("Ask {0} Again", [referee.full_name]),
		__("Send")
	);
}

// Send the form back to the family, with a note that they read in the camp app.
function add_correction_button(frm) {
	if (!frm.doc.subject || frm.doc.status === "Needs Correction") return;
	frm.add_custom_button(__("Needs Correction"), () =>
		frappe.prompt(
			{
				fieldname: "note",
				fieldtype: "Small Text",
				label: __("What to Correct"),
				description: __(
					"The family reads this in the camp app and fills in the form again."
				),
				reqd: 1,
			},
			({ note }) =>
				frappe
					.call({
						method: "campit.cmp_camp.required_forms.mark_for_correction",
						args: { response: frm.doc.name, note },
						freeze: true,
					})
					.then(() => frm.reload_doc()),
			__("Needs Correction"),
			__("Send Back")
		)
	);
}

// What a church or another group asked for at /camp/inquire (campit/inquiries.py).
function add_reservation_button(frm) {
	const get_answer = (question) =>
		(frm.doc.answers || []).find((row) => row.question === question)?.answer;
	if (frm.doc.group_reservation || !get_answer("organization")) return;

	frm.add_custom_button(__("Make Reservation"), () =>
		frappe.prompt(
			[
				{
					fieldname: "event",
					fieldtype: "Link",
					label: __("Session"),
					options: "Cmp Session",
					reqd: 1,
					default: frm.doc.event,
					get_query: () => ({
						filters: { start_date: [">=", frappe.datetime.get_today()] },
					}),
				},
				{
					fieldname: "spots_held",
					fieldtype: "Int",
					label: __("Places Held"),
					non_negative: 1,
					default: cint(get_answer("group_size")),
					description: __("None are held before you set the reservation to Open."),
				},
			],
			(values) =>
				frm
					.call({
						method: "make_reservation",
						doc: frm.doc,
						args: values,
						freeze: true,
					})
					.then(({ message }) =>
						frappe.set_route("Form", "Cmp Group Reservation", message)
					),
			__("Make Reservation"),
			__("Make")
		)
	);
}

// For an old form that the camp need not show any more. Nobody has Delete in the menu, which would keep a copy.
function delete_response(frm) {
	const texts = {
		Application: __(
			"The answers, the files, your comments and the references are deleted for good. Someone who was Hired with this application loses the pages for staff."
		),
		Reference: __("What this referee wrote is deleted for good."),
	};
	frappe.warn(
		__("Delete this form of {0}?", [
			frappe.utils.escape_html(frm.doc.full_name || frm.doc.name),
		]),
		texts[frm.doc.kind] ||
			__(
				"The answers, the signature and the files are deleted for good. When the camp week is still to come, Campit asks the family for the form again."
			),
		() =>
			frappe
				.call({
					method: "campit.cmp_camp.required_forms.delete_response",
					args: { response: frm.doc.name },
					freeze: true,
				})
				.then(() => frappe.set_route("List", "Cmp Form Response")),
		__("Delete")
	);
}
