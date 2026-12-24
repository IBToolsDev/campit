# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who owes and who has paid after a camper changes household, and after two people or households become one."""

from unittest.mock import patch

import frappe

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.tests.money import MoneyTestCase
from campit.tests.people import make_household, make_person

NOTIFY = "campit.cmp_camp.doctype.cmp_registration.cmp_registration.notify_finance"


class TestMovingMoney(MoneyTestCase):
	"""Anna and Ben live with Ruth, and Peter is their father. A camp week costs 300."""

	def setUp(self):
		super().setUp()
		self.peter = make_person("Peter", 41).name
		self.other = make_household("Otherfamily", {self.peter: "Adult"}, primary_contact=self.peter)
		self.notify = self.enterContext(patch(NOTIFY))

	def move(self, child=None, household=None):
		"""What the office does on the page of a person: another Household."""
		person = frappe.get_doc("Cmp Person", (child or self.anna).name)
		person.update({"family": (household or self.other).name}).save()

	def leave(self, child=None):
		frappe.get_doc("Cmp Person", (child or self.anna).name).update({"family": None}).save()

	def get_home(self, registration) -> tuple:
		return self.get_money(registration, "household", "person")

	def assert_accounts(self, home: tuple, other: tuple):
		"""(balance, credit) of the household that Anna leaves, and of the one that she joins."""
		self.assertEqual((self.get_totals(), self.get_totals(self.other)), (home, other))

	def assert_told(self, *households):
		self.assertEqual(
			[call.args[1] for call in self.notify.call_args_list], [row.name for row in households]
		)

	def test_what_nobody_paid_is_owed_by_the_new_household(self):
		registration = self.register(self.make_week())
		self.move()
		self.assertEqual(self.get_home(registration), (self.other.name, self.peter))
		self.assertEqual(self.get_money(registration), ("Confirmed", 0, "Unpaid"))
		self.assert_accounts((0, 0), (300, 0))
		self.assert_told()

	def assert_moves_with_a_payment(self, paid: float):
		registration = self.register(self.make_week())
		payment = self.pay(paid)
		self.move()
		self.assertEqual(self.get_money(registration), ("Confirmed", 0, "Unpaid"))
		self.assertEqual(payment.reload().household, self.household.name)
		self.assert_accounts((0, paid), (300, 0))
		self.assert_told(self.household)

		# Camp Finance pays it back to the one, and the other one pays.
		payment.save_by_code(status="Refunded", refund_amount=paid)
		self.pay(300, self.other)
		self.assert_accounts((0, 0), (0, 0))
		self.assertEqual(self.get_money(registration), ("Confirmed", 300, "Paid"))

	def test_what_was_paid_whole_stays_with_the_household_that_paid(self):
		self.assert_moves_with_a_payment(300)

	def test_what_was_paid_in_part_stays_with_the_household_that_paid(self):
		self.assert_moves_with_a_payment(100)

	def test_what_is_left_pays_for_the_other_children(self):
		anna, ben = (
			self.register(self.make_week(300, first), child)
			for first, child in ((30, self.anna), (60, self.ben))
		)
		self.pay(300)
		self.assertEqual((self.get_money(anna)[1], self.get_money(ben)[1]), (300, 0))
		self.move()
		self.assertEqual((self.get_money(anna)[1], self.get_money(ben)[1]), (0, 300))
		self.assert_accounts((0, 0), (300, 0))

	def test_the_old_household_owes_until_there_is_a_new_one(self):
		registration = self.register(self.make_week())
		self.pay(100)
		self.leave()
		self.assertEqual(self.get_home(registration), (self.household.name, self.anna.name))
		self.assert_accounts((200, 0), (0, 0))
		self.assert_told()
		self.move()
		self.assertEqual(self.get_home(registration), (self.other.name, self.peter))
		self.assert_accounts((0, 100), (300, 0))
		self.assert_told(self.household)

	def test_a_child_of_two_households_costs_the_one_that_registered(self):
		registration = self.register(self.make_week())
		self.other.append("members", {"member": self.anna.name, "household_role": "Child"})
		self.other.save()
		self.move()
		self.assert_accounts((300, 0), (0, 0))
		frappe.get_doc("Cmp Household", self.household.name).remove_member(self.anna.name)
		self.assertEqual(self.get_home(registration), (self.other.name, self.peter))
		self.assert_accounts((0, 0), (300, 0))

	def test_who_pays_from_outside_goes_on_paying(self):
		lois = make_person("Lois", 65).name
		grandparents = make_household("Hill", {lois: "Adult"}, primary_contact=lois)
		registration = self.register(self.make_week(), household=grandparents.name, person=lois)
		self.pay(300, grandparents)
		for change in (self.move, self.leave, self.move):
			change()
			self.assertEqual(self.get_home(registration), (grandparents.name, lois))
			self.assertEqual(self.get_money(registration), ("Confirmed", 300, "Paid"))
		self.assert_told()

	def test_a_sponsor_goes_on_paying(self):
		church = make_organization()
		registration = self.register(self.make_week())
		registration.save_by_code(sponsor=church.name, sponsor_amount=200)
		self.pay(200, church)
		self.move()
		self.assertEqual(self.get_money(registration, "sponsor", "sponsor_paid"), (church.name, 200))
		self.assertEqual(self.get_totals(church), (0, 0))
		self.assert_accounts((0, 0), (100, 0))

	def test_a_group_that_pays_goes_on_paying(self):
		week = self.make_week()
		group = make_group(week, 2, payer="Group Pays", leader=self.mother.name)
		registration = self.register(week, group_reservation=group.name)
		church = frappe.get_doc("Cmp Organization", group.organization)
		self.pay(300, church, group_reservation=group.name)
		self.leave()
		self.assertEqual(self.get_home(registration)[0], None)
		self.move()
		self.assertEqual(self.get_home(registration), (self.other.name, self.peter))
		self.assertEqual(self.get_money(registration, "sponsor_paid", "payment_status"), (300, "Paid"))
		self.assertEqual(self.get_totals(church), (0, 0))
		self.assert_accounts((0, 0), (0, 0))

	def test_the_fee_of_a_cancelled_one_stays_with_the_household_that_paid(self):
		registration = self.register(self.make_week(cancellation_fee=50))
		self.pay(300)
		registration.reload().cancel("Test")
		self.assert_accounts((0, 250), (0, 0))
		self.move()
		self.assertEqual(self.get_home(registration)[0], self.household.name)
		self.assert_accounts((0, 250), (0, 0))
		self.assert_told()

	def test_two_people_who_become_one(self):
		doubled = make_person("Annie", 10)
		weeks = (self.make_week(300, 30), self.make_week(200, 60))
		anna = self.register(weeks[0])
		self.household.reload().append("members", {"member": doubled.name, "household_role": "Child"})
		self.household.save()
		annie = self.register(weeks[1], doubled)
		payment = self.pay(400, person=self.mother.name)
		frappe.rename_doc("Cmp Person", doubled.name, self.anna.name, merge=True)
		self.assertEqual(self.get_money(annie, "attendee"), (self.anna.name,))
		self.assertEqual((self.get_money(anna)[1], self.get_money(annie)[1]), (300, 100))
		self.assertEqual(self.get_totals(), (100, 0))

		twin = make_person("Ruthie", 40).name
		frappe.rename_doc("Cmp Person", self.mother.name, twin, merge=True)
		self.assertEqual((payment.reload().person, payment.household), (twin, self.household.name))
		self.assertEqual(self.get_totals(), (100, 0))

	def test_two_households_that_become_one_have_one_account(self):
		"""As when two people of a family each opened one."""
		anna = self.register(self.make_week())
		ben = self.register(self.make_week(200, 60), self.ben)
		self.pay(120)
		payment = self.pay(300, self.other)
		self.assert_accounts((380, 0), (0, 300))
		frappe.rename_doc("Cmp Household", self.other.name, self.household.name, merge=True)
		self.assertEqual(payment.reload().household, self.household.name)
		self.assertEqual(self.get_money(anna), ("Confirmed", 300, "Paid"))
		self.assertEqual(self.get_money(ben), ("Confirmed", 120, "Unpaid"))
		self.assertEqual(self.get_totals(), (80, 0))
		self.assert_told()


class TestMovingWhileSomeonePays(MoneyTestCase):
	mode = "Online"

	def test_a_place_that_waits_for_a_payment_goes_with_the_camper(self):
		"""The page to pay is the one of the household that they left."""
		peter = make_person("Peter", 41).name
		other = make_household("Otherfamily", {peter: "Adult"}, primary_contact=peter)
		registration = self.register(self.make_week(deposit_amount=50), source="Camp App")
		self.assertEqual(self.get_money(registration)[0], "Pending")
		frappe.get_doc("Cmp Person", self.anna.name).update({"family": other.name}).save()
		self.assertEqual(self.get_money(registration, "status", "hold_expires_on"), ("Confirmed", None))
		self.assertEqual(self.get_totals(other), (300, 0))
