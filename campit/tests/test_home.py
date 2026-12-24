# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Home of the web app: whose cards a user sees, the pass, and cancelling."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_years, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.family import save_person
from campit.home import CANCEL_REASONS, cancel_registration, get_home, get_pass
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_family import FamilyTestCase

REASON = CANCEL_REASONS[0]


class HomeTestCase(RegistrationTestCase, FamilyTestCase):
	"""Ben is registered for Junior Week by his mother."""

	def setUp(self):
		super().setUp()
		self.session = make_open_session(title="Junior Week", start_time="15:00:00", capacity=1)
		self.registration = self.register(self.ben)

	def register(self, person: str, session=None, **values):
		return make_registration(session or self.session, frappe.get_doc("Cmp Person", person), **values)

	def get_cards(self, user: str | None = None) -> list[dict]:
		return self.call(user or self.parent, get_home)["cards"]

	def get_status(self, registration) -> str:
		return frappe.db.get_value("Cmp Registration", registration.name, "status")

	def move_session(self, days: int):
		"""Let the camp week start in *days* days, and last five."""
		dates = {"start_date": add_days(nowdate(), days), "end_date": add_days(nowdate(), days + 5)}
		frappe.db.set_value("Cmp Session", self.session.name, dates)


class TestCards(HomeTestCase):
	def test_a_guardian_sees_the_cards_of_their_family(self):
		later = make_open_session(title="Fall Retreat", start_date=add_days(nowdate(), 90), end_date=None)
		self.register(self.anna, later)
		cards = self.get_cards()
		self.assertEqual(
			[(card["attendee_name"], card["session_title"], card["status"]) for card in cards],
			[
				("Ben Testfamily", "Junior Week", "Confirmed"),
				("Anna Testfamily", "Fall Retreat", "Confirmed"),
			],
		)
		self.assertEqual((cards[0]["registration"], cards[0]["can_cancel"]), (self.registration.name, True))
		self.assertTrue(self.call(self.parent, get_home)["can_register"])

	def test_a_child_is_on_nobody_elses_home(self):
		nobody = make_user("Camp Family")
		for user in (self.neighbor, self.lodger, nobody):
			with self.subTest(user):
				self.assertEqual(self.get_cards(user), [])

	def test_a_child_of_two_households_has_a_card_in_the_one_that_registered_them(self):
		father = make_user("Camp Family")
		dan = make_person("Dan", 40, user=father).name
		make_household("Reed", {dan: ADULT, self.ben: CHILD})
		self.assertEqual(self.get_cards(father), [])
		self.assertRaises(frappe.PermissionError, self.call, father, get_pass, self.registration.name)

	def test_the_guardian_keeps_the_card_after_the_eighteenth_birthday(self):
		frappe.get_doc("Cmp Person", self.ben).update({"birth_date": add_years(nowdate(), -18)}).save()
		self.assertEqual([card["attendee"] for card in self.get_cards()], [self.ben])
		self.assertEqual(self.call(self.parent, get_pass, self.registration.name)["attendee"], self.ben)
		self.assertRaises(frappe.PermissionError, self.call, self.parent, save_person, self.ben, "Benny")
		for user in (self.neighbor, self.lodger):
			self.assertEqual(self.get_cards(user), [])

		own = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, "user", own)
		self.assertEqual([card["attendee"] for card in self.get_cards(own)], [self.ben])
		self.call(self.parent, cancel_registration, self.registration.name, REASON)
		self.assertEqual(self.get_status(self.registration), "Cancelled")

	def test_the_card_follows_a_child_who_moves(self):
		away = make_user("Camp Family")
		dan = make_person("Dan", 40, user=away).name
		home = make_household("Reed", {dan: ADULT}).name
		frappe.get_doc("Cmp Person", self.ben).update({"family": home}).save()
		self.assertEqual(self.get_cards(), [])
		[card] = self.get_cards(away)
		self.assertEqual((card["registration"], card["can_cancel"]), (self.registration.name, True))

	def test_a_child_who_left_the_household_takes_the_card_along(self):
		household = frappe.get_doc("Cmp Household", self.home)
		household.members = [row for row in household.members if row.member != self.ben]
		household.save()
		self.assertEqual(self.get_cards(), [])
		self.assertRaises(
			frappe.PermissionError,
			self.call,
			self.parent,
			cancel_registration,
			self.registration.name,
			REASON,
		)

	def test_a_week_leaves_home_when_it_is_over(self):
		self.move_session(-5)
		self.assertEqual([card["can_cancel"] for card in self.get_cards()], [False])
		self.move_session(-6)
		self.assertEqual(self.get_cards(), [])

	def test_a_cancelled_card_stays_until_the_child_is_registered_again(self):
		self.registration.cancel("Sick")
		self.assertEqual([card["status"] for card in self.get_cards()], ["Cancelled"])
		again = self.register(self.ben)
		again.cancel("Sick")
		self.assertEqual([card["registration"] for card in self.get_cards()], [again.name])
		self.registration.reinstate()
		self.assertEqual([card["registration"] for card in self.get_cards()], [self.registration.name])
		self.registration.cancel("Sick")
		self.move_session(-1)
		self.assertEqual(self.get_cards(), [])

	def test_a_family_reads_that_the_camp_declined(self):
		session = make_open_session(
			sign_up_requires_approval=1, start_date=add_days(nowdate(), 60), end_date=None
		)
		registration = self.register(self.ben, session)
		self.assertEqual([card["status"] for card in self.get_cards()], ["Confirmed", "Pending"])
		registration.decline("The parents know why")
		cards = self.get_cards()
		self.assertIn("call the camp", cards[1]["note"])
		self.assertNotIn("know why", str(cards))


class TestPass(HomeTestCase):
	def test_the_code_on_the_pass_names_nobody(self):
		with patch("campit.home.get_qr_code", side_effect=lambda text: f"code of {text}"):
			camp_pass = self.call(self.parent, get_pass, self.registration.name)
			self.assertEqual(camp_pass["qr_code"], f"code of {self.registration.pass_key}")
			self.assertEqual((camp_pass["selection"], camp_pass["start_time"]), ("Camper", "15:00:00"))

			self.registration.cancel("Sick")
			self.assertIsNone(self.call(self.parent, get_pass, self.registration.name)["qr_code"])

	def test_the_pass_of_another_family_and_none_at_all_are_refused_alike(self):
		words = set()
		for user in (self.neighbor, self.lodger):
			for name in (self.registration.name, "CREG-NONE"):
				for method, *more in ((get_pass,), (cancel_registration, REASON)):
					with self.assertRaises(frappe.PermissionError) as refusal:
						self.call(user, method, name, *more)
					words.add(str(refusal.exception))
		self.assertEqual(len(words), 1)
		self.assertEqual(self.get_status(self.registration), "Confirmed")


class TestCancel(HomeTestCase):
	def cancel(self, reason: str = REASON):
		self.call(self.parent, cancel_registration, self.registration.name, reason)

	def test_the_place_goes_to_the_camper_who_waits(self):
		waiting = self.register(self.clara)
		self.assertEqual(self.get_status(waiting), "Waitlisted")
		self.cancel()
		self.assertEqual(self.get_status(waiting), "Confirmed")
		values = frappe.db.get_value("Cmp Registration", self.registration.name, ["status", "cancel_reason"])
		self.assertEqual(values, ("Cancelled", REASON))
		self.assertFalse(self.get_cards()[0]["can_cancel"])
		# A second tap, with another reason.
		self.cancel(CANCEL_REASONS[1])
		self.assertEqual(
			frappe.db.get_value("Cmp Registration", self.registration.name, "cancel_reason"), REASON
		)

	def test_a_reason_comes_from_the_list(self):
		self.assertRaises(frappe.ValidationError, self.cancel, "Declined by the camp")
		self.assertEqual(self.get_status(self.registration), "Confirmed")

	def test_a_family_cancels_until_the_week_starts(self):
		self.move_session(-1)
		self.assertRaisesRegex(frappe.ValidationError, "has started", self.cancel)
		self.assertEqual(self.get_status(self.registration), "Confirmed")

	def test_a_child_with_a_login_asks_a_parent_until_the_eighteenth_birthday(self):
		own = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, "user", own)
		self.assertFalse(self.get_cards(own)[0]["can_cancel"])
		self.assertFalse(self.call(own, get_pass, self.registration.name)["can_cancel"])
		with self.assertRaisesRegex(frappe.PermissionError, "ask a parent or guardian"):
			self.call(own, cancel_registration, self.registration.name, REASON)
		self.assertEqual(self.get_status(self.registration), "Confirmed")
		self.assertTrue(self.get_cards()[0]["can_cancel"])

		frappe.get_doc("Cmp Person", self.ben).update({"birth_date": add_years(nowdate(), -18)}).save()
		self.assertTrue(self.get_cards(own)[0]["can_cancel"])
		self.call(own, cancel_registration, self.registration.name, REASON)
		self.assertEqual(self.get_status(self.registration), "Cancelled")

	def test_an_adult_cancels_their_own_place(self):
		session = make_open_session()
		own = self.register(self.paul, session)
		self.call(self.lodger, cancel_registration, own.name, REASON)
		self.assertEqual(self.get_status(own), "Cancelled")
