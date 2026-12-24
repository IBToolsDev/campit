// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/*
 * Money on the forms of the office: what an account owes, Record Payment, Offer It Freely, the changes that
 * Camp Finance makes to a registration, and refunds. A free camp shows none of it.
 */

frappe.provide("campit");

campit.add_money_button = (frm, label, action) =>
	frm.add_custom_button(label, action, __("Money"));

// Calls a method of the document. The freeze keeps a second tap from doing it twice.
campit.call_money_method = (frm, method, args) =>
	frm.call({ method, args, doc: frm.doc, freeze: true }).then((response) => {
		frm.reload_doc();
		return response.message;
	});

// What the account owes in one line, and Record Payment for who may make one.
campit.show_account = function (frm) {
	const account = frm.doc.__onload?.account;
	if (!frappe.boot.campit_paid || !account) return;

	const { doctype, name, balance, credit } = account;
	let text = __("Nothing to pay");
	if (balance) text = __("Still to pay: {0}", [format_currency(balance)]);
	else if (credit) text = __("Credit: {0}", [format_currency(credit)]);
	const link =
		doctype === "Cmp Household"
			? `/desk/query-report/Camp%20Household%20Account?household=${encodeURIComponent(name)}`
			: `/printview?doctype=Cmp%20Organization&name=${encodeURIComponent(name)}` +
			  "&format=Camp%20Organization%20Statement";
	const whose =
		doctype === "Cmp Household" ? __("Household account") : __("Account of the group");
	frm.dashboard.add_comment(
		`${whose}. <b>${text}</b> · <a href="${link}" target="_blank">${__("Statement")}</a>`,
		balance ? "orange" : "blue",
		true
	);

	if (!frappe.model.can_create("Cmp Payment")) return;
	campit.add_money_button(frm, __("Record Payment"), () =>
		frappe.new_doc("Cmp Payment", {
			[doctype === "Cmp Household" ? "household" : "organization"]: name,
			amount: balance || undefined,
		})
	);
};

frappe.ui.form.on("Cmp Household", { refresh: (frm) => campit.show_account(frm) });
frappe.ui.form.on("Cmp Organization", { refresh: (frm) => campit.show_account(frm) });

frappe.ui.form.on("Cmp Session", {
	refresh(frm) {
		const money = frm.doc.__onload?.money;
		if (!frappe.boot.campit_paid || !money) return;
		const priced = [...(frm.doc.selections || []), ...(frm.doc.items || [])].some(
			(row) => flt(row.price) > 0
		);
		if (!priced) return;
		if (money.is_free) {
			frm.dashboard.add_comment(
				__("This camp week is freely given: its campers pay nothing."),
				"green",
				true
			);
			return;
		}
		const verse = `<i>${__("Freely you have received; freely give.")}</i> (${__(
			"Matthew 10:8"
		)})`;
		frm.dashboard.add_comment(verse, "blue", true);
		if (frappe.user.has_role("Camp Manager")) {
			frm.add_custom_button(__("Offer It Freely"), () =>
				offer_it_freely(frm, money.to_free)
			);
		}
	},
});

function offer_it_freely(frm, to_free) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save your changes first."));
		return;
	}
	const sentences = [__("A discount takes the whole price off for everyone.")];
	if (to_free) {
		sentences.push(
			__("Registrations that become free: {0}.", [to_free]),
			__("What families have paid shows as credit on their account."),
			__("This cannot be taken back for those who are registered.")
		);
	}
	frappe.confirm(sentences.join("<br>"), () =>
		campit.call_money_method(frm, "offer_it_freely").then(() =>
			frappe.show_alert({
				message: __("This camp week is free now."),
				indicator: "green",
			})
		)
	);
}

frappe.ui.form.on("Cmp Registration", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.is_staff || !frappe.boot.campit_paid) return;
		campit.show_account(frm);
		if (!frappe.user.has_role("Camp Finance")) return;

		const is_cancelled = frm.doc.status === "Cancelled";
		campit.add_money_button(frm, __("Change the Amount"), () => change_amount(frm));
		if (is_cancelled) return;
		const aid = frm.doc.__onload?.aid;
		if (aid) {
			frm.dashboard.add_comment(
				__("The family asks for help with the cost: {0}", [format_currency(aid.asked)]) +
					(frm.doc.aid_reason
						? `<br>${frappe.utils.escape_html(frm.doc.aid_reason)}`
						: ""),
				"orange",
				true
			);
		}
		const button = campit.add_money_button(frm, __("Help with the Cost"), () =>
			award_aid(frm)
		);
		if (aid) button?.addClass("text-primary");
		campit.add_money_button(frm, __("Set a Sponsor"), () => set_sponsor(frm));
	},
});

function change_amount(frm) {
	const is_cancelled = frm.doc.status === "Cancelled";
	frappe.prompt(
		[
			{
				fieldname: "amount",
				fieldtype: "Currency",
				label: is_cancelled ? __("What the Camp Keeps") : __("Add or Take Off"),
				description: is_cancelled
					? __("The family pays this much of a cancelled registration.")
					: __("A minus amount takes money off the price."),
				default: is_cancelled ? frm.doc.cancellation_fee : frm.doc.adjustment,
			},
			{
				fieldname: "reason",
				fieldtype: "Small Text",
				label: __("Reason"),
				description: __("The office and Camp Finance can read it, and nobody else."),
				reqd: 1,
			},
		],
		(values) => campit.call_money_method(frm, "adjust", { amount: 0, ...values }),
		__("Change the Amount"),
		__("Save")
	);
}

function award_aid(frm) {
	const aid = frm.doc.__onload?.aid;
	const lines =
		aid?.lines > 1
			? __("For all {0} registrations of this order. The family gets one email.", [
					aid.lines,
			  ])
			: __("The family gets an email.");
	frappe.prompt(
		{
			fieldname: "amount",
			fieldtype: "Currency",
			label: __("The Camp Helps With"),
			description: lines,
			default: aid ? aid.asked : frm.doc.aid_amount,
		},
		(values) => campit.call_money_method(frm, "award_aid", { amount: values.amount || 0 }),
		__("Help with the Cost"),
		__("Save and Send")
	);
}

function set_sponsor(frm) {
	frappe.prompt(
		[
			{
				fieldname: "sponsor",
				fieldtype: "Link",
				options: "Cmp Organization",
				label: __("Sponsor"),
				description: __("Leave it empty and the family pays everything."),
				default: frm.doc.sponsor,
			},
			{
				fieldname: "amount",
				fieldtype: "Currency",
				label: __("Sponsor Pays at Most"),
				description: __("Leave it at 0 and the sponsor pays everything."),
				default: frm.doc.sponsor_limit,
			},
		],
		(values) => campit.call_money_method(frm, "set_sponsor", values),
		__("Set a Sponsor"),
		__("Save")
	);
}

frappe.ui.form.on("Cmp Payment", {
	refresh(frm) {
		const is_received = ["Paid", "Refunded"].includes(frm.doc.status);
		const is_left = flt(frm.doc.amount) > flt(frm.doc.refund_amount);
		if (frm.is_new() || !is_received || !is_left) return;
		if (!frappe.boot.campit_paid || !frappe.user.has_role("Camp Finance")) return;
		frm.add_custom_button(__("Record Refund"), () => record_refund(frm));
	},
});

function record_refund(frm) {
	const how =
		frm.doc.payment_method === "Online"
			? __("Refund it in the dashboard of your card payments first. Then record it here.")
			: __("Give the money back first. Then record it here.");
	const refundable = frm.doc.__onload?.refundable;
	const credit = refundable
		? __("Credit that you can give back from this payment: {0}.", [
				format_currency(refundable, frm.doc.currency),
		  ])
		: __(
				"The account has no credit. This money pays for camp, or for a fee that the camp keeps."
		  );
	frappe.prompt(
		[
			{
				fieldname: "amount",
				fieldtype: "Currency",
				label: __("Refunded"),
				description: `${credit} ${how}`,
				reqd: 1,
				default: refundable,
			},
			{
				fieldname: "refunded_on",
				fieldtype: "Date",
				label: __("Refunded On"),
				default: frappe.datetime.get_today(),
				reqd: 1,
			},
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
		],
		(values) => campit.call_money_method(frm, "record_refund", values),
		__("Record Refund"),
		__("Record Refund")
	);
}
