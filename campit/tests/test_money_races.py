# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Money and places that change at the same moment, each with its own connection to the database.

These tests store real records and delete them at the end.
"""

from functools import partial

import frappe

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_money.account import HOUSEHOLD, get_balance
from campit.orders import place_order, retry_when_busy
from campit.setup.sample_data import delete_documents
from campit.tests.money import GATEWAY, change_settings
from campit.tests.test_navigation import set_payment_mode
from campit.tests.test_order_races import RaceTestCase, run_at_once


class MoneyRaceTestCase(RaceTestCase):
	mode = "Pay at Camp"

	def setUp(self):
		self.addCleanup(self.make_free)
		super().setUp()
		self.had_currency = bool(frappe.db.get_default("currency"))
		if not self.had_currency:
			# Frappe's setup wizard sets it, and a test site often never ran it.
			frappe.db.set_default("currency", "USD")
		if self.mode == "Online" and not frappe.db.exists("Payment Gateway", GATEWAY):
			frappe.get_doc({"doctype": "Payment Gateway", "gateway": GATEWAY}).insert()
		change_settings(payment_mode=self.mode, payment_gateway=GATEWAY if self.mode == "Online" else None)
		frappe.db.commit()

	def make_free(self):
		set_payment_mode("Free")
		if not self.had_currency:
			frappe.db.set_default("currency", None)
		frappe.db.commit()

	def delete_all(self):
		frappe.db.rollback()
		delete_documents("Cmp Payment", {"household": ("in", self.households)})
		frappe.db.commit()
		super().delete_all()

	def run_at_once(self, *calls, is_strict: bool) -> list:
		"""Like the methods that the app calls, which start over when the database stops them."""
		frappe.db.commit()
		results = run_at_once(*(retry_when_busy(call) for call in calls), is_strict=is_strict)
		frappe.db.rollback()
		return results

	def make_week(self, **values):
		return self.make_session(selections=[{"selection": "Camper", "price": 300}], **values)

	def record_check(self, amount: float) -> str:
		payment = {"doctype": "Cmp Payment", "household": self.households[-1], "payment_method": "Check"}
		return frappe.get_doc({**payment, "amount": amount}).insert().name

	def get_rows(self, week) -> list[tuple]:
		fields = ["status", "amount_paid", "payment_status", "cancellation_fee"]
		return frappe.get_all("Cmp Registration", {"event": week.name}, fields, order_by="name", as_list=True)

	def assert_balance(self, **values):
		balance = get_balance(HOUSEHOLD, self.households[-1])
		self.assertEqual({key: balance[key] for key in values}, values)


class TestPayAtCamp(MoneyRaceTestCase):
	def test_two_checks_of_one_family_both_count(self):
		def run(is_strict: bool):
			_user, children = self.make_family("Anna", "Ben")
			week = self.make_week()
			for child in children:
				make_registration(week, child)
			results = self.run_at_once(
				partial(self.record_check, 400), partial(self.record_check, 200), is_strict=is_strict
			)
			self.assertTrue(all(isinstance(result, str) for result in results), results)
			self.assertEqual(self.get_rows(week), ((("Confirmed", 300, "Paid", 0),) * 2))
			self.assert_balance(paid=600, balance=0, credit=0)

		self.run_in_each_mode(run)

	def test_a_check_and_a_cancellation_lose_no_money(self):
		def run(is_strict: bool):
			_user, [anna] = self.make_family("Anna")
			week = self.make_week(cancellation_fee=50)
			registration = make_registration(week, anna).name

			def cancel():
				frappe.get_doc("Cmp Registration", registration).cancel("Sick")

			check, cancelled = self.run_at_once(partial(self.record_check, 300), cancel, is_strict=is_strict)
			self.assertIsInstance(check, str)
			self.assertIsNone(cancelled)
			# The camp keeps the fee only when the check was the first.
			[(status, paid, payment_status, fee)] = self.get_rows(week)
			self.assertEqual((status, payment_status, paid), ("Cancelled", "Refund Due", fee))
			self.assertIn(fee, (0, 50))
			self.assert_balance(paid=300, credit=300 - fee)

		self.run_in_each_mode(run)


class TestOnline(MoneyRaceTestCase):
	mode = "Online"

	def test_an_order_comes_while_the_first_one_is_paid(self):
		def run(is_strict: bool):
			user, children = self.make_family("Anna", "Ben")
			week = self.make_week()

			def order(child) -> dict:
				frappe.set_user(user)
				line = {"attendee": child.name, "session": week.name, "selection": "Camper"}
				cart = {"lines": [line], "due_shown": 300, "pay": "Full"}
				return place_order(cart, frappe.generate_hash(length=32))

			with self.set_user(user):
				first = order(children[0])

			def pay():
				frappe.get_doc("Cmp Payment", first["payment"], for_update=True).save_by_code(status="Paid")

			_nothing, second = self.run_at_once(pay, partial(order, children[1]), is_strict=is_strict)
			self.assertIsInstance(second, dict, second)
			self.assertNotEqual(second["payment"], first["payment"])
			self.assertEqual(
				self.get_rows(week), (("Confirmed", 300, "Paid", 0), ("Pending", 0, "Unpaid", 0))
			)
			self.assert_balance(owed=600, paid=300, balance=300)
			self.assertEqual(
				frappe.db.get_value("Cmp Payment", second["payment"], ["status", "amount"]), ("Pending", 300)
			)

		self.run_in_each_mode(run)
