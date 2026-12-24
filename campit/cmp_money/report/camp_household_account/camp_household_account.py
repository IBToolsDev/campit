# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What each household owes and paid, or the statement of one of them."""

import frappe
from frappe import _

from campit.cmp_camp.reports import set_link_titles
from campit.cmp_money.account import HOUSEHOLD, get_balances, get_entries
from campit.cmp_money.tables import money, text
from campit.payment_mode import require_paid


def execute(filters: dict | None = None) -> tuple[list[dict], list[dict]]:
	require_paid()
	if household := (filters or {}).get("household"):
		columns = [
			text("date", _("Date"), "Date"),
			text("kind", _("What")),
			text("description", _("Description")),
			money("amount", _("Amount")),
			money("balance", _("Balance")),
		]
		entries = get_entries(HOUSEHOLD, household)
		return columns, [{**entry, "kind": _(entry.kind)} for entry in entries]

	columns = [
		{"fieldname": "household", "label": _("Household"), "fieldtype": "Link", "options": HOUSEHOLD},
		money("owed", _("Owed")),
		money("paid", _("Paid")),
		money("balance", _("Still to Pay")),
		money("credit", _("Credit")),
	]
	data = [{"household": name, **balance} for name, balance in get_balances(HOUSEHOLD).items()]
	set_link_titles(columns, data)
	return columns, data
