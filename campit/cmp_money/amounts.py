# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What one registration costs and who pays it, worked out only from what the camp stored.

The price of the selection and of each extra is the one of the day on which it was chosen: a new price of the
camp week changes nothing for those who come already. One discount comes off, the largest that applies. Then
comes what Camp Finance added or took off, and its help with the cost. A sponsor pays a part of that total or
all of it, and `amount_due` is what is left for the family.

Someone on the staff costs nothing: `set_due` sees to that, and `refuse_staff` keeps the office from changing it.
"""

from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.meta import get_field_precision
from frappe.utils import cint, cstr, flt, fmt_money, formatdate, getdate, now_datetime, nowdate

from campit.cmp_camp.derived import get_year_start
from campit.cmp_camp.seats import CANCELLED, CONFIRMED
from campit.payment_mode import is_paid

CODE, EARLY_BIRD, GROUP, FREELY_GIVEN, SIBLING, MULTI_SESSION = (
	"Code",
	"Early Bird",
	"Group",
	"Freely Given",
	"Sibling",
	"Multi-Session",
)
GROUP_PAYS = "Group Pays"
# A change of one of these, or of the extras, works the price and the discount out again.
PRICED_FIELDS = ("event", "selection", "group_reservation", "discount_code")


def round_money(amount: float | str | None) -> float:
	"""*amount* as the currency of the site counts it, such as in whole cents."""
	return flt(amount, get_field_precision(frappe._dict(fieldtype="Currency")))


def format_money(amount: float, currency: str | None = None) -> str:
	"""Such as "$300.00", in every sentence, email and page. frontend/src/money.ts writes an amount in the same way.

	*currency* is that of the site, unless the money came in another one.
	"""
	from babel.core import UnknownLocaleError
	from babel.numbers import format_currency

	currency = currency or frappe.db.get_default("currency")
	try:
		return format_currency(amount, currency, locale=frappe.local.lang.replace("-", "_"))
	except (AttributeError, UnknownLocaleError):
		# A site that has no currency yet, or a language that Babel does not know.
		return fmt_money(amount, currency=currency)


def get_price(row: Document, session: Document) -> float:
	"""What the selection or the extra *row* of *session* costs someone who registers today."""
	return 0.0 if is_freely_given(session) else round_money(row.price)


def set_amounts(
	registration: Document,
	session: Document,
	earlier: list[Document | frappe._dict],
	before: Document | None = None,
) -> None:
	"""Set the price, the prices of the extras, the discount and the amount due of *registration*.

	*earlier* comes from `get_earlier`. *before* is the registration as it is stored: what it has already keeps
	its price.
	"""
	is_same_week = before and before.event == registration.event
	if not (is_same_week and before.selection == registration.selection):
		prices = {row.selection: row.price for row in session.selections}
		registration.price = round_money(prices.get(registration.selection))

	prices = {row.item: row.price for row in session.items}
	if is_same_week:
		prices.update({row.item: row.price for row in before.items})
	for row in registration.items:
		row.price = round_money(prices.get(row.item))

	_kind, registration.discount = get_discount(registration, session, earlier)
	set_due(registration, before)


def clear_amounts(registration: Document) -> None:
	"""Make *registration* cost nothing, also when the camp takes payments again. Free does it for a place that it
	gives to someone who registered while there was a price, and each camp for its staff.
	"""
	for row in (registration, *registration.items):
		row.price = 0
	for fieldname in ("discount", "adjustment", "aid_amount", "sponsor_amount", "amount_due"):
		registration.set(fieldname, 0)
	end_request_for_help(registration)


def end_request_for_help(registration: Document) -> None:
	"""Nobody waits for an answer about the cost of something free."""
	if registration.aid_requested and not registration.aid_answered_on:
		registration.aid_answered_on = now_datetime()


def refuse_staff(registration: Document) -> None:
	if registration.is_staff:
		frappe.throw(_("Someone on the staff pays nothing for camp."))


def set_due(registration: Document, before: Document | None = None) -> None:
	"""Share the total between the sponsor and the family. A sponsor pays all of it, or up to `sponsor_limit`.

	A place on the staff has neither.
	"""
	if registration.is_staff:
		registration.sponsor = registration.discount_code = None
		clear_amounts(registration)
		return
	total = get_total(registration)
	set_group_sponsor(registration, before)
	if not registration.sponsor:
		registration.sponsor_limit = registration.sponsor_paid = 0
	limit = round_money(registration.sponsor_limit) or total
	registration.sponsor_amount = min(limit, total) if registration.sponsor else 0
	registration.amount_due = round_money(total - registration.sponsor_amount)


def set_group_sponsor(registration: Document, before: Document | None) -> None:
	"""A group that pays is the sponsor of the whole total from the day on which the camper joins it until they leave.

	Camp Finance can share the cost in another way meanwhile.
	"""
	old_group = before.group_reservation if before else None
	if registration.group_reservation == old_group:
		return
	if registration.sponsor and registration.sponsor == get_paying_organization(old_group):
		registration.sponsor = None
	if payer := get_paying_organization(registration.group_reservation):
		registration.update({"sponsor": payer, "sponsor_limit": 0})


def get_paying_organization(group: str | None) -> str | None:
	"""The organization of the reservation *group* when it pays for its campers."""
	if not group:
		return None
	values = frappe.db.get_value("Cmp Group Reservation", group, ["payer", "organization"], as_dict=True)
	return values.organization if values and values.payer == GROUP_PAYS else None


def get_total(registration: Document) -> float:
	"""What the family and the sponsor pay together."""
	total = get_subtotal(registration) - flt(registration.discount) + flt(registration.adjustment)
	return max(round_money(total - flt(registration.aid_amount)), 0)


def get_subtotal(registration: Document) -> float:
	"""The price with the extras, before anything comes off."""
	extras = sum(flt(row.price) * cint(row.my_quantity) for row in registration.items)
	return round_money(flt(registration.price) + extras)


def get_deposit(registration: Document, session: Document) -> float:
	"""What the family pays to get the place: the deposit of *session*, or everything when it has none."""
	return get_first_part(registration.amount_due, session)


def get_first_part(amount: float, session: Document | frappe._dict) -> float:
	return min(round_money(session.deposit_amount) or flt(amount), flt(amount))


def get_cancellation_fee(registration: Document | frappe._dict, session: Document) -> float:
	"""What the camp keeps of a registration for *session* that is cancelled now: never more than was paid for it.

	`account.get_share` takes it from the family first, and so the sponsor's money counts only when the family has
	paid its own share. Else a family that paid nothing would owe the fee.
	"""
	if registration.status != CONFIRMED or not is_paid():
		return 0.0
	paid = round_money(registration.amount_paid)
	if paid >= round_money(registration.amount_due):
		paid += flt(registration.sponsor_paid)
	return round_money(min(flt(session.cancellation_fee), paid))


def get_discount(
	registration: Document, session: Document, earlier: list[Document | frappe._dict]
) -> tuple[str | None, float]:
	"""The kind and the amount of the largest discount of *session* that applies, at most price and extras."""
	row, amount = get_discount_row(registration, session, earlier)
	return row and row.kind, amount


def get_discount_row(
	registration: Document, session: Document, earlier: list[Document | frappe._dict]
) -> tuple[Document | None, float]:
	subtotal = get_subtotal(registration)
	found, most = None, 0.0
	for row in session.discounts:
		amount = min(round_money(flt(row.amount) or subtotal * flt(row.percent) / 100), subtotal)
		if amount > most and is_applicable(row, registration, earlier):
			found, most = row, amount
	return found, most


def is_applicable(row: Document, registration: Document, earlier: list[Document | frappe._dict]) -> bool:
	if row.kind == CODE:
		# Whoever typed it was in time (`get_code_refusal`), and keeps the discount after its last day.
		return bool(row.code) and get_code_key(row.code) == get_code_key(registration.discount_code)
	if not is_valid_on(row, getdate(registration.creation or nowdate())):
		return False
	if row.kind == EARLY_BIRD:
		return bool(row.valid_until)
	if row.kind == GROUP:
		group = registration.group_reservation
		places = group and frappe.db.get_value("Cmp Group Reservation", group, "spots_held")
		return bool(group) and cint(places) >= cint(row.min_attendees)
	if row.kind == SIBLING:
		return bool(registration.household) and any(
			other.household == registration.household and other.attendee != registration.attendee
			for other in earlier
		)
	if row.kind == MULTI_SESSION:
		return any(
			other.attendee == registration.attendee and other.event != registration.event for other in earlier
		)
	return row.kind == FREELY_GIVEN


def is_valid_on(row: Document, day: date) -> bool:
	return not row.valid_until or day <= getdate(row.valid_until)


def is_freely_given(session: Document) -> bool:
	"""True when a Freely Given discount takes the whole price off for everyone who registers today."""
	return any(
		row.kind == FREELY_GIVEN
		and flt(row.percent) >= 100
		and not flt(row.amount)
		and is_valid_on(row, getdate())
		for row in session.discounts
	)


def get_code_key(code: str | None) -> str:
	return cstr(code).strip().casefold()


def takes_code(session: Document, code: str) -> bool:
	"""True when *code* gives a discount in *session* to someone who types it today."""
	return any(is_valid_on(row, getdate()) for row in get_code_rows([session], code))


def get_code_refusal(code: str | None, sessions: list[Document]) -> str | None:
	"""Why none of *sessions* takes *code* today, or None. No code is right too."""
	if not get_code_key(code) or any(takes_code(session, code) for session in sessions):
		return None
	last_days = [getdate(row.valid_until) for row in get_code_rows(sessions, code)]
	if last_days:
		return _("The code {0} was good until {1}.").format(code.strip(), formatdate(max(last_days)))
	return _("The camp does not know the code {0}. Please check it, or go on without it.").format(
		code.strip()
	)


def get_code_rows(sessions: list[Document], code: str) -> list[Document]:
	key = get_code_key(code)
	return [
		row
		for session in sessions
		for row in session.discounts
		if key and row.kind == CODE and get_code_key(row.code) == key
	]


def get_earlier(registration: Document, session: Document, for_update: bool = True) -> list[frappe._dict]:
	"""{attendee, household, event, is_staff} of what counts for the Sibling and the Multi-Session discount of *registration*.

	That is each camper of the same household, and the same camper, who was confirmed for a camp week of the
	season before this registration was made, or who stands above it in the same order. Nobody pays less because
	someone serves. *for_update* is for a registration under `seats.lock_orders`.
	"""
	if not {SIBLING, MULTI_SESSION}.intersection(row.kind for row in session.discounts):
		return []

	Registration = frappe.qb.DocType("Cmp Registration")
	is_related = Registration.attendee == registration.attendee
	if registration.household:
		is_related |= Registration.household == registration.household
	counts = Registration.status == CONFIRMED
	if registration.order_key:
		counts |= (Registration.order_key == registration.order_key) & (Registration.status != CANCELLED)
	query = (
		frappe.qb.from_(Registration)
		.select(Registration.attendee, Registration.household, Registration.event, Registration.is_staff)
		.where((Registration.name != (registration.name or "")) & is_related & counts)
	)
	if not registration.is_new():
		query = query.where(Registration.creation < registration.creation)
	rows = (query.for_update() if for_update else query).run(as_dict=True)
	return [row for row in rows if is_camper_of_season(row, session)]


def is_camper_of_season(row: Document | frappe._dict, session: Document) -> bool:
	"""True when *row* is for a camp week in the season of *session*, and not for a place on the staff."""
	other = frappe.get_cached_doc("Cmp Session", row.event)
	month = frappe.get_cached_doc("Cmp Settings").season_start_month
	seasons = {get_year_start(month, getdate(week.start_date)) for week in (session, other)}
	return len(seasons) == 1 and not row.is_staff
