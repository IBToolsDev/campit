# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Paying one order by card, for whoever made it: the way to pay of someone who does not see the account."""

import frappe

from campit.account_page import get_placed_order, pay_order
from campit.checkout import confirm_payment
from campit.cmp_camp.seats import promote_waitlist
from campit.home import get_home
from campit.tests.people import make_person, make_user
from campit.tests.test_checkout import CheckoutTestCase, log_charge
from campit.tests.test_orders import make_line


class TestPayOrder(CheckoutTestCase):
	"""Camp weeks of 300 with a deposit of 100."""

	def setUp(self):
		super().setUp()
		self.paul = self.add_adult("Paul", 30, "Other Adult")

	def add_adult(self, name: str, age: int, role: str):
		"""Someone of the household with a user, who does not see its account."""
		person = make_person(name, age, user=make_user("Camp Family"))
		self.household.reload().append("members", {"member": person.name, "household_role": role})
		self.household.save()
		return person

	def order_one(self, person, week, user: str | None = None, **cart) -> tuple[str, str]:
		"""(order key, registration) of an order of *person* for themselves."""
		order = self.order(make_line(person, week), user=user or person.user, **cart)
		return order["order_key"], order["registrations"][0]["name"]

	def read(self, order_key: str, user: str) -> dict:
		with self.set_user(user):
			return get_placed_order(order_key)

	def pay_as(self, user: str, order_key: str) -> str:
		with self.set_user(user):
			return pay_order(order_key)["payment"]

	def pay_by_card(self, order_key: str, user: str) -> float:
		"""The whole way: the button on Done, the card, and the callback. Returns what the button said."""
		amount = self.read(order_key, user)["payment"]["amount"]
		self.start(self.pay_as(user, order_key), user)
		self.assertEqual(self.get_asked()["amount"], amount)
		payment = self.get_asked()["reference_docname"]
		log_charge(payment, amount)
		confirm_payment(payment)
		return amount

	def give_place(self, how: str, person) -> tuple[str, str]:
		"""An order of *person* that gets its place later, by one of the three ways to that."""
		if how == "approval":
			week = self.make_week(300, 60, deposit_amount=100, sign_up_requires_approval=1)
			order_key, name = self.order_one(person, week)
			frappe.get_doc("Cmp Registration", name).approve()
		elif how == "waitlist":
			week = self.make_week(300, 60, deposit_amount=100, capacity=0)
			week.db_set("capacity", 1)
			self.register(week, make_person("Carl", 9), source="Office")
			order_key, name = self.order_one(person, week)
			week.reload().db_set("capacity", 2)
			promote_waitlist(week.name)
		else:
			week = self.make_week(350, 60, deposit_amount=100)
			order_key, name = self.order_one(person, week, aid={"amount": 50})
			frappe.get_doc("Cmp Registration", name).award_aid(50)
		return order_key, name

	def test_who_gets_the_place_later_pays_for_it(self):
		son = self.add_adult("Sam", 19, "Child")
		for person in (self.paul, son):
			for how in ("approval", "waitlist", "help"):
				with self.subTest(how, person=person.first_name):
					frappe.db.savepoint("place")
					order_key, name = self.give_place(how, person)
					self.assertEqual(self.get_money(name), ("Pending", 0, "Unpaid"))
					with self.set_user(person.user):
						[card] = get_home()["cards"]
					self.assertEqual(card["pay_at"], f"/register/done?order={order_key}")
					placed = self.read(order_key, person.user)
					self.assertEqual(placed["payment"], {"name": None, "amount": 100})
					# The days to pay stay, also for who goes back from the page of the card.
					self.assertFalse(placed["can_give_up"])

					self.assertEqual(self.pay_by_card(order_key, person.user), 100)
					self.assertEqual(self.get_money(name), ("Confirmed", 100, "Unpaid"))
					self.assertEqual(self.pay_by_card(order_key, person.user), 200)
					self.assertEqual(self.get_money(name), ("Confirmed", 300, "Paid"))
					self.assertIsNone(self.read(order_key, person.user)["payment"])
					self.assertRaisesRegex(
						frappe.ValidationError, "nothing to pay", self.pay_as, person.user, order_key
					)
					with self.set_user(person.user):
						self.assertIsNone(get_home()["cards"][0]["pay_at"])
					frappe.db.rollback(save_point="place")

	def test_who_sees_the_account_pays_the_rest_there(self):
		order_key, _name = self.order_one(self.anna, self.week, user=self.user, pay="Deposit")
		placed = self.read(order_key, self.user)
		self.assertEqual((placed["payment"]["amount"], placed["can_give_up"]), (100, True))
		self.assertEqual(self.pay_by_card(order_key, self.user), 100)
		placed = self.read(order_key, self.user)
		self.assertEqual((placed["still_to_pay"], placed["payment"]), (200, None))

	def test_the_button_says_what_is_open_now(self):
		week = self.make_week(300, 60)
		order_key, name = self.order_one(self.anna, week, user=self.user, pay="Full")
		self.assertEqual(self.read(order_key, self.user)["payment"]["amount"], 300)
		# The office typed in a check while the card page was open.
		self.pay(180)
		self.assertEqual(self.read(order_key, self.user)["payment"]["amount"], 120)
		self.assertEqual(self.pay_by_card(order_key, self.user), 120)
		self.assertEqual(self.get_money(name), ("Confirmed", 300, "Paid"))

	def test_someone_else_began_to_pay(self):
		order_key, _name = self.give_place("approval", self.paul)
		payment = self.pay_as(self.user, order_key)
		self.assertEqual(self.pay_as(self.paul.user, order_key), payment)
		self.assertEqual(self.read(order_key, self.paul.user)["payment"]["name"], payment)
		self.start(payment, self.paul.user)
		stranger = make_person("Lee", 40, user=make_user("Camp Family"))
		self.assertRaises(frappe.PermissionError, self.pay_as, stranger.user, order_key)
		self.assertRaises(frappe.PermissionError, self.start, payment, stranger.user)
