# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the office does with money on a form: offer a camp week freely, change an amount, help with the cost,
set a sponsor and record a refund, and what these forms show about an account.

The methods of the documents check the role and call these. Each change locks first, saves through
`save_by_code` and allocates, so that the families hear of a held place that it confirms.
"""

from collections.abc import Collection

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime, nowdate

from campit.cmp_camp.doctype.cmp_registration.cmp_registration import lock_for_change, queue_change
from campit.cmp_camp.seats import CANCELLED, PENDING, lock_orders, lock_session, lock_sessions
from campit.cmp_money.account import (
	HOUSEHOLD,
	ORGANIZATION,
	RECEIVED,
	allocate,
	get_balance,
	lock_account,
)
from campit.cmp_money.amounts import (
	FREELY_GIVEN,
	end_request_for_help,
	format_money,
	get_earlier,
	get_total,
	is_freely_given,
	refuse_staff,
	round_money,
	set_amounts,
)
from campit.payment_mode import is_paid, require_paid


def offer_it_freely(session: str) -> int:
	"""Take the whole price of the camp week *session* off for everyone, those who are registered too.

	Returns how many registrations cost nothing from now on. What their families paid is their credit.
	"""
	require_paid()
	week = lock_session(session)
	rows = [row for row in week.discounts if row.kind == FREELY_GIVEN]
	row = rows[0] if rows else week.append("discounts", {"kind": FREELY_GIVEN})
	row.update({"percent": 100, "amount": 0, "valid_until": None})
	week.save(ignore_permissions=True)

	filters = {"event": session, "status": ("!=", CANCELLED), "is_staff": 0}
	names = frappe.db.get_values(
		"Cmp Registration", filters, "name", order_by="name asc", for_update=True, pluck=True
	)
	accounts, freed = set(), 0
	for name in names:
		registration = frappe.get_doc("Cmp Registration", name, for_update=True)
		accounts |= get_accounts(registration)
		freed += reprice(registration, week)
		accounts |= get_accounts(registration)
	allocate_accounts(accounts)
	return freed


def reprice(registration: Document, week: Document) -> bool:
	"""Work out the discount of *registration* again. True when it costs nothing only from now on."""
	before = registration.get_latest()
	was_owed = get_total(before) > 0
	set_amounts(registration, week, get_earlier(registration, week), before=before)
	is_freed = was_owed and not get_total(registration)

	registration.flags.is_settled = True
	waits_for_help = before.aid_requested and not before.aid_answered_on
	if is_freed:
		end_request_for_help(registration)
	if is_freed and waits_for_help and registration.is_waiting_for_office:
		registration.save_standing(week, registration.get_taken(week))
		if not registration.is_waiting_for_office:
			queue_change(registration.name, "Approved")
	else:
		registration.save_by_code()
	return is_freed


def adjust(registration: Document, amount: float, reason: str) -> None:
	"""Put *amount* on top of the price, or below 0 take it off. On a cancelled registration it is what the
	camp keeps.

	The *reason* stays in a field that only the readers of money see, and not in a comment.
	"""
	require_paid()
	reason = require_reason(reason)
	lock_registration(registration)
	amount = round_money(amount)
	if registration.status == CANCELLED:
		total = get_total(registration)
		if not 0 <= amount <= total:
			frappe.throw(_("The camp can keep from 0 to {0}.").format(format_money(total)))
		save_and_allocate(registration, cancellation_fee=amount, adjustment_reason=reason)
	else:
		save_and_allocate(registration, adjustment=amount, adjustment_reason=reason)


def set_sponsor(registration: Document, sponsor: str | None, amount: float | None) -> None:
	"""Let the organization *sponsor* pay up to *amount* of *registration*, or all of it without one, also when the
	cost changes later. No *sponsor* gives the whole amount back to the family.
	"""
	require_paid()
	lock_registration(registration)
	if registration.status == CANCELLED:
		frappe.throw(_("Reinstate this registration before you set a sponsor."))
	total = get_total(registration)
	amount = round_money(amount)
	if not 0 <= amount <= total:
		frappe.throw(_("A sponsor can pay from 0 to {0}.").format(format_money(total)))
	save_and_allocate(registration, sponsor=sponsor or None, sponsor_limit=amount)


def award_aid(registration: Document, amount: float) -> None:
	"""Help with *amount* of the cost, and tell the family. Sends messages.

	It answers for each line of the order that waits for this answer, from the top, each at most up to its
	cost. When none waits, it changes the help of *registration* alone.
	"""
	require_paid()
	amount = round_money(amount)
	if amount < 0:
		frappe.throw(_("Enter an amount of 0 or more."))
	lock_orders()
	names = get_asking(registration.name, for_update=True) or [registration.name]
	rows = [frappe.get_doc("Cmp Registration", name) for name in names]
	sessions = lock_sessions(row.event for row in rows)
	limits = []
	for row in rows:
		lock_registration(row)
		if row.status == CANCELLED:
			frappe.throw(_("Reinstate this registration first."))
		row.aid_amount = 0
		limits.append(get_total(row))
	if amount > round_money(sum(limits)):
		frappe.throw(_("The camp can help with at most {0}.").format(format_money(sum(limits))))

	accounts, left = set(), amount
	for row, limit in zip(rows, limits, strict=True):
		part = min(left, limit)
		left = round_money(left - part)
		accounts |= get_accounts(row)
		row.flags.is_settled = True
		values = {"aid_amount": part, "aid_answered_on": now_datetime()}
		if row.is_waiting_for_office:
			week = sessions[row.event]
			row.save_standing(week, row.get_taken(week), **values)
		else:
			row.save_by_code(**values)
		accounts |= get_accounts(row)
	allocate_accounts(accounts, told=names)
	frappe.enqueue(
		"campit.cmp_money.reminders.send_aid_answer", registration=names[0], enqueue_after_commit=True
	)


def get_asking(registration: str, for_update: bool = False) -> list[str]:
	"""The lines of the order of *registration* that wait for an answer about help, when it does itself."""
	asking = {
		"aid_requested": 1,
		"aid_answered_on": ("is", "not set"),
		"status": ("!=", CANCELLED),
	}
	if not frappe.db.exists("Cmp Registration", {**asking, "name": registration}):
		return []
	order_key = frappe.db.get_value("Cmp Registration", registration, "order_key")
	if not order_key:
		return [registration]
	return frappe.db.get_values(
		"Cmp Registration",
		{**asking, "order_key": order_key},
		"name",
		order_by="name asc",
		for_update=for_update,
		pluck=True,
	)


def record_refund(payment: Document, amount: float, reason: str, refunded_on: str | None) -> None:
	"""Record that *amount* of *payment* went back to who paid it. Each refund keeps its own day, because the books of
	the month of an earlier one may be closed.
	"""
	require_paid()
	reason = require_reason(reason)
	amount = round_money(amount)
	if amount <= 0:
		frappe.throw(_("Enter an amount above 0."))
	day = getdate(refunded_on or nowdate())
	if day > getdate():
		frappe.throw(_("The day of the refund can't be after today."))

	lock_orders()
	fields = ["household", "organization"]
	household, organization = frappe.db.get_value("Cmp Payment", payment.name, fields)
	lock_account(*((HOUSEHOLD, household) if household else (ORGANIZATION, organization)))
	payment.flags.for_update = True
	payment.reload()
	if payment.status not in RECEIVED:
		frappe.throw(_("Only money that came in can be refunded."))
	payment.append("refunds", {"refunded_on": day, "amount": amount, "reason": reason})
	payment.save_by_code()


def lock_registration(registration: Document) -> None:
	"""`lock_for_change` for Camp Finance, who has no right to write on the form. The method checked the role."""
	registration.flags.ignore_permissions = True
	lock_for_change(registration)
	refuse_staff(registration)


def save_and_allocate(registration: Document, **values) -> None:
	accounts = get_accounts(registration)
	registration.flags.is_settled = True
	registration.save_by_code(**values)
	allocate_accounts(accounts | get_accounts(registration))


def get_accounts(registration: Document) -> set[tuple[str, str]]:
	pairs = ((HOUSEHOLD, registration.household), (ORGANIZATION, registration.sponsor))
	return {(doctype, name) for doctype, name in pairs if name}


def allocate_accounts(accounts: set[tuple[str, str]], told: Collection[str] = ()) -> None:
	for doctype, name in sorted(accounts):
		allocate(doctype, name, told=told)


def require_reason(reason: str | None) -> str:
	if not (reason or "").strip():
		frappe.throw(_("Give a reason."))
	return reason.strip()


def shows_money() -> bool:
	"""True when the forms show the signed-in user what an account owes."""
	return is_paid() and frappe.has_permission("Cmp Payment")


def add_account_onload(document: Document, doctype: str, name: str | None) -> None:
	"""The account that a form shows in one line, and that Record Payment fills in."""
	if name and shows_money():
		balance = get_balance(doctype, name)
		document.set_onload("account", {"doctype": doctype, "name": name, **balance})


def add_payment_onload(payment: Document) -> None:
	"""What Record Refund proposes: the credit of the account, or what is left of *payment* when that is less.

	The rest pays for something, such as the fee that the camp keeps of a cancelled registration.
	"""
	if payment.status in RECEIVED and shows_money():
		left = round_money(payment.amount - payment.refund_amount)
		payment.set_onload("refundable", min(left, get_balance(*payment.account).credit))


def add_registration_onload(registration: Document) -> None:
	if registration.is_staff or not shows_money():
		return
	# A registration that a sponsor pays in full has its money on their account.
	if registration.sponsor and not flt(registration.amount_due):
		add_account_onload(registration, ORGANIZATION, registration.sponsor)
	else:
		add_account_onload(registration, HOUSEHOLD, registration.household)
	if names := get_asking(registration.name):
		filters = {"name": ("in", names)}
		asked = frappe.get_all("Cmp Registration", filters=filters, pluck="aid_amount_requested")
		registration.set_onload("aid", {"asked": round_money(sum(asked)), "lines": len(names)})


def add_session_onload(session: Document) -> None:
	"""Whether the camp week is free already, and for how many registrations Offer It Freely changes that."""
	if not is_paid():
		return
	owed = {"amount_due": (">", 0), "sponsor_amount": (">", 0)}
	filters = {"event": session.name, "status": ("!=", CANCELLED)}
	to_free = frappe.get_all("Cmp Registration", filters=filters, or_filters=owed, pluck="name")
	session.set_onload("money", {"is_free": is_freely_given(session), "to_free": len(to_free)})
