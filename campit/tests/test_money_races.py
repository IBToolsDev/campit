# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Money and places that change at the same moment, each with its own connection to the database.

These tests store real records and delete them at the end.
"""

from functools import partial

import frappe
from frappe.desk.form.save import savedocs
from frappe.utils import nowdate

from campit.arrive import record_payment
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_money.account import HOUSEHOLD, get_balance
from campit.orders import place_order
from campit.setup.sample_data import delete_documents
from campit.tests.money import GATEWAY, change_settings
from campit.tests.people import make_user
from campit.tests.test_navigation import keep_payment_mode
from campit.tests.test_order_races import RaceTestCase, run_at_once


class MoneyRaceTestCase(RaceTestCase):
	mode = "Pay at Camp"

	def setUp(self):
		# These run last, after the families are gone.
		self.addCleanup(frappe.db.commit)
		if not frappe.db.get_default("currency"):
			# Frappe's setup wizard sets it, and a test site often never ran it.
			self.addCleanup(frappe.db.set_default, "currency", None)
			frappe.db.set_default("currency", "USD")
		keep_payment_mode(self)
		super().setUp()
		if self.mode == "Online" and not frappe.db.exists("Payment Gateway", GATEWAY):
			frappe.get_doc({"doctype": "Payment Gateway", "gateway": GATEWAY}).insert()
		change_settings(payment_mode=self.mode, payment_gateway=GATEWAY if self.mode == "Online" else None)
		frappe.db.commit()

	def delete_all(self):
		frappe.db.rollback()
		delete_documents("Cmp Payment", {"household": ("in", self.households)})
		frappe.db.commit()
		super().delete_all()

	def run_at_once(self, *calls, **options) -> list:
		frappe.db.commit()
		results = run_at_once(*calls, **options)
		frappe.db.rollback()
		return results

	def make_week(self, **values):
		return self.make_session(selections=[{"selection": "Camper", "price": 300}], **values)

	def record_check(self, amount: float) -> str:
		payment = {"doctype": "Cmp Payment", "household": self.households[-1], "payment_method": "Check"}
		return frappe.get_doc({**payment, "amount": amount}).save().name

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

	def test_two_camp_managers_at_the_gate_take_the_money_once(self):
		"""Both saw that the family owes 300. The money of one is stored, and the other reads that it changed."""

		def run(is_strict: bool):
			_user, [anna] = self.make_family("Anna")
			week = self.make_week(
				start_date=nowdate(),
				end_date=nowdate(),
				session_type="Day Camp Week",
				health_form_needed="Not Needed",
			)
			make_registration(week, anna, override_reason="Late")
			directors = [make_user("Camp Office") for _number in range(2)]
			self.users += directors

			def record(director: str):
				frappe.set_user(director)
				record_payment(self.households[-1], 300, "Cash", 300)

			results = self.run_at_once(
				*(partial(record, director) for director in directors), is_strict=is_strict
			)
			[refusal] = [result for result in results if result]
			self.assertIn("This changed in the meantime.", str(refusal))
			self.assert_balance(paid=300, balance=0, credit=0)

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

	def test_a_camp_week_becomes_free_while_a_family_registers(self):
		def run(is_strict: bool):
			user, children = self.make_family("Anna", "Ben")
			week = self.make_week()
			make_registration(week, children[0])

			def order() -> dict:
				frappe.set_user(user)
				line = {"attendee": children[1].name, "session": week.name, "selection": "Camper"}
				return place_order({"lines": [line], "due_shown": 300}, frappe.generate_hash(length=32))

			def offer() -> int:
				return frappe.get_doc("Cmp Session", week.name).offer_it_freely()

			freed, ordered = self.run_at_once(offer, order, is_strict=is_strict, starts_over=False)
			if isinstance(ordered, frappe.ValidationError):
				# The family has not seen yet that it is free.
				self.assertIn("The price has changed", str(ordered))
			# Whoever has a place pays nothing.
			self.assertEqual(freed, 2 if isinstance(ordered, dict) else 1)
			self.assertEqual(self.get_rows(week), ((("Confirmed", 0, "", 0),) * freed))
			self.assert_balance(owed=0, balance=0)

		self.run_in_each_mode(run)

	def test_the_help_and_a_check_come_together(self):
		def run(is_strict: bool):
			_user, [anna] = self.make_family("Anna")
			week = self.make_week()
			registration = make_registration(week, anna, aid_requested=1).name
			self.assertEqual(self.get_rows(week), (("Pending", 0, "", 0),))

			def award():
				frappe.get_doc("Cmp Registration", registration).award_aid(200)

			results = self.run_at_once(
				award, partial(self.record_check, 100), is_strict=is_strict, starts_over=False
			)
			if not isinstance(results[1], str):
				# The save of a form does not start over.
				self.assert_readable(results[1])
				self.record_check(100)
			self.assertIsNone(results[0])
			self.assertEqual(self.get_rows(week), (("Confirmed", 100, "Paid", 0),))
			self.assert_balance(owed=100, paid=100, balance=0, credit=0)

		self.run_in_each_mode(run)

	def test_two_refunds_never_give_back_more_than_came_in(self):
		def run(amount: float, is_strict: bool) -> list:
			self.make_family("Anna")
			payment = self.record_check(300)

			def refund():
				frappe.get_doc("Cmp Payment", payment).record_refund(amount, "Sick")

			results = self.run_at_once(refund, refund, is_strict=is_strict, starts_over=False)
			payment = frappe.get_doc("Cmp Payment", payment)
			return [
				results.count(None),
				payment.status,
				payment.refund_amount,
				[row.amount for row in payment.refunds],
			]

		def run_both(is_strict: bool):
			self.assertEqual(run(100, is_strict), [2, "Paid", 200, [100, 100]])
			self.assert_balance(credit=100)
			self.assertEqual(run(200, is_strict), [1, "Paid", 200, [200]])
			self.assert_balance(credit=100)

		self.run_in_each_mode(run_both)

	def test_a_form_that_comes_too_late_says_so(self):
		"""The save of a form cannot start over, because it holds what the user saw and typed."""

		def run(is_strict: bool):
			_user, [anna] = self.make_family("Anna")
			week = self.make_week()
			registration = frappe.get_doc("Cmp Registration", make_registration(week, anna).name)
			payment = frappe.get_doc("Cmp Payment", self.record_check(100))
			payment.notes, registration.roommate_request = "Dropped off", "Lydia"

			def refund():
				frappe.get_doc("Cmp Payment", payment.name).record_refund(100, "Bounced")

			forms = [partial(savedocs, document.as_json(), "Save") for document in (payment, registration)]
			*saved, refunded, check = self.run_at_once(
				*forms, refund, partial(self.record_check, 200), is_strict=is_strict, starts_over=False
			)
			for result in (*saved, refunded):
				if result is not None:
					self.assert_readable(result)
			if not isinstance(check, str):
				self.assert_readable(check)
			paid = (0 if refunded is None else 100) + (200 if isinstance(check, str) else 0)
			status = "Paid" if paid == 300 else "Unpaid"
			self.assertEqual(self.get_rows(week), (("Confirmed", paid, status, 0),))
			self.assert_balance(paid=paid, balance=300 - paid, credit=0)
			stored = [
				frappe.db.get_value("Cmp Payment", payment.name, "notes"),
				frappe.db.get_value("Cmp Registration", registration.name, "roommate_request"),
			]
			typed = ("Dropped off", "Lydia")
			self.assertEqual(
				stored, [text if result is None else None for text, result in zip(typed, saved, strict=True)]
			)

		self.run_in_each_mode(run)

	def assert_readable(self, result):
		self.assertIsInstance(result, frappe.ValidationError)
		self.assertRegex(str(result), "Please try again|after you have opened it")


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
