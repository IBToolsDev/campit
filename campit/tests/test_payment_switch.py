# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Turning payments on and off: no money disappears behind Free, and nobody waits for a payment that can't come."""

import frappe
from frappe.utils import nowdate

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_organization
from campit.cmp_camp.readiness import DEPOSIT, get_all_items, get_rows
from campit.cmp_camp.required_forms import DONE
from campit.cmp_money.account import HOUSEHOLD
from campit.home import get_home
from campit.setup import sample_data
from campit.tests.money import MoneyTestCase, change_settings, refund
from campit.tests.test_orders import make_key, make_line


class SwitchTestCase(MoneyTestCase):
	def setUp(self):
		super().setUp()
		# An account that another test leaves open would count here.
		frappe.db.savepoint("switch_test")
		self.addCleanup(frappe.db.rollback, save_point="switch_test")


class TestFree(SwitchTestCase):
	def refuse(self) -> str:
		"""The sentences of the refusal to make camp free."""
		frappe.clear_messages()
		with self.assertRaises(frappe.ValidationError):
			change_settings(payment_mode="Free")
		self.assertEqual(frappe.db.get_single_value("Cmp Settings", "payment_mode"), self.mode)
		return str(frappe.get_message_log())

	def test_an_open_account_is_named(self):
		registration, church = self.register(self.make_week(300)), make_organization()
		self.pay(50, church)
		sentences = self.refuse()
		for words in ("Testfamily", "300.00 still to pay", "Hill Chapel", "50.00 paid too much"):
			self.assertIn(words, sentences)
		self.assertIn(self.household.name, sentences)

		self.pay(300)
		refund(frappe.get_last_doc("Cmp Payment", {"organization": church.name}), 50)
		change_settings(payment_mode="Free")
		self.assertEqual(self.get_money(registration), ("Confirmed", 300, "Paid"))

	def test_a_payment_that_may_still_come_is_named(self):
		self.pay(50, status="Pending", payment_method="Online")
		self.assertIn("a card payment has not come in yet", self.refuse())

	def test_the_message_names_twenty_accounts_and_counts_the_others(self):
		for number in range(23):
			self.pay(5, make_organization(f"Church {number:02}"))
		sentences = self.refuse()
		self.assertIn("Church 19", sentences)
		self.assertNotIn("Church 20", sentences)
		self.assertIn("And 3 more.", sentences)

	def test_what_changed_while_camp_was_free_is_right_once_it_is_not(self):
		registration = self.register(self.make_week(300))
		self.pay(300)
		change_settings(payment_mode="Free")
		registration.reload().cancel("Sick")
		change_settings(payment_mode="Pay at Camp")
		self.assertEqual(self.get_money(registration), ("Cancelled", 0, "Refund Due"))
		self.assertEqual(self.get_totals(), (0, 300))

	def test_who_gets_a_place_while_camp_is_free_owes_nothing_for_it_later(self):
		week = self.make_week(300, capacity=1, items=[{"item": "Before Care", "price": 20}])
		first = self.register(week)
		waits_for_place = self.register(week, self.ben, items=[{"item": "Before Care", "my_quantity": 1}])
		asks = self.register(self.make_week(300, 50, sign_up_requires_approval=1))
		asks.save_by_code(sponsor=make_organization().name, aid_requested=1)
		cancelled = self.register(self.make_week(300, 60))
		cancelled.cancel("Sick")
		self.pay(300)

		change_settings(payment_mode="Free")
		first.reload().cancel("Sick")
		asks.reload().approve()
		cancelled.reload().reinstate()
		change_settings(payment_mode="Pay at Camp")
		for registration in (waits_for_place, asks, cancelled):
			registration.reload().notes = "Called on Monday"
			registration.save()
			with self.subTest(registration.title):
				money = self.get_money(registration, "status", "price", "sponsor_amount", "amount_due")
				self.assertEqual(money, ("Confirmed", 0, 0, 0))
		# Only what the first one paid is there.
		self.assertEqual(self.get_totals(), (0, 300))
		self.assertTrue(asks.aid_answered_on)

	def test_who_has_paid_still_has_paid_after_a_move_while_camp_is_free(self):
		registration = self.register(self.make_week(300))
		self.pay(300)
		change_settings(payment_mode="Free")
		registration.reload().move(self.make_week(300, 60).name)
		change_settings(payment_mode="Pay at Camp")
		self.assertEqual(self.get_money(registration), ("Confirmed", 300, "Paid"))


class TestOnline(SwitchTestCase):
	mode = "Online"

	def test_nobody_waits_for_a_card_that_the_camp_no_longer_takes(self):
		for number, settings in enumerate(({"payment_mode": "Pay at Camp"}, {"payment_gateway": None})):
			with self.subTest(settings):
				change_settings(payment_mode="Online", payment_gateway=self.gateway)
				week = self.make_week(300, 30 + 10 * number)
				order = self.order(make_line(self.anna, week), make_line(self.ben, week), pay="Full")
				names = [row["name"] for row in order["registrations"]]
				self.assertEqual([self.get_money(name)[0] for name in names], ["Pending"] * 2)
				waits_for_office = self.register(
					self.make_week(300, 50 + 10 * number, sign_up_requires_approval=1)
				)

				self.enqueue.reset_mock()
				change_settings(**settings)
				for name in names:
					self.assertEqual(self.get_money(name), ("Confirmed", 0, "Unpaid"))
					self.assertEqual(self.get_money(name, "hold_expires_on"), (None,))
				self.assertEqual(self.get_money(waits_for_office)[0], "Pending")
				sent = [
					call.kwargs for call in self.enqueue.call_args_list if call.args[0].endswith("send_order")
				]
				self.assertEqual([call["order_key"] for call in sent], [order["order_key"]])


class TestSampleCamp(SwitchTestCase):
	mode = "Free"

	def setUp(self):
		super().setUp()
		sample_data.delete_all_data()

	def get_rows(self, family_name: str) -> list[tuple]:
		household = frappe.db.get_value(HOUSEHOLD, {"family_name": family_name})
		return self.get_totals(frappe.get_doc(HOUSEHOLD, household))

	def assert_money(self):
		self.assertEqual(self.get_rows("Goshen"), (310, 0))
		self.assertEqual(self.get_rows("Kadesh"), (0, 50))
		self.assertEqual(self.get_rows("Haran"), (0, 0))
		# The camp weeks that run now cost nothing.
		filters = {"status": "Confirmed", "event.start_date": (">", nowdate())}
		rows = frappe.get_all("Cmp Registration", filters, ["is_staff", "payment_status"], as_list=True)
		self.assertEqual(
			{(is_staff, status or "") for is_staff, status in rows}, {(0, "Unpaid"), (0, "Paid"), (1, "")}
		)

	def assert_forms_and_money(self):
		"""Each deposit is paid, and the sample parent finds something to pay and something to fill in."""
		items = [item for found in get_all_items(get_rows({})).values() for item in found]
		self.assertEqual({item["state"] for item in items if item["kind"] == DEPOSIT}, {DONE})
		with self.set_user(sample_data.get_login_users()["parent"]):
			home = get_home()
		self.assertEqual(home["account"]["balance"], 310)
		cards = [(card["session_title"], [job["label"] for job in card["to_do"]]) for card in home["cards"]]
		self.assertIn(("Junior Week", ["Forms to do: 2"]), cards)

	def test_its_money_is_there_once_payments_are_on_and_free_hides_it_again(self):
		sample_data.create_sample_data()
		self.assert_money()
		change_settings(payment_mode="Pay at Camp")
		self.assert_money()
		change_settings(payment_mode="Free")
		sample_data.delete_all_data()

	def test_it_is_the_same_camp_in_each_mode(self):
		for mode in ("Pay at Camp", "Online"):
			with self.subTest(mode):
				change_settings(payment_mode=mode, payment_gateway=self.gateway)
				self.enqueue.reset_mock()
				sample_data.create_sample_data()
				self.assert_money()
				self.assertFalse(frappe.db.exists("Cmp Registration", {"hold_expires_on": ("is", "set")}))
				self.assert_forms_and_money()
				queued = [str(call.args[0]) for call in self.enqueue.call_args_list]
				self.assertEqual([method for method in queued if method.startswith("campit.")], [])
				sample_data.delete_all_data()

	def test_nothing_is_deleted_after_a_payment_by_card(self):
		household = frappe.get_doc({"doctype": HOUSEHOLD, "family_name": "Hale"}).insert()
		payment = self.pay(50, household, status="Pending", payment_method="Online")
		self.assertFalse(sample_data.has_online_payment())
		payment.save_by_code(status="Paid")
		self.assertTrue(sample_data.has_online_payment())
