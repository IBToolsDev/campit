# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Home of the web app: who of a family goes to camp and when, the pass of each one, and cancelling.

A user sees the registrations that their own household made, for themselves and for the children whose guardian
they are, also after a birthday that makes one of these an adult. A child of two households has a card in the one
that registered them. When families pay for camp, an Adult also sees what is still to pay and what cancelling
costs.
"""

import frappe
from frappe import N_, _
from frappe.utils import date_diff, now_datetime, nowdate
from frappe.utils.print_format_generator import get_qr_code

from campit.cmp_camp.derived import ADULT
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DECLINED
from campit.cmp_camp.eligibility import get_times
from campit.cmp_camp.household import get_family_children, get_person, role_of
from campit.cmp_camp.seats import CANCELLED, CONFIRMED, PENDING, lock_orders
from campit.cmp_money.account import HOUSEHOLD, get_balance, get_due
from campit.cmp_money.amounts import get_cancellation_fee, round_money
from campit.orders import retry_when_busy
from campit.payment_mode import can_pay_online, is_paid
from campit.photos import get_photo_address
from campit.register import get_open_sessions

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
	"household",
	"order_key",
	"hold_expires_on",
	"amount_due",
	"sponsor_amount",
	"amount_paid",
	"sponsor_paid",
)


@frappe.whitelist(methods=["GET"])
def get_home() -> dict:
	"""The cards of the camp weeks that are not over, the next one first and the cancelled ones last."""
	rows = get_own_registrations({"event.end_date": (">=", nowdate())})
	cards = {}
	for row in sorted(rows, key=lambda row: row.status == CANCELLED):
		place = (row.attendee, row.session)
		# A cancelled one matters until its camp week starts, and only if nobody registered again.
		if row.status != CANCELLED or not (place in cards or has_started(row)):
			cards[place] = get_card(row)
	return {
		"cards": list(cards.values()),
		"can_register": bool(get_open_sessions()),
		"cancel_reasons": get_cancel_reasons(),
		**({"account": get_account_line()} if is_paid() else {}),
	}


@frappe.whitelist(methods=["GET"])
def get_pass(registration: str) -> dict:
	"""One card with all that a family needs on the first day. The code on the pass names nobody."""
	row = get_own_registration(registration)
	items = frappe.get_all(
		"Cmp Session Item",
		filters={"parenttype": "Cmp Registration", "parent": row.name},
		pluck="item",
		order_by="idx",
	)
	return {
		**get_card(row),
		"start_time": row.start_time and str(row.start_time),
		"end_time": row.end_time and str(row.end_time),
		"selection": row.selection,
		"items": items,
		"qr_code": get_qr_code(row.pass_key) if row.status == CONFIRMED else None,
		"cancel_reasons": get_cancel_reasons(),
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def cancel_registration(registration: str, reason: str) -> None:
	"""Cancel for the family until the camp week starts. The place goes to the waitlist."""
	if reason not in CANCEL_REASONS:
		frappe.throw(_("Choose a reason."))
	# Before the reads, which could otherwise answer from before the wait.
	lock_orders()
	row = get_own_registration(registration)
	if row.status == CANCELLED:
		# A second tap.
		return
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
	"""The registrations of the signed-in user's household that *filters* find, the next camp week first."""
	own = get_person(frappe.session.user)
	if not own:
		return []
	people = [own, *get_family_children(frappe.session.user)]
	return frappe.get_all(
		"Cmp Registration",
		filters={"attendee": ("in", people), **filters},
		or_filters={"attendee": own, "household": frappe.db.get_value("Cmp Person", own, "family")},
		fields=[
			"name",
			"attendee",
			"attendee_name",
			"attendee.photo as photo",
			"event as session",
			"event.title as session_title",
			"event.start_date as start_date",
			"event.end_date as end_date",
			"event.start_time as start_time",
			"event.end_time as end_time",
			"selection",
			"status",
			"cancel_reason",
			"pass_key",
			*(MONEY_FIELDS if is_paid() else ()),
		],
		order_by="event.start_date, attendee_name, creation desc",
	)


def get_card(row: frappe._dict) -> dict:
	fields = ("attendee", "attendee_name", "session", "session_title", "start_date", "end_date", "status")
	note = _("The camp cannot take this registration. If you have a question, please call the camp.")
	return {
		"registration": row.name,
		**{field: row[field] for field in fields},
		"photo": get_photo_address(row.attendee, row.photo),
		"note": note if row.status == CANCELLED and row.cancel_reason == DECLINED else None,
		"to_do": [],
		"can_cancel": row.status != CANCELLED and not has_started(row),
		**(get_money(row) if is_paid() else {}),
	}


def get_money(row: frappe._dict) -> dict:
	"""{hold_expires_on, pay_at} of a place that waits for its payment, and in `cancelling` what the camp keeps of
	the money and what goes back to the account when an Adult cancels now.

	`pay_at` is only for someone who does not see the account, which has the button of everyone else.
	"""
	is_adult = role_of(get_person(frappe.session.user)) == ADULT
	is_held = row.status == PENDING and bool(row.hold_expires_on)
	money = {
		"hold_expires_on": str(row.hold_expires_on) if is_held else None,
		"pay_at": None,
		"cancelling": None,
	}
	if is_held and not is_adult and row.order_key:
		if frappe.db.exists("Cmp Payment", {"order_key": row.order_key, "status": PENDING}):
			money["pay_at"] = f"/register/done?order={row.order_key}"
	if row.status == CONFIRMED and row.amount_paid and is_adult:
		fee = get_cancellation_fee(row, frappe.get_cached_doc("Cmp Session", row.session))
		back = max(round_money(row.amount_paid - fee), 0)
		money["cancelling"] = {"kept": round_money(row.amount_paid - back), "back": back}
	return money


def get_account_line() -> dict | None:
	"""{balance, credit, pay_now, due_on, asks_to_pay} for an Adult whose household has a balance or a credit."""
	own = get_person(frappe.session.user)
	household = own and frappe.db.get_value("Cmp Person", own, "family")
	if not household or role_of(own) != ADULT:
		return None
	balance, due = get_balance(HOUSEHOLD, household), get_due(HOUSEHOLD, household)
	if not (balance.balance or balance.credit):
		return None
	return {
		"balance": balance.balance,
		"credit": balance.credit,
		"pay_now": due.amount,
		"due_on": str(due.due_on) if due.due_on else None,
		"asks_to_pay": bool(due.due_on and can_pay_online() and date_diff(due.due_on, nowdate()) <= SOON),
	}


def has_started(row: frappe._dict) -> bool:
	return get_times(row)[0] <= now_datetime()


def get_cancel_reasons() -> list[dict]:
	return [{"value": reason, "label": _(reason)} for reason in CANCEL_REASONS]
