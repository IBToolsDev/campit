# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The money at the gate: only a Camp Manager of a camp that takes money reads what a family owes and records what it
brings, and no tap stores it twice.
"""

from unittest.mock import patch

import frappe
from frappe.model.document import Document
from frappe.utils import add_to_date, get_datetime, getdate, now_datetime

from campit.arrive import find_arrivals, record_payment
from campit.checkout import make_payment
from campit.cmp_money.account import HOUSEHOLD, get_balance
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, NURSE
from campit.payment_mode import FREE, ONLINE, PAY_AT_CAMP
from campit.staff_app import get_staff_app
from campit.tests.money import keep_currency, take_payments
from campit.tests.people import make_household, make_person, make_user
from campit.tests.reads import answer
from campit.tests.test_arrive import NOT_FOUND, ONLY_A_MANAGER, GateTestCase
from campit.tests.test_navigation import keep_payment_mode

CARD = {"kind", "key", "title", "people", "code"}


class TestMoneyAtTheGate(GateTestCase):
	"""The family owes 150 for Ben and 87.5 for Mia."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		keep_currency(cls)

	def setUp(self):
		super().setUp()
		keep_payment_mode(self)
		take_payments(PAY_AT_CAMP)
		self.charge(self.bens, 150)
		self.charge(self.mias, 87.5)

	def charge(self, registration: Document, amount: float) -> None:
		registration.db_set({"price": amount, "amount_due": amount, "payment_status": "Unpaid"})

	def pay(self, amount: float, seen: float = 237.5, method: str = "Cash", **values) -> None:
		household = values.pop("household", self.home)
		user = self.users[values.pop("user", DIRECTOR)]
		self.call(user, record_payment, household, amount, method, seen, **values)

	def get_payments(self) -> list[float]:
		return frappe.get_all("Cmp Payment", {"household": self.home}, pluck="amount", order_by="creation")

	def get_status(self, registration: Document) -> tuple:
		fields = ["status", "amount_paid", "payment_status"]
		return frappe.db.get_value("Cmp Registration", registration.name, fields)

	def test_only_a_camp_manager_reads_what_the_family_owes(self):
		for mode in (PAY_AT_CAMP, ONLINE):
			with self.subTest(mode):
				take_payments(mode)
				card = self.get_card("Ben", DIRECTOR)
				self.assertEqual(
					card["account"], {"household": self.home, "balance": 237.5, "card_since": None}
				)
				self.assertEqual(card.keys(), {*CARD, "account"})

				for values in ({"search": "Ben"}, {"pass_key": self.bens.pass_key}, {}):
					text = answer(lambda values=values: self.call(self.users[GATE], find_arrivals, **values))
					for word in ("account", "balance", "237", "150", "87.5", "Unpaid"):
						self.assertNotIn(word, text)
				self.assertEqual(self.get_card("Ben").keys(), CARD)

	def test_a_free_camp_has_no_word_of_money(self):
		# A camp with open accounts can't become free, and a price that is left somewhere shows nothing.
		self.charge(self.bens, 0)
		self.charge(self.mias, 0)
		take_payments(FREE)
		self.charge(self.bens, 237.5)
		for user in (GATE, DIRECTOR):
			self.assertEqual(self.get_card("Ben", user).keys(), CARD)
		with self.assertRaisesRegex(frappe.ValidationError, "Camp is free"):
			self.pay(237.5)
		self.assertEqual(self.get_payments(), [])

	def test_nobody_but_a_camp_manager_records_a_payment(self):
		self.assert_only((GATE, DIRECTOR), record_payment, self.home, 10, "Cash", 237.5)
		self.assert_refused(self.users[GATE], ONLY_A_MANAGER, record_payment, self.home, 10, "Cash", 237.5)
		# The office of the treasurer records it on the page of the household, and has no job at the gate.
		treasurer = make_user("Camp Treasurer")
		with self.assertRaises(frappe.PermissionError):
			self.call(treasurer, record_payment, self.home, 10, "Cash", 237.5)
		self.assertEqual(self.get_payments(), [])

	def test_what_the_family_brings_is_on_its_account(self):
		for mode in (PAY_AT_CAMP, ONLINE):
			with self.subTest(mode), patch("frappe.enqueue") as enqueue:
				frappe.db.savepoint("campit_pay")
				take_payments(mode)
				self.pay(237.5, method="Check", transaction_reference=" 1041 ")

				payment = frappe.get_last_doc("Cmp Payment", {"household": self.home})
				self.assertEqual(
					(payment.status, payment.payment_method, payment.transaction_reference, payment.person),
					("Paid", "Check", "1041", self.lea.name),
				)
				self.assertEqual(
					(payment.received_by, payment.received_on), (self.users[DIRECTOR], getdate())
				)
				for registration, amount in ((self.bens, 150), (self.mias, 87.5)):
					self.assertEqual(self.get_status(registration), ("Confirmed", amount, "Paid"))
				receipts = [call for call in enqueue.call_args_list if call.kwargs.get("payment")]
				self.assertEqual([call.kwargs["payment"] for call in receipts], [payment.name])
				self.assertEqual(self.get_card("Ben", DIRECTOR).keys(), CARD)
				frappe.db.rollback(save_point="campit_pay")

	def test_a_card_payment_that_has_not_come_yet(self):
		take_payments(ONLINE)

		def read():
			return self.get_card("Ben", DIRECTOR)["account"]["card_since"]

		self.assertIsNone(read())
		payment = frappe.get_doc("Cmp Payment", make_payment((HOUSEHOLD, self.home), 100, None))
		self.assertEqual(read(), get_datetime(payment.creation))
		payment.db_set("creation", add_to_date(now_datetime(), hours=-2))
		self.assertIsNone(read(), "They gave it up long ago")

	def test_a_second_tap_stores_nothing(self):
		self.pay(100)
		with self.assertRaisesRegex(frappe.ValidationError, r"Still to pay now: \$137\.50\."):
			self.pay(100)
		self.pay(137.5, seen=137.5)
		with self.assertRaisesRegex(frappe.ValidationError, r"Still to pay now: \$0\.00\."):
			self.pay(137.5, seen=137.5)
		# Nothing is owed any more, and so nothing can be right.
		self.assertRaises(frappe.ValidationError, self.pay, 137.5, seen=0)
		self.assertEqual(self.get_payments(), [100, 137.5])

	def test_a_check_for_more_becomes_credit(self):
		self.pay(300, method="Check")
		self.assertEqual(get_balance(HOUSEHOLD, self.home).credit, 62.5)

	def test_a_held_place_is_confirmed_by_the_money(self):
		take_payments(ONLINE)
		self.bens.db_set({"status": "Pending", "hold_expires_on": add_to_date(now_datetime(), minutes=20)})
		self.assertEqual(self.get_person(self.bens, DIRECTOR)["why"], "This place waits for the payment.")
		self.pay(237.5)
		self.assertEqual(self.get_status(self.bens), ("Confirmed", 150, "Paid"))
		self.assertEqual(self.get_names(self.arrive(self.bens)), [self.bens.name])

	def test_what_is_no_payment_of_this_card(self):
		later = make_household("Later", {make_person("Jotham", 12).name: "Child"}).name
		jotham = frappe.get_doc("Cmp Person", {"family": later})
		self.charge(self.register(jotham, self.make_running_week("Canoe Trip", 3, 6)), 237.5)
		# Micah is on the staff here, and a card of the staff has no account.
		staff = make_household("Staff", {self.people[COUNSELOR].name: "Adult"}).name
		self.place.db_set("household", staff)
		for household in (later, staff, "CHH-999999", ""):
			with self.subTest(household):
				values = (household, 10, "Cash", 237.5)
				self.assert_refused(self.users[DIRECTOR], NOT_FOUND, record_payment, *values)

		for amount, method in (
			(0, "Cash"),
			(-5, "Cash"),
			(float("nan"), "Cash"),
			(10, "Online"),
			(10, "Shells"),
		):
			with self.subTest(amount=amount, method=method):
				self.assertRaises(frappe.ValidationError, self.pay, amount, method=method)
		for seen in (0, -1, 237.4, float("nan"), float("inf")):
			with self.subTest(seen=seen):
				self.assertRaises(frappe.ValidationError, self.pay, 10, seen=seen)
		self.assertEqual(frappe.db.count("Cmp Payment", {"household": ("in", (self.home, later, staff))}), 0)

	def test_a_balance_stops_nobody(self):
		self.assertEqual(self.get_names(self.arrive(self.bens)), [self.bens.name])

	def test_the_other_jobs_read_no_word_of_it(self):
		for job in (COUNSELOR, GATE, NURSE):
			with self.subTest(job):
				text = answer(lambda job=job: self.call(self.users[job], get_staff_app))
				for word in ("balance", "237.5", "amount"):
					self.assertNotIn(word, text)
