# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Account screen of the web app, how an order stands, and paying: all of it only when families pay.

Who sees the account of a household is up to `household.get_account_readers`. Someone else, such as an Other Adult
who registers for a retreat, pays the order that they made. The server takes the household from the signed-in
user, and works each amount out itself: the browser only says whether to pay what is due now or everything.
"""

from typing import Literal

import frappe
from frappe import _

from campit.checkout import ends_with_checkout, get_open_amount, is_on_its_way, make_payment
from campit.cmp_camp.household import get_account_household, get_own_person
from campit.cmp_camp.pickup import is_kept_from
from campit.cmp_camp.seats import CONFIRMED, PENDING, lock_orders, retry_when_busy
from campit.cmp_money.account import (
	HOUSEHOLD,
	ORGANIZATION,
	REFUND_DUE,
	describe_due,
	get_balance,
	get_due,
	get_entries,
	get_lines,
	get_payments,
	get_share,
	has_deposit,
	lock_account,
)
from campit.cmp_money.amounts import round_money
from campit.groups import check_own_group, get_group_account
from campit.payment_mode import can_pay_online, require_paid

STATEMENT = "Camp Family Statement"


@frappe.whitelist(methods=["GET"])
def get_account() -> dict:
	"""What the household of the signed-in adult owes and paid, and what it can pay now.

	`pay_now` is due on `due_on`. `entries` has every charge, payment and refund, oldest first, each with the
	title of its registration. `payment_plan` is None while there is nothing to spread over months, and `receipts`
	is the address to which this user's receipts go.
	"""
	person, household = get_own_account()
	balance, due = get_balance(HOUSEHOLD, household), get_due(HOUSEHOLD, household)
	can_spread = due.balance and frappe.get_cached_doc("Cmp Settings").balance_due_days_before
	entries = get_entries(HOUSEHOLD, household)
	registrations = [entry.registration for entry in entries if entry.registration]
	titles = dict(
		frappe.get_all(
			"Cmp Registration",
			filters={"name": ("in", registrations)},
			fields=["name", "title"],
			as_list=True,
		)
	)
	return {
		"balance": balance.balance,
		"credit": balance.credit,
		**describe_due(due),
		"can_pay_online": can_pay_online(),
		"payment_plan": frappe.db.get_value(HOUSEHOLD, household, "payment_plan") if can_spread else None,
		"entries": [
			{**entry, "date": str(entry.date), "title": titles.get(entry.registration)} for entry in entries
		],
		"payments": [
			{
				"payment": payment.name,
				"date": str(payment.received_on),
				"method": _(payment.payment_method),
				"reference": payment.transaction_reference,
				"amount": payment.amount,
				"refund": payment.refund_amount,
			}
			for payment in reversed(get_payments(HOUSEHOLD, household))
		],
		"receipts": frappe.db.get_value("Cmp Person", person, "primary_email"),
		"is_on_its_way": is_on_its_way(household=household),
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def pay(amount: Literal["Balance", "Due"]) -> dict:
	"""Make a payment by card of everything that the household owes, or only of what is due next.

	Returns {payment}, which goes to `checkout.start_checkout`.
	"""
	require_online()
	# Before the reads, which could otherwise answer from before the wait.
	lock_orders()
	person, household = get_own_account()
	lock_account(HOUSEHOLD, household)
	due = get_due(HOUSEHOLD, household, for_update=True)
	is_due_only = amount == "Due"
	to_pay = refuse_nothing(due.amount if is_due_only else due.balance)
	return {"payment": make_payment((HOUSEHOLD, household), to_pay, person, is_due_only=is_due_only)}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def pay_order(order_key: str) -> dict:
	"""Make a payment by card for an order, for whoever may read it: what its held places wait for, and without
	them all that is still to pay.
	"""
	require_online()
	lock_orders()
	person, _household, rows = get_own_order(order_key)
	lock_account(HOUSEHOLD, rows[0].household)
	payment = get_order_payment(order_key, rows, for_update=True)
	amount, is_due_only = refuse_nothing(payment.amount), payment.is_due_only
	name = payment.name or make_payment(
		payment.account, amount, person, order_key=order_key, is_due_only=is_due_only
	)
	return {"payment": name}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def pay_for_group(group: str) -> dict:
	"""Make a payment by card of what the organization still owes for *group*, for the leader of the group."""
	require_online()
	lock_orders()
	check_own_group(group)
	person = get_own_person()
	if is_kept_from(person, group_reservation=group):
		# They see no bill. This does not say why.
		frappe.throw(_("Please call the camp to pay for this group."), frappe.PermissionError)
	organization = frappe.db.get_value("Cmp Group Reservation", group, "organization")
	lock_account(ORGANIZATION, organization)
	account = get_group_account(group, organization, for_update=True)
	to_pay = refuse_nothing(account["still_to_pay"])
	return {"payment": make_payment((ORGANIZATION, organization), to_pay, person, group_reservation=group)}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def save_payment_plan(payment_plan: Literal["Pay in Full", "Monthly"]) -> None:
	lock_orders()
	_person, household = get_own_account()
	doc = frappe.get_doc(HOUSEHOLD, household, for_update=True)
	doc.payment_plan = payment_plan
	doc.save(ignore_permissions=True)


@frappe.whitelist(methods=["GET"])
def get_statement() -> None:
	"""The statement of the household of the signed-in adult, as a PDF."""
	_person, household = get_own_account()
	# A family has no right to a household outside of these methods, and get_own_account found its own.
	frappe.flags.ignore_print_permissions = True
	content = frappe.get_print(HOUSEHOLD, household, STATEMENT, as_pdf=True)
	frappe.local.response.update(filename=f"{_('Statement')}.pdf", filecontent=content, type="pdf")


@frappe.whitelist(methods=["GET"])
def get_placed_order(order_key: str) -> dict:
	"""An order as it stands now: whether each place is sure, and what is paid.

	`pay_now` is the part of this order in what the household pays next. `payment` is what the family can pay here:
	{name, amount}, the name only when it waits for a card already. While it `is_on_its_way`, the gateway has taken
	the money and the camp has not counted it yet.
	"""
	require_paid()
	_person, household, rows = get_own_order(order_key)
	payment = get_order_payment(order_key, rows)
	is_held = any(row.hold_expires_on for row in rows)
	# Who sees the account pays the rest there.
	is_paid_here = payment.amount > 0 and can_pay_online() and (is_held or not household)
	still_to_pay = round_money(sum(get_share(row, HOUSEHOLD) - row.amount_paid for row in rows))
	return {
		"registrations": [describe_registration(row) for row in rows],
		"paid": round_money(sum(row.amount_paid for row in rows)),
		"still_to_pay": max(still_to_pay, 0.0),
		**describe_due(get_due_of_order(order_key, rows[0].household, still_to_pay)),
		"payment": {"name": payment.name, "amount": payment.amount} if is_paid_here else None,
		"can_give_up": bool(payment.name and any(ends_with_checkout(row) for row in rows)),
		"is_on_its_way": is_on_its_way(order_key=order_key),
		"is_refund_due": any(row.payment_status == REFUND_DUE for row in rows),
		"has_account": bool(household),
		"can_pay_online": can_pay_online(),
		"give_url": frappe.get_cached_doc("Cmp Settings").give_url or None,
	}


def get_own_order(order_key: str) -> tuple[str, str | None, list[frappe._dict]]:
	"""(person, the household whose account they see or None, the registrations of the order), or a refusal for
	anyone who neither ordered nor sees the account, and for whom a pickup restriction keeps from one of its campers.
	"""
	person = get_own_person()
	household = get_account_household(person)
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"order_key": order_key, "is_staff": 0},
		or_filters={"person": person, **({"household": household} if household else {})},
		fields=[
			"name",
			"attendee",
			"attendee_name",
			"event",
			"event.title as session_title",
			"event.start_date as start_date",
			"event.end_date as end_date",
			"event.confirmation_text as confirmation_text",
			"household",
			"status",
			"hold_expires_on",
			"amount_due",
			"sponsor_amount",
			"cancellation_fee",
			"amount_paid",
			"payment_status",
			"sponsor.organization_name as sponsor",
		],
		order_by="name",
	)
	if not order_key or not rows or is_kept_from(person, order_key=order_key):
		frappe.throw(_("This order is not in your family."), frappe.PermissionError)
	return person, household, rows


def get_order_payment(order_key: str, rows: list[frappe._dict], for_update: bool = False) -> frappe._dict:
	"""The payment that waits for the card of an order, or without a name the one that `pay_order` makes.

	`amount` is what is open of it now: money that came another way since counts already.
	"""
	waiting = {"order_key": order_key, "status": PENDING}
	fields = ["name", "is_due_only"]
	payment = frappe.db.get_value("Cmp Payment", waiting, fields, as_dict=True, for_update=for_update)
	payment = payment or frappe._dict(is_due_only=any(row.hold_expires_on for row in rows))
	payment.update(order_key=order_key, account=(HOUSEHOLD, rows[0].household))
	payment.amount = get_open_amount(payment, for_update)
	return payment


def get_due_of_order(order_key: str, household: str | None, still_to_pay: float) -> frappe._dict:
	"""What `get_due` gives for *household*, with only the part of the order in it."""
	due = get_due(HOUSEHOLD, household)
	if due.is_deposit:
		lines = [line for line in get_lines(HOUSEHOLD, household) if line.order_key == order_key]
		open_parts = [max(line.first_part - line.amount_paid, 0) for line in lines if has_deposit(line)]
		due.amount = round_money(sum(open_parts))
	else:
		due.amount = max(min(due.amount, still_to_pay), 0.0)
	return due if due.amount else frappe._dict(amount=0.0, due_on=None, is_deposit=False)


def describe_registration(row: frappe._dict) -> dict:
	fields = ("name", "attendee", "attendee_name", "session_title", "start_date", "end_date", "status")
	return {
		**{field: row[field] for field in fields},
		"hold_expires_on": str(row.hold_expires_on) if row.hold_expires_on else None,
		"confirmation_text": row.confirmation_text if row.status == CONFIRMED else None,
		"sponsor": row.sponsor if row.sponsor and not row.amount_due else None,
	}


def get_own_account() -> tuple[str, str]:
	"""(person, household) of the signed-in user, or a refusal for anyone who does not see its account."""
	require_paid()
	person = get_own_person()
	household = get_account_household(person)
	if not household:
		frappe.throw(
			_("Only the parents of a family see its account. If you should see it, please call the camp."),
			frappe.PermissionError,
		)
	return person, household


def require_online() -> None:
	require_paid()
	if not can_pay_online():
		frappe.throw(_("The camp takes no cards right now. Please call the camp, or pay at camp."))


def refuse_nothing(amount: float) -> float:
	if amount <= 0:
		frappe.throw(_("There is nothing to pay now."))
	return amount
