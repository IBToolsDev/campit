# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What an account paid for, payment by payment, and the printed statement of an account."""

from collections.abc import Iterator

import frappe
from frappe import _
from frappe.utils import fmt_money, formatdate

from campit.cmp_camp.derived import ADULT
from campit.cmp_camp.household import get_person, members
from campit.cmp_money.account import HOUSEHOLD, ORGANIZATION, get_balance, get_entries, share_out
from campit.cmp_money.amounts import round_money
from campit.payment_mode import require_paid
from campit.web_app import get_camp


def split_payments(
	payments: list[frappe._dict], lines: list[frappe._dict]
) -> Iterator[tuple[frappe._dict, dict[str, float]]]:
	"""(payment, {name of a line: what this payment covers of it}) for the *payments* of one account.

	A payment fills what those before it left open, so its part is what it adds to them. What no line takes is
	the credit.
	"""
	covered = share_out([], lines)
	for number, payment in enumerate(payments, start=1):
		now = share_out(payments[:number], lines)
		parts = {name: round_money(now[name] - covered[name]) for name in now}
		yield payment, {name: part for name, part in parts.items() if part}
		covered = now


def get_camp_statement(doctype: str, name: str) -> dict:
	"""What the statement of an account prints: {camp, phone, entries, balance, credit}. A print format calls it.

	Frappe lets whoever reads a household print it, so this checks who may see its money.
	"""
	require_paid()
	check_reader(doctype, name)
	balance = get_balance(doctype, name)
	currency = frappe.db.get_default("currency")
	entries = [
		{
			"date": formatdate(entry.date),
			"kind": _(entry.kind),
			"description": entry.description,
			"amount": fmt_money(entry.amount, currency=currency),
			"balance": fmt_money(entry.balance, currency=currency),
		}
		for entry in get_entries(doctype, name)
	]
	return {
		"camp": get_camp()["name"],
		"phone": frappe.get_cached_doc("Cmp Settings").phone,
		"entries": entries,
		"balance": fmt_money(balance.balance, currency=currency),
		"credit": fmt_money(balance.credit, currency=currency) if balance.credit else None,
	}


def check_reader(doctype: str, name: str) -> None:
	"""The office that reads payments, an Adult of the household, or the leader of a group of the organization."""
	if frappe.has_permission("Cmp Payment", "read"):
		return
	person = get_person(frappe.session.user)
	if person and doctype == HOUSEHOLD and person in members(name, [ADULT]):
		return
	leads = {"organization": name, "leader": person}
	if person and doctype == ORGANIZATION and frappe.db.exists("Cmp Group Reservation", leads):
		return
	frappe.throw(_("You may not see this statement."), frappe.PermissionError)
