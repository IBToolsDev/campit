# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whether the camp takes money: Free (the default), Pay at Camp or Online. Every money tool asks here."""

import frappe
from frappe import _

FREE = "Free"
PAY_AT_CAMP = "Pay at Camp"
ONLINE = "Online"


def get_payment_mode() -> str:
	return frappe.get_cached_doc("Cmp Settings").payment_mode or FREE


def is_paid() -> bool:
	"""True when families pay for camp, at camp or online."""
	return get_payment_mode() != FREE


def is_online() -> bool:
	"""True in the mode in which families pay by card."""
	return get_payment_mode() == ONLINE


def can_pay_online() -> bool:
	"""True when families pay by card and the camp has chosen who takes the cards."""
	return is_online() and bool(frappe.get_cached_doc("Cmp Settings").payment_gateway)


def require_paid() -> None:
	"""Refuse a money method or report while camp is free."""
	if not is_paid():
		frappe.throw(_("Camp is free, so there is no money here. A camp manager can turn payments on."))
