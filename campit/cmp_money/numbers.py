# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The number cards of Camp Money."""

import frappe
from frappe.utils import get_first_day, getdate

from campit.cmp_money.account import (
	EVERY,
	HOUSEHOLD,
	ORGANIZATION,
	REFUND_DUE,
	get_balances,
	get_payments,
	get_refunds,
)
from campit.cmp_money.amounts import round_money
from campit.payment_mode import require_paid


@frappe.whitelist(methods=["POST"])
def get_month_card(filters: str | list | dict | None = None) -> dict:
	"""What came in this month, less what went back this month."""
	check_reader()
	start = get_first_day(getdate())
	payments = get_payments(HOUSEHOLD, EVERY) + get_payments(ORGANIZATION, EVERY)
	received = sum(row.amount for row in payments if row.received_on >= start)
	refunds = [row for rows in get_refunds(payments).values() for row in rows]
	refunded = sum(row.amount for row in refunds if row.refunded_on >= start)
	return get_card(received - refunded, ["List", "Cmp Payment"], {"received_on": [">=", str(start)]})


@frappe.whitelist(methods=["POST"])
def get_open_card(filters: str | list | dict | None = None) -> dict:
	check_reader()
	balances = [*get_balances(HOUSEHOLD).values(), *get_balances(ORGANIZATION).values()]
	total = sum(row.balance for row in balances)
	return get_card(total, ["List", "Cmp Registration"], {"payment_status": "Unpaid"})


@frappe.whitelist(methods=["POST"])
def get_refunds_card(filters: str | list | dict | None = None) -> dict:
	"""The credit of the accounts that have a cancelled registration which waits for its money back."""
	check_reader()
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"payment_status": REFUND_DUE},
		fields=["household", "sponsor", "amount_due"],
	)
	total = 0.0
	for doctype, accounts in (
		(HOUSEHOLD, {row.household for row in rows if row.amount_due or not row.sponsor}),
		(ORGANIZATION, {row.sponsor for row in rows if row.sponsor and not row.amount_due}),
	):
		balances = get_balances(doctype) if accounts else {}
		total += sum(balances[name].credit for name in accounts if name in balances)
	return get_card(total, ["List", "Cmp Registration"], {"payment_status": REFUND_DUE})


def check_reader() -> None:
	require_paid()
	frappe.has_permission("Cmp Payment", "read", throw=True)


def get_card(value: float, route: list[str], route_options: dict) -> dict:
	return {
		"value": round_money(value),
		"fieldtype": "Currency",
		"route": route,
		"route_options": route_options,
	}
