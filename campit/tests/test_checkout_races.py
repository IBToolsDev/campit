# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A charge, the hourly job, a new checkout and the end of a hold at the same moment, each with its own connection.

These tests store real records and delete them at the end.
"""

from collections.abc import Callable

import frappe
from frappe.utils import add_to_date, now_datetime

from campit.checkout import reconcile_payments, start_checkout
from campit.cmp_camp.seats import lock_orders, refresh_waitlists
from campit.orders import place_order
from campit.setup.sample_data import delete_documents
from campit.tests.money import GATEWAY, change_settings
from campit.tests.payment_gateway import CHECKOUT_URL, mock_gateway
from campit.tests.test_checkout import log_charge
from campit.tests.test_order_races import STRICT, RaceTestCase, run_at_once


class TestCheckoutRaces(RaceTestCase):
	def setUp(self):
		super().setUp()
		self.gateway = self.enterContext(mock_gateway())
		self.had_currency = bool(frappe.db.get_default("currency"))
		if not self.had_currency:
			frappe.db.set_default("currency", "USD")
		if not frappe.db.exists("Payment Gateway", GATEWAY):
			frappe.get_doc({"doctype": "Payment Gateway", "gateway": GATEWAY}).insert()
		change_settings(payment_mode="Online", payment_gateway=GATEWAY)

	def delete_all(self):
		frappe.db.rollback()
		payments = {"household": ("in", self.households)}
		names = frappe.get_all("Cmp Payment", filters=payments, pluck="name")
		delete_documents(
			"Integration Request", {"reference_doctype": "Cmp Payment", "reference_docname": ("in", names)}
		)
		delete_documents("Cmp Payment", payments)
		frappe.db.commit()
		super().delete_all()
		change_settings(payment_mode="Free", payment_gateway=None)
		delete_documents("Payment Gateway", {"name": GATEWAY})
		if not self.had_currency:
			frappe.db.set_default("currency", None)
		frappe.db.commit()

	def make_order(self) -> tuple[str, str, str, str]:
		"""(login, payment, registration, camp week) of a child who waits for a payment of 300."""
		user, [child] = self.make_family("Anna")
		week = self.make_session(capacity=1, selections=[{"selection": "Camper", "price": 300}])
		line = {"attendee": child.name, "session": week.name, "selection": "Camper"}
		with self.set_user(user):
			order = place_order(
				{"lines": [line], "pay": "Full", "due_shown": 300}, frappe.generate_hash(length=32)
			)
		return user, order["payment"], order["registrations"][0]["name"], week.name

	def add_to_waitlist(self, week: str) -> str:
		user, [child] = self.make_family("Carl")
		line = {"attendee": child.name, "session": week, "selection": "Camper"}
		with self.set_user(user):
			order = place_order({"lines": [line], "due_shown": 300}, frappe.generate_hash(length=32))
		self.assertEqual(order["registrations"][0]["status"], "Waitlisted")
		return order["registrations"][0]["name"]

	def end_hold(self, registration: str) -> None:
		over = add_to_date(now_datetime(), minutes=-1)
		frappe.db.set_value("Cmp Registration", registration, "hold_expires_on", over)

	def get_statuses(self, *registrations: str) -> list[str]:
		return [frappe.db.get_value("Cmp Registration", name, "status") for name in registrations]

	def run_in_each_mode(self, test: Callable):
		for is_strict in (False, True) if frappe.db.sql("show variables like %s", STRICT) else (False,):
			with self.subTest(is_strict=is_strict):
				test(is_strict)
				frappe.db.rollback()

	def test_the_callback_and_the_job_book_a_charge_once(self):
		def book(is_strict: bool):
			_user, payment, registration, _week = self.make_order()
			log_charge(payment, 300)
			frappe.db.commit()
			self.enqueue.reset_mock()

			def call_back():
				frappe.set_user("Guest")
				return frappe.get_doc("Cmp Payment", payment).on_payment_authorized("Completed")

			results = run_at_once(call_back, reconcile_payments, call_back, is_strict=is_strict)
			frappe.db.rollback()
			self.assertEqual([result for result in results if isinstance(result, Exception)], [])
			values = frappe.db.get_value("Cmp Payment", payment, ["status", "problem"])
			self.assertEqual((values, self.get_statuses(registration)), (("Paid", None), ["Confirmed"]))
			orders = [call for call in self.enqueue.call_args_list if "order_key" in call.kwargs]
			self.assertEqual(len(orders), 1)

		self.run_in_each_mode(book)

	def test_a_late_charge_and_the_waitlist_share_no_place(self):
		def compete(is_strict: bool):
			_user, payment, registration, week = self.make_order()
			waiting = self.add_to_waitlist(week)
			self.end_hold(registration)
			log_charge(payment, 300)
			frappe.db.commit()
			results = run_at_once(
				frappe.get_doc("Cmp Payment", payment).on_payment_authorized,
				refresh_waitlists,
				is_strict=is_strict,
			)
			frappe.db.rollback()
			self.assertEqual([result for result in results if isinstance(result, Exception)], [])
			self.assertEqual(frappe.db.get_value("Cmp Payment", payment, "status"), "Paid")
			self.assertIn(
				self.get_statuses(registration, waiting),
				(["Confirmed", "Waitlisted"], ["Cancelled", "Pending"]),
			)

		self.run_in_each_mode(compete)

	def test_a_checkout_does_not_keep_a_place_that_the_job_gives_away(self):
		def compete(is_strict: bool):
			user, payment, registration, week = self.make_order()
			waiting = self.add_to_waitlist(week)
			self.end_hold(registration)
			frappe.db.commit()

			def start():
				frappe.set_user(user)
				return start_checkout(payment)

			result, _job = run_at_once(start, refresh_waitlists, is_strict=is_strict)
			frappe.db.rollback()
			self.assertIsInstance(result, frappe.ValidationError)
			refresh_waitlists()
			self.assertEqual(self.get_statuses(registration, waiting), ["Cancelled", "Pending"])

		self.run_in_each_mode(compete)

	def test_two_taps_open_one_checkout_for_a_new_amount(self):
		user, payment, _registration, _week = self.make_order()
		frappe.get_doc("Cmp Payment", payment).db_set("amount", 500)
		frappe.db.commit()

		def start():
			frappe.set_user(user)
			return start_checkout(payment)["url"]

		results = run_at_once(start, start)
		frappe.db.rollback()
		self.assertIn(CHECKOUT_URL, results)
		household = frappe.db.get_value("Cmp Payment", payment, "household")
		waiting = {"household": household, "status": "Pending"}
		self.assertEqual(frappe.get_all("Cmp Payment", filters=waiting, pluck="amount"), [300])

	def test_others_go_on_while_the_gateway_answers(self):
		user, payment, _registration, _week = self.make_order()
		frappe.db.commit()
		results = []
		self.gateway.get_payment_url.side_effect = lambda **_asked: results.extend(run_at_once(lock_orders))
		with self.set_user(user):
			start_checkout(payment)
		self.assertEqual(results, [None])
