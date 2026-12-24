# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the tests about money share: a family, a payment mode, camp weeks with a price, and payments."""

import calendar

import frappe
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_money.account import HOUSEHOLD, ORGANIZATION, get_balance
from campit.orders import get_quote
from campit.tests.test_navigation import keep_payment_mode
from campit.tests.test_orders import OrderTestCase

GATEWAY = "Campit Test Cards"
# A camp week that starts so many days from today is in another season than one of the next months.
NEXT_SEASON = 400


def change_settings(**values) -> None:
	settings = frappe.get_doc("Cmp Settings")
	settings.update(values)
	settings.save()


def keep_currency(test_class: type[IntegrationTestCase]) -> None:
	"""Give the site a currency. Frappe's setup wizard sets it, and a test site often never ran it."""
	if not frappe.db.get_default("currency"):
		test_class.addClassCleanup(frappe.db.set_default, "currency", None)
		frappe.db.set_default("currency", "USD")


def take_payments(payment_mode: str, **values) -> None:
	"""Turn on *payment_mode*, with a gateway when it is Online. The test calls `keep_payment_mode` before."""
	if not frappe.db.exists("Payment Gateway", GATEWAY):
		# A name only: no test may reach a gateway.
		frappe.get_doc({"doctype": "Payment Gateway", "gateway": GATEWAY}).insert()
	gateway = GATEWAY if payment_mode == "Online" else None
	change_settings(payment_mode=payment_mode, payment_gateway=gateway, **values)


def refund(payment: Document, amount: float, refunded_on: str | None = None) -> None:
	"""Store a refund of *payment* without what `record_refund` asks for first."""
	payment.append(
		"refunds", {"amount": amount, "refunded_on": refunded_on or nowdate(), "reason": "Left early"}
	)
	payment.save_by_code()


class MoneyTestCase(OrderTestCase):
	"""The Testfamily of `OrderTestCase` (Ruth, Anna and Ben) at a camp that takes money."""

	mode, gateway = "Pay at Camp", GATEWAY

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		keep_currency(cls)

	def setUp(self):
		super().setUp()
		keep_payment_mode(self)
		take_payments(
			self.mode,
			season_start_month=calendar.month_name[getdate().month],
			balance_due_days_before=14,
		)

	def make_week(self, price: float = 300, first: int = 30, **values) -> Document:
		"""A camp week of six days that costs *price*, and starts *first* days from today."""
		return self.make_session(first, **{"selections": [{"selection": "Camper", "price": price}], **values})

	def register(self, week: Document, attendee: Document | None = None, **values) -> Document:
		return make_registration(week, attendee or self.anna, **{"household": self.household.name, **values})

	def pay(self, amount: float, account: Document | None = None, **values) -> Document:
		"""A check of *amount* from the household, or from the organization *account*."""
		account = account or self.household
		link = {HOUSEHOLD: "household", ORGANIZATION: "organization"}[account.doctype]
		payment = frappe.new_doc("Cmp Payment")
		payment.save_by_code(
			**{link: account.name, "amount": amount, "payment_method": "Check", "status": "Paid", **values}
		)
		return payment

	def order(self, *lines: dict, **cart) -> dict:
		"""An order of a family that has seen the right total, unless *cart* has another `due_shown`."""
		if "due_shown" not in cart:
			with self.set_user(cart.get("user") or self.user):
				quote = {key: value for key, value in cart.items() if key not in ("key", "user")}
				cart["due_shown"] = get_quote({**quote, "lines": list(lines)})["due"]
		return super().order(*lines, **cart)

	def get_money(self, registration: Document | str, *fields: str) -> tuple:
		"""What is stored of *registration*: its *fields*, or its status, what was paid and the payment status."""
		name = registration if isinstance(registration, str) else registration.name
		fields = fields or ("status", "amount_paid", "payment_status")
		return tuple(frappe.db.get_value("Cmp Registration", name, fields, as_dict=True).values())

	def get_totals(self, account: Document | None = None) -> tuple[float, float]:
		"""(balance, credit) of the household, or of *account*."""
		account = account or self.household
		balance = get_balance(account.doctype, account.name)
		return balance.balance, balance.credit
