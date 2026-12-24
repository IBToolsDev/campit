// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Campit sends these by itself (campit/cmp_camp/email_templates.py), and they use placeholders that a message
// does not have.
const OWN_TEMPLATES = [
	"Camp Registration Confirmed",
	"Camp Waitlisted",
	"Camp Promoted",
	"Camp Registration Changed",
	"Camp Staff Placed",
	"Camp Group Join Link",
	"Camp Inquiry Received",
	"Camp Health Follow-Up",
	"Camp Check Expiring",
	"Camp Reference Request",
	"Camp Staff Welcome",
	"Camp Forms Reminder",
	"Camp Balance Due",
	"Camp Payment Receipt",
	"Camp Aid Awarded",
	"Camp Season Thank You",
];
const RETURNING = "Returning Families";
// Its first words, with the link to Register Again.
const INVITATION = "Camp Season Invitation";
const NEWS = "Camp Updates";
const OFFER = "Camp Promotions";
// The audiences that each field names one for, first the one that the + on a record means.
const AUDIENCES = {
	cabin: ["Cabin"],
	event: ["Session", "Staff of a Session", "Missing Forms"],
	group_reservation: ["Group Reservation"],
	household: ["One Household", "Unpaid Balance"],
};

frappe.ui.form.on("Cmp Message", {
	setup(frm) {
		frm.set_query("email_template", () => ({
			filters: { name: ["not in", OWN_TEMPLATES] },
		}));
	},

	onload(frm) {
		// The + on a household or a group fills in only that field.
		const field = Object.keys(AUDIENCES).find((fieldname) => frm.doc[fieldname]);
		if (frm.is_new() && field && !AUDIENCES[field].includes(frm.doc.send_to)) {
			frm.set_value("send_to", AUDIENCES[field][0]);
		}
	},

	refresh(frm) {
		frm.set_query("cabin", () => ({ filters: { is_active: 1 } }));
		// Locking the form takes this right off it.
		const can_send = Boolean(frm.perm[0].write);
		// What comes back when another Send To is chosen. The form of the next message is the same `frm`.
		frm.purpose_before = frm.doc.send_to === RETURNING ? NEWS : null;
		show_status(frm);
		if (frm.is_new()) {
			ask_for_save(frm);
			return;
		}
		if (frm.doc.status === "Draft" && can_send) {
			frm.add_custom_button(__("Send Test to Me"), () => send_test(frm));
			frm.add_custom_button(__("Send"), () => send(frm)).addClass("btn-primary");
		}
		if (frm.doc.status === "Scheduled" && can_send) {
			frm.add_custom_button(__("Back to Draft"), () =>
				frm.call("back_to_draft").then(() => frm.reload_doc())
			);
		}
		show_who_gets_it(frm, can_send);
	},

	email_template(frm) {
		if (!frm.doc.email_template) return;
		frappe.db.get_doc("Email Template", frm.doc.email_template).then((template) => {
			frm.set_value("subject", template.subject);
			frm.set_value(
				"message",
				template.use_html ? template.response_html : template.response
			);
		});
	},

	channel: ask_for_save,
	purpose: ask_for_save,
	send_to(frm) {
		// An invitation is an offer. The server says so too.
		if (frm.doc.send_to === RETURNING) {
			frm.purpose_before = frm.doc.purpose;
			frm.set_value("purpose", OFFER);
			const is_blank = !frm.doc.subject && !strip_html(frm.doc.message || "").trim();
			if (is_blank && frm.doc.channel === "Email")
				frm.set_value("email_template", INVITATION);
		} else if (frm.purpose_before) {
			frm.set_value("purpose", frm.purpose_before);
			frm.purpose_before = null;
		}
		ask_for_save(frm);
	},
	event: ask_for_save,
	cabin: ask_for_save,
	group_reservation: ask_for_save,
	household: ask_for_save,
	include_household: ask_for_save,
	household_roles: ask_for_save,
});

function show_status(frm) {
	const { status, send_after } = frm.doc;
	if (status === "Scheduled") {
		const time = frappe.datetime.str_to_user(send_after);
		frm.set_intro(__("This message goes out by itself on {0}.", [time]), "blue");
	} else if (status === "Sending") {
		frm.set_intro(__("This message is on its way."), "blue");
	} else if (status === "Sent") {
		frm.set_intro(__("This message was sent, so nobody can change it."), "green");
	}
	if (status !== "Draft") {
		// Not disable_form: the fields would stay locked after Back to Draft.
		frm.set_read_only();
		frm.disable_save();
	}
}

function ask_for_save(frm) {
	if (frm.doc.status !== "Draft") return;
	const note = __("Save the message to see who gets it.");
	frm.get_field("who_gets_it").$wrapper.html(`<p class="text-muted">${note}</p>`);
}

function get_summary(frm) {
	return frappe
		.call({
			method: "campit.cmp_camp.doctype.cmp_message.cmp_message.get_summary",
			type: "GET",
			args: { message: frm.doc.name },
		})
		.then(({ message }) => message);
}

function show_who_gets_it(frm, can_send) {
	const name = frm.doc.name;
	get_summary(frm).then((summary) => {
		// The user can be on another message by now.
		if (frm.doc.name !== name || frm.is_dirty()) return;
		frm.get_field("who_gets_it").$wrapper.html(get_summary_html(frm, summary));
		const problem = summary.problem || summary.too_early;
		if (problem && frm.doc.status !== "Sent") frm.set_intro(problem, "orange");
		if (frm.doc.status === "Sent" && summary.count && can_send) {
			frm.add_custom_button(__("Send to the Others"), () => send(frm));
		}
	});
}

function count_people(count) {
	return count === 1 ? __("1 person") : __("{0} people", [count]);
}

function get_names(people, count) {
	const names = people.map(({ doctype, name, label }) =>
		frappe.utils.get_form_link(doctype, name, true, frappe.utils.escape_html(label))
	);
	if (count > people.length) names.push(__("and {0} more", [count - people.length]));
	return names.join(", ");
}

function get_summary_html(frm, { audience, count, people, got_it, left_out }) {
	const is_sent = frm.doc.status === "Sent";
	const parts = [];
	if (audience) parts.push(get_part(audience, get_audience_help(frm)));
	if (got_it) parts.push(get_part(__("Got it: {0}", [count_people(got_it)])));
	if (count || !is_sent) {
		const who = count_people(count);
		const title = is_sent ? __("No copy yet: {0}", [who]) : __("Gets it: {0}", [who]);
		parts.push(get_part(title, get_names(people, count)));
	}
	const missed = left_out.reduce((sum, group) => sum + group.count, 0);
	if (missed) {
		const lines = left_out.map((group) => {
			const reason = frappe.utils.escape_html(group.reason);
			return `${reason}: ${get_names(group.people, group.count)}`;
		});
		parts.push(get_part(__("Left out: {0}", [count_people(missed)]), lines.join("<br>")));
	}
	const label = `<div class="control-label">${__("Who Gets It")}</div>`;
	return `<div class="pb-4">${label}${parts.join("")}</div>`;
}

function get_audience_help(frm) {
	if (frm.doc.send_to !== RETURNING) return "";
	return frm.doc.channel === "Text Message"
		? __("Families who were here last season, and who said yes to Camp Promotions by text.")
		: __("Families who were here last season, unless they said no.");
}

function get_part(title, text = "") {
	return `<div class="mt-2 text-medium">${title}</div><div class="small">${text}</div>`;
}

function send(frm) {
	const saved = frm.is_dirty() ? frm.save() : Promise.resolve();
	saved
		.then(() => get_summary(frm))
		.then(({ count, problem, too_early }) => {
			if (problem || (!count && !is_for_later(frm))) {
				frappe.msgprint(problem || __("Nobody gets this message. Look at Who Gets It."));
				return;
			}
			const send_now = () => frm.call("send").then(() => frm.reload_doc());
			const ask_again = () =>
				frappe.confirm(
					`${too_early} ${__("Do you want to send this message now?")}`,
					send_now,
					null,
					__("Send Anyway")
				);
			frappe.confirm(get_question(frm, count), too_early ? ask_again : send_now);
		});
}

function is_for_later(frm) {
	const { send_after, status } = frm.doc;
	return status === "Draft" && send_after && send_after > frappe.datetime.now_datetime();
}

function get_question(frm, count) {
	const people = count_people(count);
	if (is_for_later(frm)) {
		const time = frappe.datetime.str_to_user(frm.doc.send_after);
		return __("Send this message on {0}? Today it goes to {1}.", [time, people]);
	}
	return frm.doc.channel === "Text Message"
		? __("Text this to {0} now?", [people])
		: __("Email this to {0} now?", [people]);
}

function send_test(frm) {
	const saved = frm.is_dirty() ? frm.save() : Promise.resolve();
	saved
		.then(() => frm.call({ method: "send_test", doc: frm.doc, freeze: true }))
		.then(({ message }) =>
			frappe.show_alert({
				message: __("Sent to {0}", [frappe.utils.escape_html(message)]),
				indicator: "green",
			})
		);
}
