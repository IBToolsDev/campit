# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The account of a household or an organization: which registrations a payment covers, and what is due when."""

import frappe
from frappe.utils import add_days, add_months, getdate, nowdate

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_money.account import (
	HOUSEHOLD,
	ORGANIZATION,
	allocate,
	get_balance,
	get_due,
	get_entries,
	get_open_accounts,
)
from campit.tests.money import MoneyTestCase, change_settings
from campit.tests.people import make_household, make_person
from campit.tests.test_orders import make_key


class TestAllocation(MoneyTestCase):
	def test_a_payment_goes_to_its_own_order_first_and_to_deposits_before_the_rest(self):
		first, second = (
			self.make_week(300, 30, deposit_amount=100),
			self.make_week(300, 40, deposit_amount=100),
		)
		anna, ben = self.register(first, self.anna), self.register(second, self.ben, order_key=make_key())
		self.pay(150, order_key=ben.order_key)
		self.assertEqual(self.get_money(ben), ("Confirmed", 150, "Unpaid"))
		self.assertEqual(self.get_money(anna), ("Confirmed", 0, "Unpaid"))

		# 100 for the deposit of Anna, whose week is the first, and then 150 more.
		self.pay(250)
		self.assertEqual([self.get_money(row)[1] for row in (anna, ben)], [250, 150])
		self.assertEqual(self.get_totals(), (200, 0))
		self.pay(200)
		self.assertEqual([self.get_money(row)[1:] for row in (anna, ben)], [(300, "Paid"), (300, "Paid")])
		self.assertEqual(self.get_totals(), (0, 0))

	def test_one_check_pays_each_deposit_before_the_rest_of_any_week(self):
		weeks = [self.make_week(300, first, deposit_amount=100) for first in (30, 40)]
		anna, ben = self.register(weeks[0], self.anna), self.register(weeks[1], self.ben)
		self.pay(230)
		self.assertEqual([self.get_money(row)[1] for row in (anna, ben)], [130, 100])

	def test_a_refund_takes_the_money_away_again(self):
		registration = self.register(self.make_week(300))
		payment = self.pay(300)
		self.assertEqual(self.get_money(registration), ("Confirmed", 300, "Paid"))
		payment.save_by_code(refund_amount=120, refunded_on=nowdate(), refund_reason="Left early")
		self.assertEqual((payment.status, self.get_totals()), ("Paid", (120, 0)))
		self.assertEqual(self.get_money(registration), ("Confirmed", 180, "Unpaid"))
		payment.save_by_code(refund_amount=300)
		self.assertEqual((payment.status, self.get_totals()), ("Refunded", (300, 0)))
		self.assertEqual(self.get_money(registration), ("Confirmed", 0, "Unpaid"))

	def test_what_a_cancelled_registration_no_longer_needs_pays_the_next_one(self):
		anna, ben = self.register(self.make_week(300, 30)), self.register(self.make_week(200, 40), self.ben)
		payment = self.pay(300)
		self.assertEqual([self.get_money(row)[1] for row in (anna, ben)], [300, 0])
		anna.cancel("Sick")
		self.assertEqual(self.get_money(ben), ("Confirmed", 200, "Paid"))
		self.assertEqual(self.get_money(anna), ("Cancelled", 0, "Refund Due"))
		self.assertEqual(self.get_totals(), (0, 100))
		payment.reload().save_by_code(refund_amount=100)
		self.assertEqual(self.get_money(anna), ("Cancelled", 0, "Refunded"))

	def test_nobody_gets_money_back_for_what_was_free(self):
		self.pay(100)
		registration = self.register(self.make_week(0))
		registration.cancel("Sick")
		self.assertEqual(self.get_money(registration, "status", "amount_due"), ("Cancelled", 0))
		self.assertNotEqual(self.get_money(registration)[2], "Refund Due")

	def test_what_the_camp_keeps_stays_paid(self):
		registration = self.register(self.make_week(300))
		self.pay(300)
		registration.reload().save_by_code(status="Cancelled", cancelled_on=nowdate(), cancellation_fee=50)
		self.assertEqual(self.get_money(registration), ("Cancelled", 50, "Refund Due"))
		self.assertEqual(self.get_totals(), (0, 250))

	def test_who_waits_owes_nothing_yet(self):
		week = self.make_week(300, capacity=1)
		self.register(week, self.ben)
		waiting = self.register(week)
		pending = self.register(self.make_week(400, 60, sign_up_requires_approval=1))
		self.pay(500)
		self.assertEqual(
			self.get_money(waiting, "status", "amount_due", "amount_paid"), ("Waitlisted", 300, 0)
		)
		self.assertEqual(self.get_money(pending, "status", "amount_due", "amount_paid"), ("Pending", 400, 0))
		self.assertEqual(self.get_totals(), (0, 200))
		pending.approve()
		self.assertEqual(self.get_money(pending), ("Confirmed", 200, "Unpaid"))

	def test_a_sponsor_and_the_family_each_pay_their_own_share(self):
		church = make_organization()
		registration = self.register(self.make_week(300))
		registration.save_by_code(sponsor=church.name, sponsor_amount=200)
		self.pay(100)
		self.assertEqual(self.get_money(registration, "amount_paid", "payment_status"), (100, "Unpaid"))
		self.assertEqual(self.get_totals(church), (200, 0))
		self.pay(250, church)
		fields = ("amount_paid", "sponsor_paid", "payment_status")
		self.assertEqual(self.get_money(registration, *fields), (100, 200, "Paid"))
		self.assertEqual((self.get_totals(), self.get_totals(church)), ((0, 0), (0, 50)))

		# The share of the sponsor goes back to the family.
		registration.reload().save_by_code(sponsor=None)
		self.assertEqual(self.get_money(registration, *fields), (100, 0, "Unpaid"))
		self.assertEqual((self.get_totals(), self.get_totals(church)), ((200, 0), (0, 250)))

	def test_a_payment_for_a_group_goes_to_its_campers_first(self):
		church = make_organization().name
		early, late = self.make_week(300, 30), self.make_week(300, 40)
		groups = [make_group(week, 2, organization=church, payer="Group Pays") for week in (early, late)]
		anna = self.register(early, group_reservation=groups[0].name)
		ben = self.register(late, self.ben, group_reservation=groups[1].name)
		self.pay(400, frappe.get_doc("Cmp Organization", church), group_reservation=groups[1].name)
		self.assertEqual([self.get_money(row, "sponsor_paid")[0] for row in (anna, ben)], [100, 300])

	def test_the_office_changes_the_household_and_deletes_a_registration(self):
		other = make_household("Otherfamily", {make_person("Peter", 40).name: "Adult"})
		registration = self.register(self.make_week(300))
		self.pay(300)
		registration.reload().household = other.name
		registration.save()
		self.assertEqual(self.get_money(registration), ("Confirmed", 0, "Unpaid"))
		self.assertEqual((self.get_totals(), self.get_totals(other)), ((0, 300), (300, 0)))

		ben = self.register(self.make_week(300, 40), self.ben)
		self.assertEqual(self.get_money(ben)[1], 300)
		registration.delete()
		self.assertEqual(self.get_totals(other), (0, 0))

	def test_who_left_a_household_owes_it_the_money_until_there_is_another_one(self):
		"""As when a child moves: out of the one household first, and then into the other."""
		other = make_household("Otherfamily", {make_person("Peter", 40).name: "Adult"})
		registration = self.register(self.make_week(300))
		frappe.db.set_value("Cmp Person", self.anna.name, "family", None)
		registration.save_by_code(household=None)
		self.assertEqual(self.get_money(registration, "household"), (self.household.name,))
		registration.save_by_code(household=other.name)
		self.assertEqual((self.get_totals(), self.get_totals(other)), ((0, 0), (300, 0)))
		registration.reload().household = None
		self.assertRaises(frappe.ValidationError, registration.save)

	def test_two_households_that_become_one_have_one_account(self):
		twin = make_household("Testfamily", {make_person("Peter", 40).name: "Adult"})
		registration = self.register(self.make_week(300))
		payment = self.pay(300, twin)
		frappe.rename_doc(HOUSEHOLD, twin.name, self.household.name, merge=True)
		self.assertEqual(self.get_money(registration), ("Confirmed", 300, "Paid"))
		self.assertEqual(payment.reload().household, self.household.name)

	def test_allocating_again_changes_nothing(self):
		registration = self.register(self.make_week(300))
		self.pay(120)
		before = registration.reload().as_dict()
		allocate(HOUSEHOLD, self.household.name)
		self.assertEqual(registration.reload().as_dict(), before)


class TestStatement(MoneyTestCase):
	def get_rows(self, account=None) -> list[tuple]:
		account = account or self.household
		return [(row.kind, row.amount, row.balance) for row in get_entries(account.doctype, account.name)]

	def test_a_statement_ends_with_the_balance(self):
		week = self.make_week(
			300,
			items=[{"item": "Before Care", "price": 20}],
			discounts=[{"kind": "Freely Given", "amount": 40}],
		)
		registration = self.register(week, items=[{"item": "Before Care", "my_quantity": 2}])
		registration.save_by_code(adjustment=-10, adjustment_reason="Private", aid_amount=100)
		payment = self.pay(150, transaction_reference="1024")
		payment.save_by_code(refund_amount=50, refunded_on=nowdate())
		rows = [
			("Charge", 300, 300),
			("Charge", 40, 340),
			("Discount", -40, 300),
			("Adjustment", -10, 290),
			("Aid", -100, 190),
			("Payment", -150, 40),
			("Refund", 50, 90),
		]
		self.assertEqual(self.get_rows(), rows)
		self.assertEqual(self.get_totals(), (90, 0))
		entries = get_entries(HOUSEHOLD, self.household.name)
		self.assertEqual(entries[1].description, f"{registration.title}: Before Care x 2")
		self.assertEqual((entries[5].description, entries[5].payment), ("Check 1024", payment.name))
		self.assertNotIn("Private", str(entries))

	def test_no_line_takes_a_registration_below_nothing(self):
		self.register(self.make_week(100)).save_by_code(aid_amount=150)
		self.assertEqual(self.get_rows(), [])
		ben = self.register(self.make_week(100, 40), self.ben)
		ben.save_by_code(adjustment=-80, aid_amount=50)
		self.assertEqual(self.get_rows(), [])
		ben.save_by_code(adjustment=80)
		self.assertEqual(self.get_rows(), [("Charge", 100, 100), ("Adjustment", 80, 180), ("Aid", -50, 130)])

	def test_a_sponsor_reads_one_line_for_each_camper_and_the_family_what_is_left(self):
		church = make_organization()
		registration = self.register(self.make_week(300))
		registration.save_by_code(sponsor=church.name, sponsor_amount=200)
		self.assertEqual(self.get_rows(), [("Charge", 300, 300), ("Sponsor", -200, 100)])
		self.assertEqual(self.get_rows(church), [("Charge", 200, 200)])

	def test_a_cancelled_registration_shows_only_what_the_camp_keeps(self):
		registration = self.register(self.make_week(300))
		registration.save_by_code(status="Cancelled", cancelled_on=nowdate(), cancellation_fee=50)
		self.assertEqual(self.get_rows(), [("Fee", 50, 50)])


class TestDue(MoneyTestCase):
	def get_due(self, account=None) -> tuple:
		account = account or self.household
		due = get_due(account.doctype, account.name)
		return due.amount, due.due_on, due.balance

	def test_nothing_is_due_without_a_balance(self):
		self.assertEqual(self.get_due(), (0, None, 0))

	def test_who_has_no_household_sees_no_money_of_others(self):
		self.register(self.make_week(300))
		self.pay(100)
		self.assertEqual(get_due(HOUSEHOLD, None).balance, 0)
		self.assertEqual(get_entries(HOUSEHOLD, None), [])
		self.assertFalse(any(get_balance(HOUSEHOLD, None).values()))

	def test_a_deposit_is_due_today_and_the_rest_before_the_first_open_week(self):
		self.register(self.make_week(300, 60, deposit_amount=100))
		self.register(self.make_week(200, 90, deposit_amount=50), self.ben)
		self.assertEqual(self.get_due(), (150, getdate(), 500))
		self.pay(150)
		self.assertEqual(self.get_due(), (350, getdate(add_days(nowdate(), 46)), 350))
		# The first week is paid, so the second one says when.
		self.pay(200)
		self.assertEqual(self.get_due(), (150, getdate(add_days(nowdate(), 76)), 150))

	def test_without_a_deposit_everything_is_due_on_the_last_day(self):
		self.register(self.make_week(300, 60))
		self.assertEqual(self.get_due(), (300, getdate(add_days(nowdate(), 46)), 300))

	def test_when_camp_is_near_everything_is_due_today(self):
		self.register(self.make_week(300, 10, deposit_amount=100))
		self.assertEqual(self.get_due(), (300, getdate(), 300))

	def test_monthly_parts_are_whole_amounts_and_the_last_one_is_the_rest(self):
		# Some days earlier in the month than today, so that the next part is due next month.
		last_day = getdate(add_days(add_months(getdate(), 3), -3))
		week = self.make_week(1000, (last_day - getdate()).days + 14)
		self.household.reload().payment_plan = "Monthly"
		self.household.save()
		self.register(week)
		days = [getdate(add_months(last_day, months)) for months in (-2, -1, 0)]
		self.assertEqual(self.get_due(), (334, days[0], 1000))
		# Who pays early is not asked again before the month after.
		self.pay(334)
		self.assertEqual(self.get_due(), (333, days[1], 666))
		self.pay(100)
		self.assertEqual(self.get_due(), (283, days[1], 566))

	def test_an_organization_pays_everything_at_once(self):
		church = make_organization()
		week = self.make_week(300, 60)
		self.register(
			week, group_reservation=make_group(week, 5, organization=church.name, payer="Group Pays").name
		)
		self.assertEqual(self.get_due(church), (300, getdate(add_days(nowdate(), 46)), 300))


class TestOpenAccounts(MoneyTestCase):
	def test_an_account_is_open_until_nothing_is_owed_and_nothing_is_left(self):
		def is_open(doctype: str, name: str) -> tuple | None:
			rows = [row for row in get_open_accounts() if (row.doctype, row.name) == (doctype, name)]
			return (
				(rows[0].title, rows[0].balance, rows[0].credit, rows[0].has_pending_payment)
				if rows
				else None
			)

		household = (HOUSEHOLD, self.household.name)
		self.assertIsNone(is_open(*household))
		registration = self.register(self.make_week(300))
		self.assertEqual(is_open(*household), ("Testfamily", 300, 0, False))
		self.pay(300)
		self.assertIsNone(is_open(*household))
		registration.reload().cancel("Sick")
		self.assertEqual(is_open(*household), ("Testfamily", 0, 300, False))

		church = make_organization()
		self.pay(50, church, status="Pending", payment_method="Online")
		self.assertEqual(is_open(ORGANIZATION, church.name), ("Hill Chapel", 0, 0, True))


class TestHeldPlaces(MoneyTestCase):
	mode = "Online"

	def test_a_place_is_held_until_its_deposit_is_there(self):
		registration = self.register(self.make_week(300, deposit_amount=100))
		self.assertEqual(self.get_money(registration), ("Pending", 0, "Unpaid"))
		self.pay(99.99)
		self.assertEqual(self.get_money(registration), ("Pending", 99.99, "Unpaid"))
		self.pay(0.01)
		self.assertEqual(self.get_money(registration), ("Confirmed", 100, "Unpaid"))
		self.assertEqual(self.get_money(registration, "hold_expires_on"), (None,))

	def test_a_hold_that_is_over_stays_over(self):
		registration = self.register(self.make_week(300))
		yesterday = add_days(nowdate(), -1)
		frappe.db.set_value("Cmp Registration", registration.name, "hold_expires_on", yesterday)
		self.pay(300)
		self.assertEqual(self.get_money(registration, "status", "amount_paid"), ("Pending", 300))

	def test_the_family_hears_of_a_place_that_a_payment_confirms(self):
		alone = self.register(self.make_week(100, 30))
		of_an_order = self.register(self.make_week(100, 40), self.ben, order_key=make_key())
		self.enqueue.reset_mock()
		self.pay(200)
		calls = {call.args[0]: call.kwargs for call in self.enqueue.call_args_list}
		self.assertEqual(
			calls["campit.cmp_camp.sending.send_change"],
			{"registration": alone.name, "kind": "Approved", "enqueue_after_commit": True},
		)
		self.assertEqual(
			calls["campit.cmp_camp.sending.send_order"],
			{"order_key": of_an_order.order_key, "enqueue_after_commit": True},
		)
