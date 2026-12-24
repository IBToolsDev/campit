# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Every household and organization that still has something to pay, and what of it is due when."""

import frappe
from frappe import _

from campit.cmp_money.account import HOUSEHOLD, ORGANIZATION, get_balances, get_due
from campit.cmp_money.tables import money, text
from campit.payment_mode import require_paid


def execute(filters: dict | None = None) -> tuple[list[dict], list[dict]]:
	require_paid()
	data = []
	for doctype, title_field in ((HOUSEHOLD, "family_name"), (ORGANIZATION, "organization_name")):
		for name, balance in get_balances(doctype).items():
			if not balance.balance:
				continue
			due = get_due(doctype, name)
			data.append(
				{
					"account_type": doctype,
					"account": name,
					"account_name": frappe.db.get_value(doctype, name, title_field),
					"balance": balance.balance,
					"due": due.amount,
					"due_on": due.due_on,
				}
			)

	columns = [
		{**text("account_type", _("Account Type"), "Link"), "options": "DocType", "hidden": 1},
		{**text("account", _("Account"), "Dynamic Link"), "options": "account_type"},
		text("account_name", _("Name")),
		money("balance", _("Still to Pay")),
		money("due", _("Due Next")),
		text("due_on", _("Due On"), "Date"),
	]
	return columns, sorted(data, key=lambda row: (row["due_on"], row["account_name"]))
