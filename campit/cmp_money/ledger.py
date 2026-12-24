# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The entries of money of every account, split by camp week: money in is a credit, a refund a debit.

So the credits less the debits of all rows are what the camp kept of all payments.
"""

import frappe
from frappe import _

from campit.cmp_money.account import EVERY, HOUSEHOLD, ORGANIZATION, get_lines, get_payments, get_refunds
from campit.cmp_money.amounts import round_money
from campit.cmp_money.statements import split_payments


def get_rows() -> list[dict]:
	"""[{date, account, session, kind, gl_code, debit, credit, method, reference, payment}], oldest first.

	A payment is split as the account stands now. What no registration takes has no camp week.
	"""
	codes = dict(frappe.get_all("Cmp Session", fields=["name", "gl_code"], as_list=True))
	default_code = frappe.get_cached_doc("Cmp Settings").gl_code_registration
	rows = []
	for doctype, title_field in ((HOUSEHOLD, "family_name"), (ORGANIZATION, "organization_name")):
		titles = dict(frappe.get_all(doctype, fields=["name", title_field], as_list=True))
		lines = group_by_account(get_lines(doctype, EVERY))
		every_payment = get_payments(doctype, EVERY)
		refunds = get_refunds(every_payment)
		for account, payments in group_by_account(every_payment).items():
			own = lines.get(account, [])
			weeks = {line.name: line.week for line in own}
			for payment, parts in split_payments(payments, own):
				for week, day, debit, credit in split_by_week(payment, parts, weeks, refunds[payment.name]):
					rows.append(
						{
							"date": day,
							"account": titles[account],
							"session": week.title if week else "",
							"kind": _("Refund") if debit else _("Payment"),
							"gl_code": (week and codes[week.name]) or default_code,
							"debit": debit,
							"credit": credit,
							"method": _(payment.payment_method),
							"reference": payment.transaction_reference,
							"payment": payment.name,
						}
					)
	return sorted(rows, key=lambda row: (row["date"], row["payment"]))


def group_by_account(rows: list[frappe._dict]) -> dict[str, list[frappe._dict]]:
	found = {}
	for row in rows:
		found.setdefault(row.account, []).append(row)
	return found


def split_by_week(
	payment: frappe._dict, parts: dict, weeks: dict, refunds: list[frappe._dict]
) -> list[tuple]:
	"""(camp week or None, day, debit, credit) of one payment. What was refunded came in with its first part."""
	amounts = [(weeks[name], part) for name, part in parts.items()]
	if rest := round_money(payment.money - sum(parts.values())):
		amounts.append((None, rest))
	first, amount = amounts[0] if amounts else (None, 0)
	amounts[:1] = [(first, round_money(amount + payment.refund_amount))]
	return [
		*((week, payment.received_on, 0, amount) for week, amount in amounts),
		*((first, refund.refunded_on, refund.amount, 0) for refund in refunds),
	]
