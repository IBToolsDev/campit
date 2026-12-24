# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a registration costs: prices of the day, one discount, help, and who pays. Each number is easy to check."""

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_money.amounts import get_discount, get_earlier, is_freely_given, set_amounts
from campit.tests.money import NEXT_SEASON, MoneyTestCase
from campit.tests.people import make_person, make_user
from campit.tests.test_navigation import set_payment_mode

CARE = {"item": "Before Care", "price": 20}
YESTERDAY, TODAY = add_days(nowdate(), -1), nowdate()


class TestPrice(MoneyTestCase):
	def test_the_price_and_each_extra_are_added(self):
		week = self.make_week(300, items=[CARE])
		registration = self.register(week, items=[{"item": "Before Care", "my_quantity": 2}])
		self.assertEqual(self.get_money(registration, "price", "discount", "amount_due"), (300, 0, 340))
		self.assertEqual(registration.items[0].price, 20)

	def test_a_new_price_is_for_those_who_register_after_it(self):
		selections = [{"selection": "Camper", "price": 300}, {"selection": "Junior", "price": 200}]
		week = self.make_week(selections=selections, items=[CARE])
		anna = self.register(week, items=[{"item": "Before Care", "my_quantity": 1}])
		for row, price in ((week.selections[0], 350), (week.selections[1], 250), (week.items[0], 25)):
			row.price = price
		week.append("items", {"item": "After Care", "price": 10})
		week.save()

		self.assertEqual(self.register(week, self.ben).amount_due, 350)
		anna.items[0].my_quantity = 2
		anna.append("items", {"item": "After Care", "my_quantity": 1})
		anna.save()
		self.assertEqual(self.get_money(anna, "price", "amount_due"), (300, 350))
		anna.selection = "Junior"
		anna.save()
		self.assertEqual(self.get_money(anna, "price", "amount_due"), (250, 300))

	def test_who_registered_while_camp_was_free_stays_free(self):
		set_payment_mode("Free")
		week = self.make_week(300, discounts=[{"kind": "Freely Given", "amount": 50}])
		registration = self.register(week)
		self.assertEqual(self.get_money(registration, "price", "discount", "amount_due"), (0, 0, 0))
		set_payment_mode("Pay at Camp")
		registration.notes = "Called on Monday"
		registration.save()
		self.assertEqual(self.get_money(registration, "price", "discount", "amount_due"), (0, 0, 0))

	def test_what_camp_finance_adds_and_takes_off_ends_at_nothing(self):
		registration = self.register(self.make_week(300))
		registration.save_by_code(adjustment=50, aid_amount=100)
		self.assertEqual(self.get_money(registration, "amount_due"), (250,))
		registration.save_by_code(adjustment=-250)
		self.assertEqual(self.get_money(registration, "amount_due"), (0,))

	def test_each_amount_has_whole_cents(self):
		week = self.make_week(100, discounts=[{"kind": "Freely Given", "percent": 33.333}])
		self.assertEqual(self.get_money(self.register(week), "discount", "amount_due"), (33.33, 66.67))

	def test_a_nurse_reads_no_amount(self):
		registration = self.register(self.make_week(300))
		for profile, amount_due in (("Camp Office", 300), ("Camp Treasurer", 300), ("Camp Nurse", None)):
			with self.subTest(profile), self.set_user(make_user(profile)):
				registration.reload().apply_fieldlevel_read_permissions()
				self.assertEqual(registration.get("amount_due"), amount_due)
				[row] = frappe.get_list(
					"Cmp Registration", {"name": registration.name}, ["name", "amount_due"]
				)
				self.assertEqual(row.get("amount_due"), amount_due)

	def test_something_to_pay_needs_a_household(self):
		adult = make_person("Lois", 35)
		with self.assertRaises(frappe.ValidationError) as refusal:
			make_registration(self.make_week(300), adult)
		self.assertIn("in no household", str(refusal.exception))
		self.assertEqual(make_registration(self.make_week(0), adult).status, "Confirmed")


class TestDiscounts(MoneyTestCase):
	def get_discount(self, *discounts: dict, price: float = 300, **values) -> float:
		week = self.make_week(price, discounts=list(discounts))
		return self.register(week, make_person("Dora", 10), **values).discount

	def test_one_discount_comes_off_and_it_is_the_largest(self):
		rows = [
			{"kind": "Early Bird", "amount": 25, "valid_until": TODAY},
			{"kind": "Code", "code": "SUMMER", "percent": 10},
			{"kind": "Freely Given", "amount": 20},
		]
		self.assertEqual(self.get_discount(*rows), 25)
		week = self.make_week(300, discounts=rows)
		registration = self.register(week, discount_code="summer")
		self.assertEqual((registration.discount, registration.amount_due), (30, 270))
		self.assertEqual(get_discount(registration, week, []), ("Code", 30))

	def test_a_discount_is_never_more_than_the_price(self):
		self.assertEqual(self.get_discount({"kind": "Freely Given", "amount": 500}, price=120), 120)

	def test_a_discount_that_nobody_can_get_is_refused(self):
		code = {"kind": "Code", "code": " ", "amount": 10}
		for row, words in (
			(code, "needs a Code"),
			({"kind": "Early Bird", "amount": 10}, "needs its last day"),
			({"kind": "Sibling"}, "takes nothing off"),
		):
			with self.subTest(words), self.assertRaises(frappe.ValidationError) as refusal:
				self.make_week(300, discounts=[row])
			self.assertIn(words, str(refusal.exception))

		# Free hides the discounts, so nobody could put it right there.
		set_payment_mode("Free")
		self.make_week(300, discounts=[code])

	def test_a_price_on_a_row_for_staff_is_refused(self):
		"""The camp would think that the campers of a retreat pay it."""
		selections = [{"selection": "Volunteer", "is_staff": 1, "price": 90}]
		with self.assertRaisesRegex(frappe.ValidationError, "staff pay nothing for camp"):
			self.make_week(selections=selections)
		set_payment_mode("Free")
		self.make_week(selections=selections)

	def test_an_early_bird_registers_until_the_last_day(self):
		for valid_until, discount in ((TODAY, 25), (YESTERDAY, 0)):
			with self.subTest(valid_until):
				row = {"kind": "Early Bird", "amount": 25, "valid_until": valid_until}
				self.assertEqual(self.get_discount(row), discount)

	def test_an_early_bird_keeps_the_discount_when_an_extra_comes_later(self):
		week = self.make_week(
			300, items=[CARE], discounts=[{"kind": "Early Bird", "amount": 25, "valid_until": TODAY}]
		)
		registration = self.register(week)
		frappe.db.set_value("Cmp Session Discount", week.discounts[0].name, "valid_until", YESTERDAY)
		frappe.db.set_value("Cmp Registration", registration.name, "creation", add_days(nowdate(), -3))
		week.clear_cache()
		registration.reload().append("items", {"item": "Before Care", "my_quantity": 1})
		registration.save()
		self.assertEqual((registration.discount, registration.amount_due), (25, 295))

	def test_a_code_is_read_without_its_case_and_spaces(self):
		row = {"kind": "Code", "code": "Summer 26", "amount": 40, "valid_until": TODAY}
		self.assertEqual(self.get_discount(row, discount_code="  SUMMER 26 "), 40)
		self.assertEqual(self.get_discount(row), 0)

	def test_a_code_that_is_unknown_or_over_is_refused_with_its_reason(self):
		week = self.make_week(
			300, discounts=[{"kind": "Code", "code": "OLD", "amount": 40, "valid_until": YESTERDAY}]
		)
		for code, words in (("NEW", "does not know the code NEW"), ("old", "was good until")):
			with self.subTest(code), self.assertRaises(frappe.ValidationError) as refusal:
				self.register(week, discount_code=code)
			self.assertIn(words, str(refusal.exception))

	def test_a_code_that_was_typed_in_time_keeps_its_discount(self):
		week = self.make_week(
			300, items=[CARE], discounts=[{"kind": "Code", "code": "OLD", "amount": 40, "valid_until": TODAY}]
		)
		registration = self.register(week, discount_code="OLD")
		week.reload().discounts[0].valid_until = YESTERDAY
		week.save()
		registration.append("items", {"item": "Before Care", "my_quantity": 1})
		registration.save()
		self.assertEqual((registration.discount, registration.amount_due), (40, 280))

	def test_a_group_gets_its_discount_by_the_places_that_it_holds(self):
		week = self.make_week(300, discounts=[{"kind": "Group", "amount": 30, "min_attendees": 10}])
		small, large = make_group(week, 9), make_group(week, 10)
		self.assertEqual(self.register(week, self.anna, group_reservation=small.name).discount, 0)
		self.assertEqual(self.register(week, self.ben, group_reservation=large.name).discount, 30)

	def test_the_second_child_of_a_household_is_the_sibling(self):
		week = self.make_week(300, discounts=[{"kind": "Sibling", "amount": 50}])
		anna, ben = self.register(week, self.anna), self.register(week, self.ben)
		self.assertEqual((anna.discount, ben.discount), (0, 50))
		# It stays when the first one cancels, and the first one never gets it.
		anna.cancel("Sick")
		ben.reload().notes = "Called on Monday"
		ben.save()
		self.assertEqual(ben.discount, 50)
		anna.reinstate()
		self.assertEqual(anna.reload().discount, 0)

	def test_only_a_confirmed_camper_of_the_same_season_makes_a_sibling(self):
		selections = [{"selection": "Camper", "price": 300}, {"selection": "Counselor", "is_staff": 1}]
		week = self.make_week(selections=selections, discounts=[{"kind": "Sibling", "amount": 50}])
		self.register(week, self.mother, selection="Counselor", override_reason="She serves")
		self.register(self.make_week(first=NEXT_SEASON), self.ben)
		full = self.make_week(first=60, capacity=1)
		self.register(full, self.mother)
		self.assertEqual(self.register(full, self.ben).status, "Waitlisted")
		frappe.db.set_value(
			"Cmp Registration", {"attendee": self.mother.name, "event": full.name}, "status", "Cancelled"
		)

		self.assertEqual(self.register(week, self.anna).discount, 0)

	def test_the_second_camp_week_of_one_camper_is_cheaper(self):
		discounts = [{"kind": "Multi-Session", "percent": 10}]
		first, second = (
			self.make_week(300, 30, discounts=discounts),
			self.make_week(200, 40, discounts=discounts),
		)
		self.assertEqual(self.register(first, self.anna).discount, 0)
		self.assertEqual(self.register(second, self.ben).discount, 0)
		self.assertEqual(self.register(second, self.anna).discount, 20)

	def test_a_discount_that_the_camp_adds_later_reaches_who_is_registered(self):
		week = self.make_week(300)
		registration = self.register(week)
		self.pay(100)
		week.reload().append("discounts", {"kind": "Freely Given", "percent": 100})
		week.save()
		registration.reload()
		set_amounts(registration, week, get_earlier(registration, week), before=registration.get_latest())
		registration.save_by_code()
		self.assertEqual(self.get_money(registration, "price", "discount", "amount_due"), (300, 300, 0))
		self.assertEqual(self.get_totals(), (0, 100))

	def test_freely_given_means_everything_for_everyone_today(self):
		for row, is_free in (
			({"percent": 100}, True),
			({"percent": 100, "valid_until": YESTERDAY}, False),
			({"percent": 50}, False),
			({"amount": 300}, False),
		):
			with self.subTest(row):
				week = self.make_week(300, discounts=[{"kind": "Freely Given", **row}])
				self.assertEqual(is_freely_given(week), is_free)


class TestSponsor(MoneyTestCase):
	def test_a_sponsor_pays_at_most_everything(self):
		church = make_organization().name
		registration = self.register(self.make_week(300))
		registration.save_by_code(sponsor=church, sponsor_limit=100)
		self.assertEqual(self.get_money(registration, "sponsor_amount", "amount_due"), (100, 200))
		registration.save_by_code(sponsor_limit=1000)
		self.assertEqual(self.get_money(registration, "sponsor_amount", "amount_due"), (300, 0))
		registration.save_by_code(sponsor=None)
		self.assertEqual(self.get_money(registration, "sponsor_amount", "amount_due"), (0, 300))

	def test_a_sponsor_pays_the_agreed_share_again_when_the_cost_comes_back(self):
		church, shares = make_organization().name, ("sponsor_amount", "amount_due")
		registration = self.register(self.make_week(300))
		registration.save_by_code(sponsor=church, sponsor_limit=100)
		registration.award_aid(250)
		self.assertEqual(self.get_money(registration, *shares), (50, 0))
		registration.award_aid(0)
		self.assertEqual(self.get_money(registration, *shares), (100, 200))
		registration.reload().adjust(-300, "A gift")
		registration.reload().adjust(50, "A mistake")
		self.assertEqual(self.get_money(registration, *shares), (100, 250))

		# Without a limit the sponsor pays all of it, whatever it costs by then.
		registration.reload().set_sponsor(church)
		registration.reload().adjust(80, "Another bus")
		self.assertEqual(self.get_money(registration, *shares), (380, 0))

	def test_help_for_the_share_of_the_family_is_no_gift_to_it_from_the_group(self):
		week = self.make_week(300)
		group = make_group(week, 5, payer="Group Pays")
		registration = self.register(week, group_reservation=group.name)
		registration.set_sponsor(group.organization, 250)
		registration.reload().award_aid(50)
		registration.reload().award_aid(0)
		self.assertEqual(self.get_money(registration, "sponsor_amount", "amount_due"), (250, 50))

	def test_a_group_that_pays_pays_all_of_it_until_the_camper_leaves(self):
		week = self.make_week(300, items=[CARE])
		group = make_group(week, 5, payer="Group Pays")
		registration = self.register(week, group_reservation=group.name)
		fields = ("sponsor", "sponsor_amount", "amount_due")
		self.assertEqual(self.get_money(registration, *fields), (group.organization, 300, 0))
		registration.append("items", {"item": "Before Care", "my_quantity": 1})
		registration.save()
		self.assertEqual(self.get_money(registration, *fields), (group.organization, 320, 0))
		registration.save_by_code(adjustment=-20)
		self.assertEqual(self.get_money(registration, *fields), (group.organization, 300, 0))

		registration.group_reservation = None
		registration.save()
		self.assertEqual(self.get_money(registration, *fields), (None, 0, 300))

	def test_camp_finance_shares_the_cost_of_a_group_in_another_way(self):
		week = self.make_week(300)
		group = make_group(week, 5, payer="Group Pays")
		registration = self.register(week, group_reservation=group.name)
		registration.save_by_code(sponsor_limit=250)
		self.assertEqual(self.get_money(registration, "sponsor_amount", "amount_due"), (250, 50))
		registration.notes = "Called on Monday"
		registration.save()
		self.assertEqual(self.get_money(registration, "sponsor_amount", "amount_due"), (250, 50))

	def test_a_camper_who_moves_leaves_the_group_and_its_money(self):
		group = make_group(week := self.make_week(300), 5, payer="Group Pays")
		registration = self.register(week, group_reservation=group.name)
		registration.move(self.make_week(400, 40).name)
		self.assertEqual(self.get_money(registration, "price", "sponsor", "amount_due"), (400, None, 400))

	def test_a_family_of_a_group_where_families_pay_pays(self):
		group = make_group(week := self.make_week(300), 5)
		registration = self.register(week, group_reservation=group.name)
		self.assertEqual(self.get_money(registration, "sponsor", "amount_due"), (None, 300))
