# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What each camp week brings in: prices, what came off, what is paid and what is still open."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt

from campit.cmp_camp.seats import CANCELLED, CONFIRMED, PENDING
from campit.cmp_money.account import EVERY, HOUSEHOLD, LINE_LINKS, get_lines
from campit.cmp_money.amounts import round_money
from campit.cmp_money.tables import money, text
from campit.payment_mode import require_paid

# Summed for each camp week.
AMOUNTS = ("price", "discount", "adjustment", "aid", "fees", "expected", "paid", "open")


def execute(filters: dict | None = None) -> tuple[list[dict], list[dict]]:
	require_paid()
	session = (filters or {}).get("session")
	weeks = defaultdict(lambda: frappe._dict(dict.fromkeys(("campers", *AMOUNTS), 0)))
	for doctype in LINE_LINKS:
		for line in get_lines(doctype, EVERY):
			if session and line.event != session:
				continue
			week = weeks[line.week.start_date, line.week.title, line.event]
			week.expected += line.share
			if line.status == CANCELLED:
				week.fees += line.share
			week.paid += flt(line.amount_paid if doctype == HOUSEHOLD else line.sponsor_paid)

	# Each registration once, also one without a household.
	fields = ["name", "event", "status", "hold_expires_on", "price", "discount", "adjustment", "aid_amount"]
	filters_of_lines = {
		"is_staff": 0,
		"status": ("!=", CANCELLED),
		**({"event": session} if session else {}),
	}
	rows = frappe.get_all("Cmp Registration", filters=filters_of_lines, fields=fields)
	sessions = frappe.get_all("Cmp Session", fields=["name", "title", "start_date"])
	keys = {row.name: (row.start_date, row.title, row.name) for row in sessions}
	extras = get_extras([row.name for row in rows])
	for row in rows:
		if row.status == CONFIRMED or (row.status == PENDING and row.hold_expires_on):
			week = weeks[keys[row.event]]
			week.campers += 1
			week.price += flt(row.price) + extras[row.name]
			week.discount += flt(row.discount)
			week.adjustment += flt(row.adjustment)
			week.aid += flt(row.aid_amount)

	columns = [
		text("title", _("Camp Week")),
		text("campers", _("Campers"), "Int"),
		money("price", _("Price and Extras")),
		money("discount", _("Discounts")),
		money("adjustment", _("Adjustments")),
		money("aid", _("Help with the Cost")),
		money("fees", _("Cancellation Fees")),
		money("expected", _("Expected")),
		money("paid", _("Paid")),
		money("open", _("Still to Pay")),
	]
	data = []
	for (_start, title, _name), week in sorted(weeks.items()):
		week.open = max(week.expected - week.paid, 0)
		amounts = {field: round_money(week[field]) for field in AMOUNTS}
		data.append({"title": title, "campers": week.campers, **amounts})
	return columns, data


def get_extras(registrations: list[str]) -> defaultdict[str, float]:
	"""{registration: what its extras cost}."""
	filters = {"parenttype": "Cmp Registration", "parent": ("in", registrations)}
	found = defaultdict(float)
	for row in frappe.get_all("Cmp Session Item", filters=filters, fields=["parent", "price", "my_quantity"]):
		found[row.parent] += flt(row.price) * cint(row.my_quantity)
	return found
