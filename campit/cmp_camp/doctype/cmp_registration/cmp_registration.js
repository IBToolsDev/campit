// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Registration", {
	setup(frm) {
		frm.set_query("group_reservation", () => ({ filters: { event: frm.doc.event || "" } }));
	},
	refresh(frm) {
		// A session shares this table and shows there how many of an extra it has. Here one takes some.
		const grid = frm.fields_dict.items.grid;
		grid.update_docfield_property("my_quantity", "in_list_view", 1);
		["quantity_needed", "is_limited", "description"].forEach((field) =>
			grid.update_docfield_property(field, "hidden", 1)
		);
		grid.update_docfield_property("price", "hidden", frappe.boot.campit_paid ? 0 : 1);
		grid.update_docfield_property("price", "read_only", 1);
		grid.reset_grid();
		offer_selections(frm);
		if (frm.is_new()) return;
		show_items(frm);
		if (frm.perm[0].write) add_office_buttons(frm);
		show_family_mail(frm);
	},
	event: offer_selections,
});

// Only the buttons that fit the status. Each one calls a method of the registration.
function add_office_buttons(frm) {
	const { status, hold_expires_on } = frm.doc;
	const call = (method, args) => frm.call(method, args).then(() => frm.reload_doc());

	if (status === "Pending" && !hold_expires_on) {
		frm.add_custom_button(__("Approve"), () => call("approve")).addClass("btn-primary");
		frm.add_custom_button(__("Decline"), () =>
			frappe.prompt(
				{
					fieldname: "reason",
					fieldtype: "Small Text",
					label: __("Note for the Office"),
					description: __("The family does not see it."),
				},
				(values) => call("decline", values),
				__("Decline Registration"),
				__("Decline")
			)
		);
	}
	if (status === "Cancelled") {
		frm.add_custom_button(__("Reinstate"), () => call("reinstate"));
		return;
	}
	if (status !== "Waitlisted" && frappe.user_roles.includes("Camp Manager")) {
		frm.add_custom_button(__("Choose a Cabin"), () =>
			campit.open_cabin_dialog({
				session: frm.doc.event,
				registrations: [frm.doc.name],
				on_done: () => frm.reload_doc(),
			})
		);
	}
	frm.add_custom_button(__("Move to Another Camp Week"), () => campit.open_move_dialog(frm));
	frm.add_custom_button(__("Cancel Registration"), () =>
		frappe.prompt(
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
			(values) => call("cancel", values),
			__("Cancel Registration"),
			__("Cancel Registration")
		)
	);
}
// What the family hears about this registration, and whom the office has to call instead.
function show_family_mail(frm) {
	const problems = frm.doc.__onload?.email_problems || [];
	frm.set_intro(problems.map(frappe.utils.escape_html).join("<br>"), "orange");
	if (frm.doc.status === "Cancelled" || !frm.perm[0].write) return;
	frm.add_custom_button(__("Send Confirmation Again"), () =>
		frm.call({ method: "send_confirmation", doc: frm.doc, freeze: true }).then(({ message }) =>
			frappe.show_alert({
				message: __("Sent to {0}", [message.map(frappe.utils.escape_html).join(", ")]),
				indicator: "green",
			})
		)
	);
}

function offer_selections(frm) {
	// Camp Finance reads registrations, but no camp weeks.
	if (!frm.doc.event || !frappe.model.can_read("Cmp Session")) return;
	frappe.db.get_doc("Cmp Session", frm.doc.event).then((session) => {
		// An Autocomplete field reads its options only once, when the form is made.
		const offered = session.selections.filter((row) => !row.is_staff === !frm.doc.is_staff);
		frm.fields_dict.selection.set_data(offered.map((row) => row.selection));
	});
}

// What the camper needs before camp, and what the office has on paper.
function show_items(frm) {
	const { items = [], needs_account } = frm.doc.__onload || {};
	const { escape_html, get_form_link } = frappe.utils;
	const colors = { Done: "green", "Needs Correction": "red", "Call the Camp": "red" };
	// A staff check, of which only a Camp Manager reads here.
	const texts = { "Call the Camp": __("Not Cleared"), Waiting: __("Waiting") };
	const rows = items.map((item) => {
		const label = escape_html(item.label);
		const link = `<u>${get_form_link("Cmp Form Response", item.response, true, label)}</u>`;
		const note = escape_html(item.note || "");
		const is_due = item.state !== "Done" && item.due_on;
		const due = is_due ? frappe.datetime.str_to_user(item.due_on) : "";
		const color = colors[item.state] || "orange";
		const state = texts[item.state] || __(item.state);
		return `<tr>
			<td>${item.response ? link : label}<div class="text-muted">${note}</div></td>
			<td class="text-nowrap"><span class="indicator-pill ${color}">${state}</span></td>
			<td class="text-nowrap">${due}</td>
			<td class="paper text-nowrap"></td>
		</tr>`;
	});
	const head = [__("Item"), __("State"), __("Due On"), ""].map((title) => `<th>${title}</th>`);
	const wrapper = frm.fields_dict.before_camp.$wrapper.html(
		`<div class="table-responsive"><table class="table table-bordered">
			<thead><tr>${head.join("")}</tr></thead><tbody>${rows.join("")}</tbody>
		</table></div>`
	);
	items.forEach((item, index) => {
		// Record Payment is the way for a deposit.
		if (item.state !== "Done" && item.kind !== "Deposit")
			add_paper(frm, item, wrapper.find("td.paper").eq(index));
	});
	if (needs_account) {
		const person = get_form_link(
			"Cmp Person",
			frm.doc.attendee,
			true,
			escape_html(frm.doc.attendee_name)
		);
		const advice = __("No account: link one, or use Received on Paper.");
		$("<p>").html(`<u>${person}</u>: ${advice}`).appendTo(wrapper);
	}
}

function add_paper(frm, item, cell) {
	if (item.kind === "Check") {
		$("<button>")
			.addClass("btn btn-default btn-xs")
			.text(__("Staff Checks"))
			.on("click", () =>
				frappe.set_route("List", "Cmp Background Check", { person: frm.doc.attendee })
			)
			.appendTo(cell);
		return;
	}
	if (item.kind === "Health Form") {
		cell.addClass("text-muted").text(__("The nurse adds a form on paper."));
		return;
	}
	const is_form = item.kind === "Form";
	const fields = [
		{
			fieldname: "received_on",
			fieldtype: "Date",
			label: __("Received On"),
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
	];
	if (is_form) {
		fields.push({
			fieldname: "scan",
			fieldtype: "Attach",
			label: __("Scan or Photo"),
			description: __("Only the camp sees it."),
		});
	}
	const method = is_form
		? "campit.cmp_camp.required_forms.receive_on_paper"
		: "campit.cmp_camp.pickup.receive_on_paper";
	const about = is_form
		? { form: item.form, registration: frm.doc.name }
		: { household: frm.doc.household };
	const receive = (values) =>
		frappe
			.call({ method, args: { ...about, ...values }, freeze: true })
			.then(() => frm.reload_doc());
	$("<button>")
		.addClass("btn btn-default btn-xs")
		.text(__("Received on Paper"))
		.on("click", () => frappe.prompt(fields, receive, item.label, __("Save")))
		.appendTo(cell);
}
