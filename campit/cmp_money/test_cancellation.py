# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the camp keeps when someone cancels, and what an account gets back."""

from frappe.utils import add_to_date, now_datetime

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_organization
from campit.home import CANCEL_REASONS, cancel_registration
from campit.tests.money import MoneyTestCase
from campit.tests.people import make_household, make_person
from campit.tests.test_navigation import set_payment_mode

KEPT = ("cancellation_fee", "amount_paid", "payment_status")


class TestCancellationFee(MoneyTestCase):
	def make_week(self, *args, **values):
		return super().make_week(*args, **{"cancellation_fee": 50, **values})

	def test_the_camp_keeps_the_fee_and_the_rest_is_credit(self):
		registration = self.register(self.make_week(300))
		self.pay(300)
		with self.set_user(self.user):
			cancel_registration(registration.name, CANCEL_REASONS[0])
		self.assertEqual(self.get_money(registration, *KEPT), (50, 50, "Refund Due"))
		self.assertEqual(self.get_totals(), (0, 250))
		# What it cost stays, for a reinstatement.
		self.assertEqual(self.get_money(registration, "price", "amount_due"), (300, 300))

	def test_the_fee_is_never_more_than_what_was_paid(self):
		for paid, fee in ((0, 0), (30, 30)):
			with self.subTest(paid):
				registration = self.register(self.make_week(300), make_person("Dora", 10))
				if paid:
					self.pay(paid)
				registration.reload().cancel("Sick")
				self.assertEqual(self.get_money(registration, *KEPT), (fee, fee, ""))
				self.assertEqual(self.get_totals(), (0, 0))

	def test_the_rest_pays_for_a_brother(self):
		anna, ben = self.register(self.make_week(300, 30)), self.register(self.make_week(300, 40), self.ben)
		self.pay(300)
		anna.reload().cancel("Sick")
		self.assertEqual(self.get_money(anna, *KEPT), (50, 50, ""))
		self.assertEqual(self.get_money(ben), ("Confirmed", 250, "Unpaid"))
		self.assertEqual(self.get_totals(), (50, 0))

	def test_a_sponsor_pays_a_part_of_the_fee_only_after_the_family(self):
		for shares, paid, fee, credits in (
			# Of 300: the shares of the sponsor and the family, what each paid, the fee, and what each has left.
			((200, 100), (200, 0), 0, (200, 0)),
			((200, 100), (0, 100), 50, (0, 50)),
			((280, 20), (280, 20), 50, (250, 0)),
			((300, 0), (300, 0), 50, (250, 0)),
		):
			with self.subTest(shares=shares, paid=paid):
				camper = make_person("Dora", 10)
				church, home = make_organization(), make_household("Hale", {camper.name: "Child"})
				registration = self.register(self.make_week(300), camper, household=home.name)
				registration.save_by_code(sponsor=church.name, sponsor_amount=shares[0])
				for amount, account in zip(paid, (church, home), strict=True):
					if amount:
						self.pay(amount, account)
				registration.reload().cancel("Sick")
				self.assertEqual(self.get_money(registration, "cancellation_fee"), (fee,))
				self.assertEqual(
					(self.get_totals(church), self.get_totals(home)), tuple((0, left) for left in credits)
				)

	def test_who_was_never_confirmed_pays_no_fee(self):
		self.pay(500)
		week = self.make_week(300, capacity=1)
		self.register(week, make_person("Carl", 9), household=make_household("Hale", {}).name)
		waiting = self.register(week)
		waiting.cancel("Sick")
		pending = self.register(self.make_week(300, 40, sign_up_requires_approval=1))
		pending.decline()
		for registration in (waiting, pending):
			self.assertEqual(self.get_money(registration, "status", "cancellation_fee"), ("Cancelled", 0))
		self.assertEqual(self.get_totals(), (0, 500))

	def test_a_reinstated_registration_costs_what_it_did(self):
		registration = self.register(self.make_week(300))
		self.pay(300)
		registration.reload().cancel("Sick")
		registration.reinstate()
		self.assertEqual(self.get_money(registration), ("Confirmed", 300, "Paid"))
		self.assertEqual(self.get_money(registration, "cancellation_fee", "amount_due"), (0, 300))
		self.assertEqual(self.get_totals(), (0, 0))

	def test_another_selection_while_it_is_cancelled_has_its_own_price(self):
		selections = [{"selection": "Camper", "price": 300}, {"selection": "Day Guest", "price": 80}]
		registration = self.register(self.make_week(selections=selections))
		registration.cancel("Sick")
		registration.selection = "Day Guest"
		registration.save()
		registration.reinstate()
		self.assertEqual(self.get_money(registration, "price", "amount_due"), (80, 80))

	def test_free_camp_keeps_nothing(self):
		registration = self.register(self.make_week(300))
		self.pay(300)
		set_payment_mode("Free")
		registration.reload().cancel("Sick")
		self.assertEqual(self.get_money(registration, "status", "cancellation_fee"), ("Cancelled", 0))


class TestHeldPlace(MoneyTestCase):
	mode = "Online"

	def test_a_place_that_waits_for_its_payment_costs_nothing(self):
		week = self.make_week(300, deposit_amount=100, cancellation_fee=50)
		given_up, over = self.register(week), self.register(week, self.ben)
		# Not enough for the first deposit.
		self.pay(60)
		given_up.reload().cancel("Too dear")
		self.assertEqual(self.get_money(over), ("Pending", 60, "Unpaid"))
		over.reload().hold_expires_on = add_to_date(now_datetime(), minutes=-1)
		over.release_expired_hold()
		for registration in (given_up, over):
			self.assertEqual(self.get_money(registration, "status", "cancellation_fee"), ("Cancelled", 0))
		self.assertEqual(self.get_totals(), (0, 60))
