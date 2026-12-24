# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whether the camp takes money: Free (the default), Pay at Camp or Online. Every money tool asks here."""

import frappe
from frappe import _
from frappe.utils import get_link_to_form

FREE = "Free"
PAY_AT_CAMP = "Pay at Camp"
ONLINE = "Online"
# Stripe charges 100 times the amount, which is wrong for a currency that is not counted in hundredths.
# https://docs.stripe.com/currencies#special-cases
NOT_IN_HUNDREDTHS = frozenset(
	"BIF CLP DJF GNF JPY KMF KRW MGA PYG RWF UGX VND VUV XAF XOF XPF BHD IQD JOD KWD LYD OMR TND".split()
)


def get_payment_mode() -> str:
	return frappe.get_cached_doc("Cmp Settings").payment_mode or FREE


def is_paid() -> bool:
	"""True when families pay for camp, at camp or online."""
	return get_payment_mode() != FREE


def is_online() -> bool:
	"""True in the mode in which families pay by card."""
	return get_payment_mode() == ONLINE


def can_pay_online() -> bool:
	"""True when families pay by card and the camp has set up all that this needs."""
	return is_online() and not get_card_problem()


def get_card_problem() -> str | None:
	"""A sentence with safe HTML about what the camp must change before a family can pay by card, or None."""
	settings = get_link_to_form("Cmp Settings", "Cmp Settings", _("Camp Settings"))
	gateway = frappe.get_cached_doc("Cmp Settings").payment_gateway
	if not gateway:
		return _("Families pay online. Choose a Payment Gateway in {0}.").format(settings)
	if frappe.get_cached_value("Payment Gateway", gateway, "gateway_settings") == "Braintree Settings":
		# Its checkout page reads the Payment Request of ERPNext.
		return _("Braintree can't take payments for camp. Choose another Payment Gateway in {0}.").format(
			settings
		)
	currency = frappe.db.get_default("currency")
	if not currency or currency in NOT_IN_HUNDREDTHS:
		return _("Families can't pay by card in the currency of this site. Choose {0} in {1}.").format(
			_(PAY_AT_CAMP), settings
		)
	return None


def get_test_gateways() -> list[str]:
	"""The payment gateways on this site that take test cards, so that no money comes in."""
	keys = {"publishable_key": ("like", "pk_test%")}
	gateways = [f"Stripe-{name}" for name in frappe.get_all("Stripe Settings", filters=keys, pluck="name")]
	if frappe.db.get_single_value("PayPal Settings", "paypal_sandbox"):
		gateways.append("PayPal")
	return gateways


def require_paid() -> None:
	"""Refuse a money method or report while camp is free."""
	if not is_paid():
		frappe.throw(_("Camp is free, so there is no money here. A camp manager can turn payments on."))
