# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A family that has paid for one camper registers another one by card: whose money is whose."""

import frappe

from campit.account_page import get_placed_order, pay
from campit.checkout import confirm_payment
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DESK
from campit.cmp_camp.seats import promote_waitlist
from campit.cmp_money.account import HOUSEHOLD, allocate
from campit.tests.money import MoneyTestCase
from campit.tests.test_checkout import CheckoutTestCase, log_charge
from campit.tests.test_orders import make_line

UNPAID_DEPOSIT = ("Pending", 0, "Unpaid")
PAID_DEPOSIT = ("Confirmed", 100, "Unpaid")
PAID = ("Confirmed", 300, "Paid")


class TestPaidPlaces(CheckoutTestCase):
	"""Camp weeks of 300 with a deposit of 100."""

	def pay_by_card(self, payment: str) -> float:
		amount = frappe.db.get_value("Cmp Payment", payment, "amount")
		log_charge(payment, amount)
		confirm_payment(payment)
		return amount

	def pay_account(self, amount: str) -> float:
		with self.set_user(self.user):
			payment = pay(amount)["payment"]
		return self.pay_by_card(payment)

	def order_one(self, attendee, week, pay: str = "Deposit") -> tuple[str, str]:
		"""(registration, payment) of an order for one camper."""
		order = self.order(make_line(attendee, week), pay=pay)
		return order["registrations"][0]["name"], order["payment"]

	def register_anna(self) -> str:
		"""Her deposit is paid with the order, and the rest in Account."""
		anna, payment = self.order_one(self.anna, self.week)
		self.assertEqual((self.pay_by_card(payment), self.pay_account("Balance")), (100, 200))
		self.assertEqual(self.get_money(anna), PAID)
		return anna

	def test_a_held_place_takes_no_money_from_a_camper_who_is_paid(self):
		anna = self.register_anna()
		quote = self.quote(make_line(self.ben, self.week))
		self.assertEqual((quote["due_today"], quote["credit"]), (100, 0))
		ben, payment = self.order_one(self.ben, self.week)
		self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID, UNPAID_DEPOSIT])

		self.start(payment)
		self.assertEqual(self.get_asked()["amount"], 100)
		self.pay_by_card(payment)
		self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID, PAID_DEPOSIT])
		# The place stays the one that came later, also when it is no longer held.
		allocate(HOUSEHOLD, self.household.name)
		self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID, PAID_DEPOSIT])
		self.assertEqual(self.pay_account("Balance"), 200)
		self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID, PAID])

	def test_the_checkout_asks_for_what_the_page_promised(self):
		anna = self.register_anna()
		ben, payment = self.order_one(self.ben, self.week, pay="Full")
		self.start(payment)
		self.assertEqual((self.get_asked()["amount"], self.get_asked()["reference_docname"]), (300, payment))
		self.pay_by_card(payment)
		self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID, PAID])
		self.assertEqual(self.get_totals(), (0, 0))

	def test_a_check_and_an_earlier_camp_week_change_nothing(self):
		later = self.make_week(300, 60, deposit_amount=100)
		anna, payment = self.order_one(self.anna, later)
		self.pay_by_card(payment)
		self.pay(200)
		early, payment = self.order_one(self.anna, self.week)
		self.assertEqual([self.get_money(name) for name in (anna, early)], [PAID, UNPAID_DEPOSIT])
		self.pay_by_card(payment)
		allocate(HOUSEHOLD, self.household.name)
		self.assertEqual([self.get_money(name) for name in (anna, early)], [PAID, PAID_DEPOSIT])

	def test_a_place_from_the_waitlist_takes_nothing_from_its_own_order(self):
		week = self.make_week(300, 40, capacity=1, deposit_amount=100)
		order = self.order(make_line(self.anna, week), make_line(self.ben, week), pay="Full")
		anna, ben = (row["name"] for row in order["registrations"])
		self.assertEqual(self.pay_by_card(order["payment"]), 300)
		self.assertEqual([self.get_money(name)[0] for name in (anna, ben)], ["Confirmed", "Waitlisted"])

		week.reload().db_set("capacity", 2)
		promote_waitlist(week.name)
		self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID, UNPAID_DEPOSIT])

	def test_credit_pays_for_new_places_in_turn(self):
		self.pay(350)
		later = self.make_week(300, 60, deposit_amount=100)
		anna, payment = self.order_one(self.anna, later)
		self.assertIsNone(payment)
		self.assertEqual(self.get_money(anna), PAID)

		quote = self.quote(make_line(self.anna, self.week), make_line(self.ben, self.week))
		self.assertEqual((quote["due_today"], quote["credit"]), (200, 50))
		order = self.order(make_line(self.anna, self.week), make_line(self.ben, self.week), pay="Deposit")
		self.start(order["payment"])
		self.assertEqual(self.get_asked()["amount"], 150)
		self.pay_by_card(order["payment"])
		places = [row["name"] for row in order["registrations"]]
		self.assertEqual(
			[self.get_money(name) for name in (anna, *places)], [PAID, PAID_DEPOSIT, PAID_DEPOSIT]
		)

	def test_money_that_comes_while_a_place_is_held_pays_its_deposit_first(self):
		anna, payment = self.order_one(self.anna, self.week)
		self.pay_by_card(payment)
		for pay_deposit in (lambda: self.pay_account("Due"), lambda: self.pay(100)):
			with self.subTest():
				frappe.db.savepoint("held")
				ben, _payment = self.order_one(self.ben, self.week)
				pay_deposit()
				self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID_DEPOSIT, PAID_DEPOSIT])
				frappe.db.rollback(save_point="held")

	def test_what_was_paid_for_a_lost_place_counts_when_it_comes_back(self):
		anna, payment = self.order_one(self.anna, self.week)
		self.pay_by_card(payment)
		ben, payment = self.order_one(self.ben, self.week)
		self.let_time_run_out(ben)
		carl = self.register_carl(source=DESK)
		self.pay_by_card(payment)
		self.assertEqual(self.get_money(ben)[0], "Cancelled")

		carl.reload().cancel("Sick")
		frappe.get_doc("Cmp Registration", ben).reinstate()
		self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID_DEPOSIT, PAID_DEPOSIT])


class TestPayingAtCamp(MoneyTestCase):
	def test_who_registers_later_owes_a_fee_only_for_their_own_money(self):
		week = self.make_week(300, deposit_amount=100, cancellation_fee=50)
		anna = self.order(make_line(self.anna, week))["registrations"][0]["name"]
		self.pay(300)
		order = self.order(make_line(self.ben, week))
		ben = order["registrations"][0]["name"]
		self.assertEqual([self.get_money(name) for name in (anna, ben)], [PAID, ("Confirmed", 0, "Unpaid")])
		with self.set_user(self.user):
			placed = get_placed_order(order["order_key"])
		self.assertEqual((placed["paid"], placed["pay_now"], placed["is_due_now"]), (0, 100, True))

		frappe.get_doc("Cmp Registration", ben).cancel("Sick")
		self.assertEqual((self.get_money(anna), self.get_totals()), (PAID, (0, 0)))
