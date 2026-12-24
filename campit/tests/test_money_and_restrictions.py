# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What payments tell someone whom a pickup restriction keeps from a child: neither the name nor an amount that
counts the child."""

import json

import frappe
from frappe.utils import add_days, nowdate

from campit.account_page import get_account, get_placed_order, get_statement, pay_for_group, pay_order
from campit.accounts import get_address
from campit.checkout import cancel_checkout, make_payment, start_checkout
from campit.cmp_camp.audiences import get_owing
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.email_templates import insert_starter_templates
from campit.cmp_camp.household import get_account_readers
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_sending import get_queued
from campit.cmp_money.account import ORGANIZATION
from campit.cmp_money.reminders import send_aid_answer, send_receipt
from campit.groups import get_groups
from campit.home import get_home
from campit.orders import get_quote
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_family_money import FamilyMoneyTestCase
from campit.tests.test_orders import make_key, make_line
from campit.tests.test_sample_data import make_email_account


class RestrictedMoneyTestCase(FamilyMoneyTestCase):
	"""Ruth and Dan are the parents of Anna and Ben. Dan must not collect Anna."""

	mode = "Online"

	def setUp(self):
		super().setUp()
		self.father = make_user("Camp Family")
		self.dan = make_person("Dan", 41, user=self.father, primary_email=get_address(self.father))
		dan = {"member": self.dan.name, "household_role": "Adult", "is_guardian": 1}
		self.household.reload().append("members", dan)
		self.household.save()
		self.week = self.make_week(300, 60, title="Junior Week")

	def assert_refused(self, method, *args) -> str:
		with self.assertRaises(frappe.PermissionError) as refusal:
			self.call(method, *args, user=self.father)
		return str(refusal.exception)


class TestTheAccount(RestrictedMoneyTestCase):
	def test_it_stays_with_the_other_parent(self):
		self.register(self.week, self.anna)
		self.assertCountEqual(get_account_readers(self.household.name), [self.mother.name, self.dan.name])
		self.assertEqual(self.call(get_account, user=self.father)["balance"], 300)

		restrict(self.anna.name, self.dan.name)
		self.assertEqual(get_account_readers(self.household.name), [self.mother.name])
		owing = [adult for home, adult, _owed in get_owing(None) if home == self.household.name]
		self.assertEqual(owing, [self.mother.name])
		self.assert_refused(get_account)
		self.assert_refused(get_statement)
		self.assertIsNone(self.call(get_home, user=self.father)["account"])
		self.assertEqual(self.call(get_account)["balance"], 300)

	def test_a_child_who_lives_elsewhere_can_still_be_on_it(self):
		"""What is over stays on the account of the household that had them there."""
		dave = make_person("Dave", 41).name
		home = make_household("Reed", {dave: "Adult"}).name
		self.register(self.week, self.anna, household=home)
		self.assertEqual(get_account_readers(home), [dave])
		self.week.db_set({"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -4)})
		restrict(self.anna.name, dave)
		self.assertEqual(get_account_readers(home), [])


class TestAnOrder(RestrictedMoneyTestCase):
	def test_whoever_ordered_reads_and_pays_it_no_more(self):
		lines = [make_line(child, self.week) for child in (self.anna, self.ben)]
		key = make_key()
		order = self.order(*lines, key=key, user=self.father)
		own = self.order(make_line(self.ben, self.make_week(100, 90)), user=self.father)
		self.assertTrue(order["payment"])

		restrict(self.anna.name, self.dan.name)
		calls = (
			(get_placed_order, key),
			(pay_order, key),
			(start_checkout, order["payment"]),
			(cancel_checkout, order["payment"]),
		)
		for method, about in calls:
			with self.subTest(method.__name__):
				words = self.assert_refused(method, about)
				with self.assertRaises(frappe.PermissionError) as refusal:
					self.call(method, about, user=self.other_leader)
				self.assertEqual(words, str(refusal.exception))

		# Pressing the button again after a lost answer finds the order, without her and what counts her.
		frappe.db.set_value("Cmp Registration", {"order_key": key}, "person", self.dan.name)
		again = self.order(*lines, key=key, user=self.father, due_shown=600)
		self.assertEqual([row["attendee"] for row in again["registrations"]], [self.ben.name])
		self.assertEqual((again["payment"], again["due"], again["due_on"]), (None, 300, None))

		cards = {card["session"]: card for card in self.call(get_home, user=self.father)["cards"]}
		self.assertIsNone(cards[self.week.name]["pay_at"])
		# What he ordered for Ben alone stays his to pay.
		self.assertEqual(self.call(get_placed_order, own["order_key"], user=self.father)["still_to_pay"], 100)
		self.assertEqual(len([card for card in cards.values() if card["pay_at"]]), 1)

	def test_an_order_for_the_child_alone_is_nothing_for_him(self):
		key, line = make_key(), make_line(self.anna, self.week)
		self.order(line, key=key, user=self.father)
		restrict(self.anna.name, self.dan.name)
		frappe.db.set_value("Cmp Registration", {"order_key": key}, "person", self.dan.name)
		again = self.order(line, key=key, user=self.father, due_shown=300)
		self.assertEqual((again["registrations"], again["payment"], again["due"]), ([], None, 0))
		self.assertRaises(frappe.ValidationError, self.call, get_quote, {"lines": [line]}, user=self.father)


class TestAGroup(RestrictedMoneyTestCase):
	def test_a_leader_gets_no_bill_that_counts_the_child(self):
		group = make_group(self.week, 5, payer="Group Pays", leader=self.dan.name)
		values = {"household": None, "group_reservation": group.name}
		self.register(self.week, make_person("Carl", 9), **values)
		self.register(self.week, self.anna, **values)
		account = (ORGANIZATION, group.organization)
		payment = make_payment(account, 600, self.dan.name, group_reservation=group.name)
		[shown] = self.call(get_groups, user=self.father)
		self.assertEqual(shown["account"]["total"], 600)

		restrict(self.anna.name, self.dan.name)
		[shown] = self.call(get_groups, user=self.father)
		self.assertEqual([camper["attendee_name"] for camper in shown["campers"]], ["Carl Testfamily"])
		self.assertNotIn("account", shown)
		for method, about in (
			(pay_for_group, group.name),
			(start_checkout, payment),
			(cancel_checkout, payment),
		):
			with self.subTest(method.__name__):
				self.assertNotIn("restrict", self.assert_refused(method, about).lower())


class TestEmails(RestrictedMoneyTestCase):
	def test_an_address_that_he_reads_too_hears_nothing_about_the_child(self):
		make_email_account()
		insert_starter_templates()
		address = get_address(self.father)
		self.mother.db_set("primary_email", address)
		key = make_key()
		registration = self.register(self.week, self.anna, order_key=key, person=self.mother.name)
		self.register(self.week, self.ben)
		restrict(self.anna.name, self.dan.name)

		send_receipt(self.pay(650, person=self.mother.name).name)
		[receipt] = get_queued(address)
		text = json.dumps(receipt["text"])
		self.assertNotIn("Anna", text)
		self.assertIn("Ben Testfamily, Junior Week", text)
		self.assertRegex(text, r"Testfamily: [^:]*300\.00")
		self.assertRegex(text, r"Credit: [^:]*50\.00")

		registration.db_set({"aid_amount": 120, "amount_due": 180})
		send_aid_answer(registration.name)
		self.assertEqual(len(get_queued(address)), 1)
