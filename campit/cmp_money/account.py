# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The account of a household or an organization: what it owes, what it paid, and which registrations that covers.

An account is a doctype and a name. A household owes the family's share of its registrations, an organization
the share of those that it sponsors. A place on the staff costs nothing and is on no account. Nothing is stored about
an account but these registrations and its payments. After each change of one of them, `allocate` shares the money out
again from nothing.

Each registration of an account is a line here. Its `share` is what the account owes for it now, and its
`first_part` what of that is due at once.
"""

import math
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator
from datetime import date
from functools import partial

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_months, cint, flt, get_datetime, getdate, now_datetime

from campit.cmp_camp.seats import CANCELLED, CONFIRMED, PENDING, lock_orders
from campit.cmp_money.amounts import get_first_part, round_money

HOUSEHOLD, ORGANIZATION = "Cmp Household", "Cmp Organization"
# By doctype of the account: the link to it on a registration and on a payment, and where a registration keeps
# what the account paid for it.
LINE_LINKS = {HOUSEHOLD: "household", ORGANIZATION: "sponsor"}
PAYMENT_LINKS = {HOUSEHOLD: "household", ORGANIZATION: "organization"}
PAID_FIELDS = {HOUSEHOLD: "amount_paid", ORGANIZATION: "sponsor_paid"}
# `payment_status` of a registration, and two of them are the `status` of a payment too.
UNPAID, PAID, REFUND_DUE, REFUNDED = "Unpaid", "Paid", "Refund Due", "Refunded"
# With one of these, the money of a payment came in.
RECEIVED = (PAID, REFUNDED)
MONTHLY = "Monthly"
# Instead of the name of one account: all of them. `get_balances` gives some of them, as ("in", names).
EVERY = ("is", "set")

LINE_FIELDS = (
	"name",
	"title",
	"creation",
	"attendee",
	"event",
	"is_staff",
	"status",
	"hold_expires_on",
	"owed_since",
	"cancelled_on",
	"household",
	"sponsor",
	"order_key",
	"group_reservation",
	"price",
	"discount",
	"adjustment",
	"aid_amount",
	"aid_answered_on",
	"sponsor_amount",
	"amount_due",
	"cancellation_fee",
	"amount_paid",
	"sponsor_paid",
	"payment_status",
)
PAYMENT_FIELDS = (
	"name",
	"creation",
	"household",
	"organization",
	"amount",
	"refund_amount",
	"received_on",
	"counted_at",
	"payment_method",
	"transaction_reference",
	"order_key",
	"group_reservation",
)


def lock_account(doctype: str, name: str) -> None:
	"""Let one request at a time change the money of an account, until it ends. Comes before any other read."""
	lock_orders()
	frappe.db.get_value(doctype, name, "name", for_update=True)


def settle(registration: Document) -> None:
	"""Allocate the accounts that a change of *registration* concerns: those that it has now and those that it had."""
	before = registration.get_doc_before_save()
	accounts = {
		(doctype, document.get(link))
		for document in (registration, before)
		if document
		for doctype, link in LINE_LINKS.items()
	}
	for doctype, name in sorted(account for account in accounts if account[1]):
		allocate(doctype, name, told=[registration.name])


def allocate(doctype: str, name: str, told: Collection[str] = ()) -> None:
	"""Share out the money of an account to its registrations again, and confirm the held ones that have enough.

	The families hear of each registration that this confirms, except of those in *told*, because the caller
	writes to them about these.
	"""
	lock_account(doctype, name)
	lines = get_lines(doctype, name, for_update=True)
	payments = get_payments(doctype, name, for_update=True)
	parts = share_out(payments, lines)
	credit = add_up(lines, payments).credit
	for line in lines:
		values = {PAID_FIELDS[doctype]: parts[line.name]}
		line.update(values)
		if line.status != CANCELLED or get_paying_doctype(line) == doctype:
			values["payment_status"] = get_payment_status(line, payments, credit)
		if any((line.stored[field] or "") != (value or "") for field, value in values.items()):
			frappe.db.set_value("Cmp Registration", line.name, values, update_modified=False)

	if doctype == HOUSEHOLD:
		confirm([line for line in lines if is_held(line) and line.amount_paid >= line.first_part], told)


def confirm(lines: list[frappe._dict], told: Collection[str]) -> None:
	"""Give *lines*, which were held for a payment, their place for good."""
	for line in lines:
		registration = frappe.get_doc("Cmp Registration", line.name, for_update=True)
		registration.flags.is_settled = True
		registration.save_by_code(status=CONFIRMED, hold_expires_on=None)

	queue = partial(frappe.enqueue, enqueue_after_commit=True)
	untold = [line for line in lines if line.name not in told]
	for order_key in sorted({line.order_key for line in untold if line.order_key}):
		queue("campit.cmp_camp.sending.send_order", order_key=order_key)
	for line in untold:
		if not line.order_key:
			queue("campit.cmp_camp.sending.send_change", registration=line.name, kind="Approved")


def confirm_held_places() -> None:
	"""Confirm who still had time to pay by card, now that the camp takes no cards. They owe the money."""
	lock_orders()
	held = {"status": PENDING, "hold_expires_on": (">=", now_datetime())}
	fields = ["name", "order_key"]
	confirm(
		frappe.db.get_values(
			"Cmp Registration", held, fields, order_by="name asc", for_update=True, as_dict=True
		),
		told=(),
	)


def allocate_all() -> None:
	"""Allocate each account that ever paid, after a time in which camp was free and nothing did it."""
	lock_orders()
	for doctype, link in PAYMENT_LINKS.items():
		paid = {link: EVERY, "status": ("in", RECEIVED)}
		for name in frappe.get_all("Cmp Payment", filters=paid, pluck=link, distinct=True, order_by=link):
			allocate(doctype, name)


def is_held(line: frappe._dict) -> bool:
	"""True while a place waits for its payment. Once that time is over, no money alone gives it back."""
	return (
		line.status == PENDING
		and line.hold_expires_on
		and get_datetime(line.hold_expires_on) >= now_datetime()
	)


def get_lines(doctype: str, name: str | tuple | None, for_update: bool = False) -> list[frappe._dict]:
	"""The registrations of an account, or of EVERY one, in the order in which money pays them: by the start of
	the camp week. Someone without a household has none, and nobody reads here who serves.

	Each has `account`, `share`, `first_part`, its camp week as `week`, and in `stored` its values as they are.
	*for_update* is for a read under `lock_account`.
	"""
	if not name:
		return []
	link = LINE_LINKS[doctype]
	rows = frappe.db.get_values(
		"Cmp Registration",
		{link: name, "is_staff": 0},
		LINE_FIELDS,
		order_by="name asc",
		for_update=for_update,
		as_dict=True,
	)
	fields = ["name", "title", "start_date", "deposit_amount"]
	filters = {"name": ("in", list({row.event for row in rows}))}
	weeks = {week.name: week for week in frappe.get_all("Cmp Session", filters=filters, fields=fields)}
	for row in rows:
		row.stored = frappe._dict(row)
		row.account, row.week = row[link], weeks[row.event]
		row.share = get_share(row, doctype)
		# What the camp keeps of a cancelled registration is due at once.
		row.first_part = row.share if row.status == CANCELLED else get_first_part(row.share, row.week)
	return sorted(rows, key=lambda row: (row.week.start_date, row.name))


def get_share(line: frappe._dict | Document, doctype: str) -> float:
	"""What an account of *doctype* owes for *line* now. Nothing while it waits for a place or for the office."""
	family, sponsor = flt(line.amount_due), flt(line.sponsor_amount)
	if line.status == CANCELLED:
		# The family pays the fee first, up to its own share.
		fee = flt(line.cancellation_fee)
		family = min(fee, family)
		sponsor = min(fee - family, sponsor)
	elif line.status != CONFIRMED and not (line.status == PENDING and line.hold_expires_on):
		return 0
	return round_money(family if doctype == HOUSEHOLD else sponsor)


def get_payments(doctype: str, name: str | tuple | None, for_update: bool = False) -> list[frappe._dict]:
	"""The payments that an account, or EVERY one, made, in the order in which they came. Each has its `account`,
	and in `money` what is left of it after a refund.
	"""
	if not name:
		return []
	link = PAYMENT_LINKS[doctype]
	rows = frappe.db.get_values(
		"Cmp Payment",
		{link: name, "status": ("in", RECEIVED)},
		PAYMENT_FIELDS,
		order_by="received_on asc, creation asc, name asc",
		for_update=for_update,
		as_dict=True,
	)
	for row in rows:
		row.account = row[link]
		row.money = round_money(flt(row.amount) - flt(row.refund_amount))
	return rows


def get_refunds(payments: Iterable[frappe._dict]) -> dict[str, list[frappe._dict]]:
	"""{payment: its refunds, the oldest first, each with refunded_on and amount}. One without refunds is not in it."""
	names = [payment.name for payment in payments if flt(payment.refund_amount)]
	refunds = defaultdict(list)
	for row in frappe.get_all(
		"Cmp Payment Refund",
		filters={"parenttype": "Cmp Payment", "parent": ("in", names)},
		fields=["parent", "refunded_on", "amount"],
		order_by="refunded_on, idx",
	):
		refunds[row.parent].append(row)
	return refunds


def share_out(payments: Iterable[frappe._dict], lines: list[frappe._dict]) -> dict[str, float]:
	"""{name of a line: what the payments cover of it}. What nobody needs stays over: the credit."""
	parts = dict.fromkeys((line.name for line in lines), 0.0)
	for payment in payments:
		left = payment.money
		for line, limit in get_turns(payment, lines):
			part = min(left, round_money(line[limit] - parts[line.name]))
			if part > 0:
				parts[line.name] = round_money(parts[line.name] + part)
				left = round_money(left - part)
	return parts


def get_turns(payment: frappe._dict, lines: list[frappe._dict]) -> Iterator[tuple[frappe._dict, str]]:
	"""(line, up to which of its amounts it gets money), in the order in which *payment* fills the *lines*.

	Its own order or group comes first and then everyone, in both the deposits before the rest. In both, who was
	registered only after the money came gets what the others leave, one order after the other, or they would take
	the money of a camper who is paid already.
	"""
	own = [line for line in lines if is_own(payment, line)]
	for some in (own, lines):
		groups = defaultdict(list)
		for line in some:
			groups[line.owed_since if was_owed_after(line, payment) else None].append(line)
		for moment in sorted(groups, key=lambda moment: (moment is not None, moment)):
			for limit in ("first_part", "share"):
				yield from ((line, limit) for line in groups[moment])


def was_owed_after(line: frappe._dict, payment: frappe._dict) -> bool:
	"""True when the family began to owe *line* only after *payment* was counted."""
	return bool(line.owed_since and payment.counted_at and payment.counted_at < line.owed_since)


def is_own(payment: Document | frappe._dict, line: frappe._dict) -> bool:
	"""True when *payment* was made for the order or the group of *line*."""
	keys = ("order_key", "group_reservation")
	return any(payment.get(key) and payment.get(key) == line[key] for key in keys)


def get_paying_doctype(line: frappe._dict) -> str:
	"""Whose account says whether a cancelled registration gets money back: the family's, unless a sponsor paid all."""
	return ORGANIZATION if line.sponsor and not flt(line.amount_due) else HOUSEHOLD


def get_payment_status(line: frappe._dict, payments: list[frappe._dict], credit: float) -> str:
	"""`payment_status` of *line*, from the *payments* and the *credit* of its account after the allocation."""
	if line.status == CANCELLED:
		is_free = flt(line.amount_due) + flt(line.sponsor_amount) == 0
		paid = [] if is_free else [payment for payment in payments if was_paid_for(payment, line)]
		if paid and credit > 0:
			return REFUND_DUE
		return REFUNDED if any(flt(payment.refund_amount) for payment in paid) else ""

	open_parts = [
		round_money(get_share(line, doctype) - flt(line[field])) for doctype, field in PAID_FIELDS.items()
	]
	if max(open_parts) > 0:
		return UNPAID
	return PAID if flt(line.amount_paid) or flt(line.sponsor_paid) else ""


def was_paid_for(payment: frappe._dict, line: frappe._dict) -> bool:
	"""True when *payment* can have paid the cancelled *line*. The office often names no order for a check."""
	if payment.order_key or payment.group_reservation:
		return is_own(payment, line)
	return getdate(payment.received_on) <= getdate(line.cancelled_on)


def add_up(lines: Iterable[frappe._dict], payments: Iterable[frappe._dict]) -> frappe._dict:
	"""{owed, paid, balance, credit} of one account."""
	owed = round_money(sum(line.share for line in lines))
	paid = round_money(sum(payment.money for payment in payments))
	return frappe._dict(
		owed=owed,
		paid=paid,
		balance=max(round_money(owed - paid), 0.0),
		credit=max(round_money(paid - owed), 0.0),
	)


def get_balance(doctype: str, name: str, for_update: bool = False) -> frappe._dict:
	"""{owed, paid, balance, credit}: `balance` is still to pay, and `credit` is what was paid too much."""
	return add_up(get_lines(doctype, name, for_update), get_payments(doctype, name, for_update))


def get_balances(
	doctype: str, for_update: bool = False, names: Collection[str] | None = None
) -> dict[str, frappe._dict]:
	"""{account: what `get_balance` gives} of every account of *doctype* that has a registration or a payment, or only
	of those with these *names*.
	"""
	accounts = EVERY if names is None else ("in", list(names))
	lines, payments = defaultdict(list), defaultdict(list)
	for get_rows, found in ((get_lines, lines), (get_payments, payments)):
		for row in get_rows(doctype, accounts, for_update):
			found[row.account].append(row)
	return {name: add_up(lines[name], payments[name]) for name in sorted({*lines, *payments})}


def get_entries(doctype: str, name: str) -> list[frappe._dict]:
	"""The statement, oldest first: [{date, kind, description, amount, balance, registration, payment, session}].

	*kind* is Charge, Discount, Aid, Sponsor, Adjustment, Fee, Payment or Refund. What the account owes is above
	0, and what it paid is below, so the last `balance` is the balance of the account, or its credit below 0.
	"""
	entries = []
	for line in get_lines(doctype, name):
		entries += get_line_entries(line, doctype)
	payments = get_payments(doctype, name)
	refunds = get_refunds(payments)
	for payment in payments:
		words = [_(payment.payment_method), payment.transaction_reference]
		values = {"payment": payment.name, "description": " ".join(word for word in words if word)}
		entries.append({"date": payment.received_on, "kind": "Payment", "amount": -payment.amount, **values})
		entries += [
			{"date": refund.refunded_on, "kind": "Refund", "amount": refund.amount, **values}
			for refund in refunds[payment.name]
		]

	nothing = {"registration": None, "session": None, "payment": None}
	entries = [frappe._dict({**nothing, **entry, "date": getdate(entry["date"])}) for entry in entries]
	entries.sort(key=lambda entry: entry.date)
	balance = 0.0
	for entry in entries:
		balance = entry.balance = round_money(balance + entry.amount)
	return entries


def get_line_entries(line: frappe._dict, doctype: str) -> list[dict]:
	"""What makes up the share of *line*, in the order in which it is worked out."""
	if not line.share:
		return []

	made_on = line.creation
	if line.status == CANCELLED:
		parts = [("Fee", line.cancelled_on, line.title, line.share)]
	elif doctype == ORGANIZATION:
		parts = [("Charge", made_on, line.title, line.share)]
	else:
		parts = [
			("Charge", made_on, line.title, line.price),
			*(
				("Charge", made_on, f"{line.title}: {extra}", amount)
				for extra, amount in get_extras(line.name)
			),
			("Discount", made_on, line.title, -line.discount),
			("Adjustment", made_on, line.title, line.adjustment),
			("Aid", line.aid_answered_on or made_on, line.title, -line.aid_amount),
			("Sponsor", made_on, line.title, -line.sponsor_amount),
		]

	entries, total = [], 0
	for kind, day, description, amount in parts:
		# Nothing takes a registration below 0.
		amount = max(round_money(amount), -total)
		total = round_money(total + amount)
		if amount:
			values = {"date": day, "kind": kind, "description": description, "amount": amount}
			entries.append({**values, "registration": line.name, "session": line.event})
	return entries


def get_extras(registration: str) -> list[tuple[str, float]]:
	"""(extra, amount) of each extra of *registration*, such as ("Before Care x 2", 40.0)."""
	rows = frappe.get_all(
		"Cmp Session Item",
		filters={"parent": registration, "parenttype": "Cmp Registration"},
		fields=["item", "my_quantity", "price"],
		order_by="idx",
	)
	return [
		(
			f"{row.item} x {row.my_quantity}" if cint(row.my_quantity) > 1 else row.item,
			row.price * row.my_quantity,
		)
		for row in rows
	]


def get_due(doctype: str, name: str, for_update: bool = False) -> frappe._dict:
	"""{amount, due_on, balance, is_deposit}: what the account pays next, and until when. This is the only place that
	knows.

	A deposit is due at once, and so is what a held place waits for. The rest is due some days before the first
	camp week that is not paid (`balance_due_days_before`), whole or in months (`payment_plan`).
	"""
	lines, payments = get_lines(doctype, name, for_update), get_payments(doctype, name, for_update)
	parts, balance = share_out(payments, lines), add_up(lines, payments).balance
	open_lines = [line for line in lines if parts[line.name] < line.share]
	if not open_lines:
		return frappe._dict(amount=0.0, due_on=None, balance=0.0, is_deposit=False)

	today = getdate()
	days = cint(frappe.get_cached_doc("Cmp Settings").balance_due_days_before)
	last_day = max(getdate(add_days(open_lines[0].week.start_date, -days)), today)
	# Without a deposit, a confirmed camper pays everything on the last day.
	at_once = [
		line
		for line in open_lines
		if parts[line.name] < line.first_part and (line.status != CONFIRMED or has_deposit(line))
	]
	if at_once and last_day > today:
		amount = round_money(sum(line.first_part - parts[line.name] for line in at_once))
		is_deposit = all(has_deposit(line) for line in at_once)
		return frappe._dict(amount=amount, due_on=today, balance=balance, is_deposit=is_deposit)
	if doctype == HOUSEHOLD and frappe.db.get_value(HOUSEHOLD, name, "payment_plan") == MONTHLY:
		amount, due_on = get_month(balance, payments, last_day)
		return frappe._dict(amount=amount, due_on=due_on, balance=balance, is_deposit=False)
	return frappe._dict(amount=balance, due_on=last_day, balance=balance, is_deposit=False)


def has_deposit(line: frappe._dict) -> bool:
	"""True when only a deposit of *line* is due at once. A cancelled one owes its fee instead."""
	return bool(flt(line.week.deposit_amount)) and line.status != CANCELLED


def get_deposit_days(registrations: Iterable[str]) -> dict[str, date | None]:
	"""{registration: until when the family pays its deposit, or None once that is paid}, for those of
	*registrations*, which are confirmed, that have a deposit. As in `get_due`, it is due at once. Never for staff.
	"""
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"name": ("in", list(registrations)), "is_staff": 0},
		fields=["name", "amount_due", "amount_paid", "event.deposit_amount as deposit_amount"],
	)
	return {
		row.name: None if flt(row.amount_paid) >= get_first_part(row.amount_due, row) else getdate()
		for row in rows
		if flt(row.deposit_amount) and flt(row.amount_due)
	}


def describe_due(due: frappe._dict) -> dict:
	"""{pay_now, due_on, is_due_now, is_deposit} of what `get_due` gives, for the pages of the web app."""
	return {
		"pay_now": due.amount,
		"due_on": str(due.due_on) if due.due_on else None,
		"is_due_now": due.due_on == getdate(),
		"is_deposit": due.is_deposit,
	}


def get_month(balance: float, payments: list[frappe._dict], last_day: date) -> tuple[float, date]:
	"""(amount, day) of the next monthly part of *balance*, the last of which is due on *last_day*.

	The parts are due on the same day of each month. What came in since the last of these days, other than for
	an order, counts for the next part, so that who pays early is not asked again before the month after.
	"""
	days = [last_day]
	while (earlier := getdate(add_months(last_day, -len(days)))) > getdate():
		days.append(earlier)
	days.reverse()

	since = getdate(add_months(last_day, -len(days)))
	paid = sum(row.money for row in payments if not row.order_key and getdate(row.received_on) > since)
	part = round_money(math.ceil(round_money(balance + paid) / len(days)) - paid)
	if part <= 0 and len(days) > 1:
		days.pop(0)
		part = flt(math.ceil(balance / len(days)))
	return min(part, balance), days[0]


def get_open_accounts(for_update: bool = False) -> list[frappe._dict]:
	"""{doctype, name, title, balance, credit, has_pending_payment} of each account that is not settled.

	*for_update* is for a read under `lock_orders`.
	"""
	accounts = []
	for doctype, title_field in ((HOUSEHOLD, "family_name"), (ORGANIZATION, "organization_name")):
		link = PAYMENT_LINKS[doctype]
		filters = {"status": PENDING, link: ("is", "set")}
		waiting = set(
			frappe.db.get_values(
				"Cmp Payment", filters, link, order_by="name asc", for_update=for_update, pluck=True
			)
		)
		balances = get_balances(doctype, for_update)
		settled = frappe._dict(balance=0.0, credit=0.0)
		for name in sorted({*balances, *waiting}):
			row = balances.get(name, settled)
			if row.balance or row.credit or name in waiting:
				account = frappe._dict(
					doctype=doctype,
					name=name,
					title=frappe.db.get_value(doctype, name, title_field),
					balance=row.balance,
					credit=row.credit,
					has_pending_payment=name in waiting,
				)
				accounts.append(account)
	return accounts
