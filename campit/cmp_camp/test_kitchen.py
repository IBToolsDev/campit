# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The kitchen sheet: for how many the cook cooks at each moment of a day, and what the kitchen learns about them."""

import frappe
from frappe.utils import nowdate

from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.kitchen import get_kitchen
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.review import review
from campit.cmp_health.test_review import change_as_family
from campit.cmp_staff.duty import DIRECTOR, GATE, NURSE
from campit.depart import release
from campit.tests.clock import at
from campit.tests.people import make_person, make_user
from campit.tests.test_arrive import GateTestCase

SHEET = "Camp Kitchen Sheet"
NOBODY = {"campers": 0, "staff": 0}


class KitchenTestCase(GateTestCase):
	"""Explorer Week begins today, and Ben, Mia and a cook come to it."""

	def setUp(self):
		super().setUp()
		for registration in (self.bens, self.mias, self.place):
			registration.db_set("status", "Cancelled")
		self.first_day = self.make_running_week("Explorer Week", 0, 5, health_form_needed="Not Needed")
		self.bens, self.mias = (self.register(person, self.first_day) for person in (self.ben, self.mia))
		self.cook = self.register(make_person("Martha", 44), self.first_day, selection="Counselor")

	def get_sheet(self, user: str = DIRECTOR) -> frappe._dict:
		return self.call(self.users[user], get_kitchen)

	def get_diets(self) -> dict[str, tuple[int, int]]:
		return {row["diet"]: (row["here"], row["to_come"]) for row in self.get_sheet().diets}

	def finish_form(self, person, **values):
		return make_profile(
			person.name, confirmed_by_family_on=nowdate(), **{"has_allergies": "No", **values}
		)


class TestNumbers(KitchenTestCase):
	def test_the_first_day(self):
		everyone = {"campers": 2, "staff": 1}
		sheet = self.get_sheet()
		self.assertEqual((sheet.here, sheet.to_come), (NOBODY, everyone))

		[stay] = self.arrive(self.bens)["arrived"]
		sheet = self.get_sheet()
		self.assertEqual(
			(sheet.here, sheet.to_come), ({"campers": 1, "staff": 0}, {"campers": 1, "staff": 1})
		)

		make_check_in(self.mias)
		make_check_in(self.cook)
		sheet = self.get_sheet()
		self.assertEqual((sheet.here, sheet.to_come), (everyone, NOBODY))

		# Gone home before lunch.
		self.call(self.users[GATE], release, [stay["check_in"]], {"key": self.lea.name})
		sheet = self.get_sheet()
		self.assertEqual((sheet.here, sheet.to_come), ({"campers": 1, "staff": 1}, NOBODY))

	def test_one_sheet_counts_every_camp_week(self):
		day_camp = self.make_day_camp()
		tom, ada = (self.register(make_person(name, 8), day_camp) for name in ("Tom", "Ada"))
		for registration in (self.bens, self.mias, self.cook, tom):
			make_check_in(registration)
		sheet = self.get_sheet()
		self.assertEqual(
			(sheet.here, sheet.to_come), ({"campers": 3, "staff": 1}, {"campers": 1, "staff": 0})
		)

		# In the evening the day camp is at home, and nobody comes any more tomorrow but its campers.
		with at(f"{self.day(1)} 07:00"):
			sheet = self.get_sheet()
			self.assertEqual(sheet.here, {"campers": 2, "staff": 1})
			self.assertEqual(sheet.to_come, {"campers": 2, "staff": 0})
			self.assertEqual(sheet.at.hour, 7)
		self.assertEqual(ada.status, "Confirmed")

	def test_someone_of_two_camp_weeks_eats_once(self):
		make_check_in(self.cook)
		martha = frappe.get_doc("Cmp Person", self.cook.attendee)
		self.register(martha, self.make_day_camp(), selection="Counselor")
		sheet = self.get_sheet()
		self.assertEqual((sheet.here["staff"], sheet.to_come["staff"]), (1, 0))

	def test_one_diet_in_two_spellings(self):
		self.finish_form(self.ben, has_special_diet="Yes", diet="Vegetarian")
		self.finish_form(self.mia, has_special_diet="Yes", diet=" vegetarian. ")
		self.finish_form(frappe.get_doc("Cmp Person", self.cook.attendee))
		self.arrive(self.bens)
		tom = make_person("Tom", 9)
		self.register(tom, self.first_day)
		self.assertEqual(
			self.get_diets(), {"Vegetarian": (1, 1), "No special diet": (0, 1), "Not known": (0, 1)}
		)
		self.finish_form(tom, has_special_diet="Yes", diet="No pork")
		# The plain ones stand below the diets, whatever their number.
		self.assertEqual(list(self.get_diets()), ["Vegetarian", "No pork", "No special diet"])


class TestAllergies(KitchenTestCase):
	def get_rows(self) -> dict[str, dict]:
		return {row["name"]: row for row in self.get_sheet().allergies}

	def test_who_must_not_eat_what(self):
		cabin = make_cabin().name
		self.bens.db_set("cabin", cabin)
		self.arrive(self.bens)
		severe = {"allergy_severity": "Severe", "needs_epinephrine": "Yes"}
		self.finish_form(self.ben, has_allergies="Yes", food_allergies="Peanuts", **severe)
		self.finish_form(self.mia, has_allergies="Yes", food_allergies="Milk", needs_epinephrine="No")
		rows = self.get_rows()
		self.assertEqual(
			rows["Ben Testfamily"],
			{
				"name": "Ben Testfamily",
				"photo": None,
				"cabin": cabin,
				"is_here": True,
				"food_allergies": "Peanuts",
				"before_change": None,
				"needs_epinephrine": True,
				"ask_nurse": False,
			},
		)
		mia = rows["Mia Testfamily"]
		self.assertEqual(
			(mia["is_here"], mia["food_allergies"], mia["needs_epinephrine"]), (False, "Milk", False)
		)

	def test_a_warning_does_not_vanish_with_a_change_of_the_family(self):
		profile = self.finish_form(
			self.ben, has_allergies="Yes", food_allergies="Peanuts", needs_epinephrine="Yes"
		)
		self.call(self.users[NURSE], review, profile.name, "Reviewed", None, None, profile.reload().version)
		change_as_family(profile, food_allergies=None, needs_epinephrine="No")
		row = self.get_rows()["Ben Testfamily"]
		self.assertEqual(
			(row["food_allergies"], row["before_change"], row["needs_epinephrine"]), (None, "Peanuts", True)
		)

	def test_ask_the_nurse_about_whoever_is_here_and_unknown(self):
		self.arrive(self.bens, self.mias)
		self.finish_form(self.mia)
		self.assertEqual(self.get_rows().keys(), {"Ben Testfamily"})
		self.assertTrue(self.get_rows()["Ben Testfamily"]["ask_nurse"])
		# Yes, and nobody said to what.
		frappe.db.set_value("Cmp Health Profile", {"person": self.mia.name}, "has_allergies", "Yes")
		self.assertEqual(self.get_rows().keys(), {"Ben Testfamily", "Mia Testfamily"})
		self.finish_form(self.ben)
		self.assertEqual(self.get_rows().keys(), {"Mia Testfamily"})


class TestWhatTheKitchenReads(KitchenTestCase):
	def test_no_other_health_fact_is_in_it(self):
		facts = {
			"conditions": "Zebrafish",
			"medical_notes": "Zebrafish",
			"activity_limits": "Zebrafish",
			"has_activity_limits": "Yes",
			"has_conditions": "Yes",
			"physician_name": "Zebrafish",
		}
		epinephrine = {"has_allergies": "Yes", "allergies": "Zebrafish stings", "needs_epinephrine": "Yes"}
		profile = self.finish_form(self.ben, **epinephrine, **facts)
		self.call(
			self.users[NURSE],
			review,
			profile.name,
			"Reviewed",
			"Zebrafish",
			"Zebrafish",
			profile.reload().version,
		)
		make_medication(self.ben.name, medication_name="Zebrafish")
		self.finish_form(self.mia, has_allergies="Yes", food_allergies="Milk")
		self.arrive(self.bens, self.mias)

		for user in (DIRECTOR, NURSE):
			with self.subTest(user):
				sheet = self.get_sheet(user)
				self.assertEqual(sheet.keys(), {"at", "here", "to_come", "diets", "allergies"})
				self.assertNotIn("Zebrafish", frappe.as_json(sheet))
				# Stung by a bee is nothing for the cook.
				self.assertEqual([row["name"] for row in sheet.allergies], ["Mia Testfamily"])
				page = self.call(
					self.users[user], frappe.get_print, "Cmp Session", self.first_day.name, SHEET
				)
				self.assertNotIn("Zebrafish", page)
				self.assertNotIn("Ben Testfamily", page)

	def test_the_sheet_says_all_of_it(self):
		make_check_in(self.bens)
		make_check_in(self.cook)
		self.finish_form(
			self.mia, has_allergies="Yes", food_allergies="Milk & cream", needs_epinephrine="Yes"
		)
		page = self.call(self.users[DIRECTOR], frappe.get_print, "Cmp Session", self.week.name, SHEET)
		for words in (
			"Mia Testfamily",
			"Milk &amp; cream",
			"Needs epinephrine",
			"Still to come today",
			"Ask the nurse.",
			"Everyone who is at camp",
			"For staff of this camp week. Please shred it after camp.",
		):
			with self.subTest(words):
				self.assertIn(words, page)

	def test_the_health_center_can_be_off(self):
		self.set_switch("enable_health_center", 0)
		self.finish_form(self.ben, has_allergies="Yes", food_allergies="Peanuts")
		self.assertEqual([row["name"] for row in self.get_sheet().allergies], ["Ben Testfamily"])

	def make_safeguarding(self) -> str:
		user = make_user("Camp Family")
		frappe.get_doc("User", user).add_roles("Camp Safeguarding")
		return user

	def test_nobody_else_gets_it(self):
		others = {
			"the gate": self.users[GATE],
			"the family": make_user("Camp Family"),
			"finance": make_user("Camp Treasurer"),
			"child safety": self.make_safeguarding(),
			"a guest": "Guest",
		}
		for who, user in others.items():
			with self.subTest(who), self.set_user(user):
				self.assertRaises(frappe.PermissionError, get_kitchen)
