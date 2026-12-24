# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Home of the web app: who of a family goes to camp and when, the pass of each one, and cancelling.

A user sees their own registrations, and those of the children whose guardian they are and about which the camp
writes to them (`recipients.get_readers`), also after a birthday that makes one of these an adult. A child of two
households has a card in the one that registered them. When families pay for camp, who sees the account of the
household also reads what is still to pay and what cancelling costs.

A child with a login of their own sees their cards, and a parent or guardian cancels for them.

Staff have a card and a pass for each camp week too, without a word about money. Only the office cancels those.
"""

import frappe
from frappe import N_, _
from frappe.utils import date_diff, now_datetime, nowdate
from frappe.utils.print_format_generator import get_qr_code

from campit.cmp_camp.day_codes import get_codes_to_read
from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import get_groups_that_travel
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DECLINED
from campit.cmp_camp.eligibility import get_times
from campit.cmp_camp.household import (
	get_account_household,
	get_family_children,
	get_person,
	speaks_for_themselves,
)
from campit.cmp_camp.pickup import get_active_restrictions, is_kept_from
from campit.cmp_camp.readiness import DEPOSIT, get_family_items, is_to_fill_in
from campit.cmp_camp.recipients import get_readers, get_subject
from campit.cmp_camp.required_forms import DONE
from campit.cmp_camp.seats import CANCELLED, CONFIRMED, PENDING, lock_orders
from campit.cmp_money.account import HOUSEHOLD, describe_due, get_balance, get_due, get_share
from campit.cmp_money.amounts import get_cancellation_fee, round_money
from campit.orders import retry_when_busy
from campit.payment_mode import can_pay_online, is_paid
from campit.photos import get_photo_address
from campit.register import get_open_sessions
from campit.sealed import sealed_request

CANCEL_REASONS = (
	N_("Our plans changed"),
	N_("Sick or hurt"),
	N_("Another camp week fits better"),
	N_("We cannot get there"),
	N_("Another reason"),
)
# What is due within so many days asks for the payment. Until then Home only names it.
SOON = 30
MONEY_FIELDS = (
	"person",
	"order_key",
	"hold_expires_on",
	"amount_due",
	"sponsor_amount",
	"amount_paid",
	"sponsor_paid",
)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_home() -> dict:
	"""The cards of the camp weeks that are not over, the next one first and the cancelled ones last. `again` is whom the
	family can register again after last season.
	"""
	# Imported late, because campit/register_again.py needs this module.
	from campit.register_again import get_invited

	rows = get_own_registrations({"event.end_date": (">=", nowdate())})
	items, ways = get_family_items(rows), get_ways_home(rows)
	cards = {}
	for row in sorted(rows, key=lambda row: row.status == CANCELLED):
		place = (row.attendee, row.session)
		# A cancelled one matters until its camp week starts, and only if nobody registered again.
		if row.status != CANCELLED or not (place in cards or has_started(row)):
			cards[place] = get_card(row, items[row.name], ways[row.name])
	sessions = get_open_sessions()
	return {
		"cards": list(cards.values()),
		"can_register": bool(sessions),
		"again": get_invited(sessions),
		"cancel_reasons": get_cancel_reasons(),
		**({"account": get_account_line()} if is_paid() else {}),
	}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_pass(registration: str) -> dict:
	"""One card with all that a family needs on the first day. The code on the pass names nobody."""
	row = get_own_registration(registration)
	items = frappe.get_all(
		"Cmp Session Item",
		filters={"parenttype": "Cmp Registration", "parent": row.name},
		pluck="item",
		order_by="idx",
	)
	needed = get_family_items([row])[row.name]
	card = get_card(row, needed, get_ways_home([row])[row.name])
	card["to_do"] += get_pay_job(row, card, needed)
	return {
		**card,
		# The times are those of the campers. The camp tells its staff when to come.
		"start_time": str(row.start_time) if row.start_time and not row.is_staff else None,
		"end_time": str(row.end_time) if row.end_time and not row.is_staff else None,
		"selection": row.selection,
		"items": items,
		"qr_code": get_qr_code(row.pass_key) if row.status == CONFIRMED else None,
		"cancel_reasons": get_cancel_reasons(),
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def cancel_registration(registration: str, reason: str) -> None:
	"""Cancel for the family until the camp week starts. The place goes to the waitlist."""
	if reason not in CANCEL_REASONS:
		frappe.throw(_("Choose a reason."))
	# Before the reads, which could otherwise answer from before the wait.
	lock_orders()
	row = get_own_registration(registration)
	if not may_cancel(row):
		frappe.throw(
			_("Please ask a parent or guardian to cancel this registration."), frappe.PermissionError
		)
	if row.status == CANCELLED:
		# A second tap.
		return
	if row.is_staff:
		frappe.throw(_("Please call the camp."))
	if has_started(row):
		frappe.throw(_("This camp week has started. Please call the camp."))

	doc = frappe.get_doc("Cmp Registration", registration)
	doc.flags.ignore_permissions = True
	doc.cancel(reason)


def get_own_registration(name: str) -> frappe._dict:
	"""The registration *name*, or a refusal in the same words when it is another family's or does not exist."""
	rows = get_own_registrations({"name": name})
	if not rows:
		frappe.throw(_("This registration is not in your family."), frappe.PermissionError)
	return rows[0]


def get_own_registrations(filters: dict) -> list[frappe._dict]:
	"""The registrations that *filters* find and that the signed-in user may see, the next camp week first."""
	own = get_person(frappe.session.user)
	if not own:
		return []
	people = [own, *get_family_children(frappe.session.user)]
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"attendee": ("in", people), **filters},
		fields=[
			"name",
			"attendee",
			"attendee_name",
			"household",
			"attendee.photo as photo",
			"event as session",
			"event.title as session_title",
			"event.session_type as session_type",
			"event.start_date as start_date",
			"event.end_date as end_date",
			"event.start_time as start_time",
			"event.end_time as end_time",
			"selection",
			"group_reservation",
			"is_staff",
			"status",
			"cancel_reason",
			"pass_key",
			*(MONEY_FIELDS if is_paid() else ()),
		],
		order_by="event.start_date, attendee_name, creation desc",
	)
	readers = get_readers(get_subject(row) for row in rows)
	for row in rows:
		row.is_reader = own in readers[get_subject(row)]
	return [row for row in rows if row.is_reader or row.attendee == own]


def get_ways_home(rows: list[frappe._dict]) -> dict[str, dict]:
	"""{registration: {travels_with, pickup_code}}: the group that takes the camper home, and the day code.

	A child with a pickup restriction never leaves with the group (campit/depart.py), so it doesn't say so. The code
	is for those who may read about the child, and not for the child.
	"""
	groups = get_groups_that_travel({row.group_reservation for row in rows if row.group_reservation})
	restricted = {restriction.child for restriction in get_active_restrictions()} if groups else set()
	codes = get_codes_to_read(get_person(frappe.session.user), [row for row in rows if row.is_reader])
	return {
		row.name: {
			"travels_with": None
			if row.status == CANCELLED or row.attendee in restricted
			else groups.get(row.group_reservation),
			"pickup_code": codes.get(row.name),
		}
		for row in rows
	}


def get_card(row: frappe._dict, items: list[dict], way_home: dict) -> dict:
	"""What Home shows of *row*, with its *way_home* of `get_ways_home`. Of *items*, which the camp needs for it, only
	those count that the user can do.
	"""
	open_count = sum(is_to_fill_in(item) and bool(item["opens"]) for item in items)
	fields = ("attendee", "attendee_name", "session", "session_title", "start_date", "end_date", "status")
	note = _("The camp cannot take this registration. If you have a question, please call the camp.")
	return {
		"registration": row.name,
		**{field: row[field] for field in fields},
		"photo": get_photo_address(row.attendee, row.photo),
		"note": note if row.status == CANCELLED and row.cancel_reason == DECLINED else None,
		"to_do": [{"label": _("Forms to do: {0}").format(open_count), "route": "/forms"}]
		if open_count
		else [],
		"position": row.selection if row.is_staff else None,
		"can_cancel": not (row.is_staff or row.status == CANCELLED or has_started(row)) and may_cancel(row),
		**(get_money(row) if is_paid() and not row.is_staff else {}),
		**way_home,
	}


def get_money(row: frappe._dict) -> dict:
	"""{hold_expires_on, pay_at, cancelling}: until when the place waits for its payment, where to pay, and what the
	camp keeps of the money and what goes back to the account when someone who sees it cancels now.

	`pay_at` is only for someone who does not see the account, which has the button of everyone else, and who
	registered this camper.
	"""
	own = get_person(frappe.session.user)
	has_account = row.household == get_account_household(own)
	is_held = row.status == PENDING and bool(row.hold_expires_on)
	money = {
		"hold_expires_on": str(row.hold_expires_on) if is_held else None,
		"pay_at": None,
		"cancelling": None,
	}
	is_open = get_share(row, HOUSEHOLD) > row.amount_paid
	may_pay = row.person == own and row.order_key and not has_account
	if is_open and may_pay and can_pay_online() and not is_kept_from(own, order_key=row.order_key):
		money["pay_at"] = f"/register/done?order={row.order_key}"
	if row.status == CONFIRMED and row.amount_paid and has_account:
		fee = get_cancellation_fee(row, frappe.get_cached_doc("Cmp Session", row.session))
		back = max(round_money(row.amount_paid - fee), 0)
		money["cancelling"] = {"kept": round_money(row.amount_paid - back), "back": back}
	return money


def get_pay_job(row: frappe._dict, card: dict, items: list[dict]) -> list[dict]:
	"""What the pass asks this user to pay for the camper: at most one thing, and nothing in a free camp. Home says it
	in the line about the account, for the whole family at once, or with the button of the card.
	"""
	account = get_account_household(get_person(frappe.session.user))
	if card.get("pay_at"):
		return [{"label": _("Pay now"), "route": card["pay_at"]}]
	if card.get("hold_expires_on") and account and row.household == account:
		return [{"label": _("Pay now"), "route": "/account"}]
	if any(item["kind"] == DEPOSIT and item["state"] != DONE for item in items):
		return [{"label": _("Pay the deposit"), "route": "/account"}]
	return []


def get_account_line() -> dict | None:
	"""{balance, credit, asks_to_pay} and what `describe_due` gives, for someone who sees the account of their
	household, when it has a balance or a credit."""
	household = get_account_household(get_person(frappe.session.user))
	if not household:
		return None
	balance, due = get_balance(HOUSEHOLD, household), get_due(HOUSEHOLD, household)
	if not (balance.balance or balance.credit):
		return None
	return {
		"balance": balance.balance,
		"credit": balance.credit,
		**describe_due(due),
		"asks_to_pay": bool(due.due_on and can_pay_online() and date_diff(due.due_on, nowdate()) <= SOON),
	}


def may_cancel(row: frappe._dict) -> bool:
	"""True for everyone who sees *row*, except for a child whose own registration it is."""
	own = get_person(frappe.session.user)
	return row.attendee != own or speaks_for_themselves(own)


def has_started(row: frappe._dict) -> bool:
	return get_times(row)[0] <= now_datetime()


def get_cancel_reasons() -> list[dict]:
	return [{"value": reason, "label": _(reason)} for reason in CANCEL_REASONS]
