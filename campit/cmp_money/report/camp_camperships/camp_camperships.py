# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who asked for help with the cost, and with how much the camp helps."""

import frappe
from frappe import _

from campit.cmp_camp.reports import set_link_titles
from campit.cmp_camp.seats import CANCELLED
from campit.cmp_money.tables import money, text
from campit.payment_mode import require_paid


def execute(filters: dict | None = None) -> tuple[list[dict], list[dict]]:
	require_paid()
	asked = {"status": ("!=", CANCELLED)}
	if session := (filters or {}).get("session"):
		asked["event"] = session
	rows = frappe.get_all(
		"Cmp Registration",
		filters=asked,
		or_filters={"aid_requested": 1, "aid_amount": (">", 0)},
		fields=[
			"name as registration",
			"title",
			"household",
			"aid_amount_requested",
			"aid_reason",
			"aid_amount",
			"aid_answered_on",
		],
		order_by="aid_answered_on asc, creation asc",
	)
	columns = [
		{**text("registration", _("Registration"), "Link"), "options": "Cmp Registration"},
		{**text("household", _("Household"), "Link"), "options": "Cmp Household"},
		money("aid_amount_requested", _("Asked For")),
		text("aid_reason", _("Reason")),
		money("aid_amount", _("Camp Helps With")),
		text("aid_answered_on", _("Answered On"), "Date"),
	]
	for row in rows:
		row["_registration_link_title"] = row.title
	set_link_titles([columns[1]], rows)
	return columns, rows
