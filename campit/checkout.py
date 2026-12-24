# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Paying by card: a payment waits until the gateway says that the money came."""

import frappe

from campit.cmp_camp.seats import PENDING
from campit.cmp_money.account import PAYMENT_LINKS, lock_account
from campit.cmp_money.amounts import round_money
from campit.cmp_money.doctype.cmp_payment.cmp_payment import ONLINE


def make_payment(
	account: tuple[str, str],
	amount: float,
	person: str,
	order_key: str | None = None,
	group_reservation: str | None = None,
) -> str:
	"""A payment of *amount* that waits for the card of *person*, or the one that waits for the same thing already.

	*account* is (doctype, name).
	"""
	lock_account(*account)
	doctype, name = account
	values = {
		PAYMENT_LINKS[doctype]: name,
		"amount": round_money(amount),
		"order_key": order_key,
		"group_reservation": group_reservation,
		"payment_method": ONLINE,
		"status": PENDING,
	}
	filters = {field: value or ("is", "not set") for field, value in values.items()}
	if waiting := frappe.db.get_value("Cmp Payment", filters, "name", for_update=True):
		return waiting

	payment = frappe.new_doc("Cmp Payment", person=person)
	gateway = frappe.get_cached_doc("Cmp Settings").payment_gateway
	payment.save_by_code(**values, payment_gateway=gateway)
	return payment.name
