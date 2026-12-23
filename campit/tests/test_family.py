# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a family changes in the web app: their own household and nobody else's."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_years, getdate, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.household import OTHER_ADULT, can_edit, get_guardians
from campit.family import add_person
from campit.tests.people import make_household, make_person, make_user


class FamilyTestCase(IntegrationTestCase):
	"""The Smiths: a guardian and an Other Adult with a login each, and a child. The Jones family next door."""

	def setUp(self):
		super().setUp()
		self.parent, self.lodger = make_user("Camp Family"), make_user("Camp Family")
		self.anna = make_person("Anna", 40, user=self.parent, primary_email=self.parent).name
		self.paul = make_person("Paul", 30, user=self.lodger).name
		self.ben = make_person("Ben", 9, gender="Male").name
		roles = {self.anna: ADULT, self.paul: OTHER_ADULT, self.ben: CHILD}
		self.home = make_household("Smith", roles, primary_contact=self.anna, city="Pine Hollow").name

		self.neighbor = make_user("Camp Family")
		self.ruth = make_person("Ruth", 40, user=self.neighbor).name
		self.clara = make_person("Clara", 9, gender="Female").name
		self.next_door = make_household("Jones", {self.ruth: ADULT, self.clara: CHILD}).name

	def call(self, user: str, method, *args, **kwargs):
		with self.set_user(user):
			return method(*args, **kwargs)

	def get_members(self, household: str) -> dict[str, str]:
		rows = frappe.get_doc("Cmp Household", household).members
		return {row.member: row.household_role for row in rows}


class TestAddPerson(FamilyTestCase):
	def setUp(self):
		super().setUp()
		self.child = {
			"first_name": "Lily",
			"last_name": "Smith",
			"gender": "Female",
			"birth_date": add_years(nowdate(), -7),
		}

	def test_a_guardian_adds_a_child_to_their_own_household(self):
		lily = self.call(self.parent, add_person, **self.child, graduation_year=getdate().year + 10)
		self.assertEqual(self.get_members(self.home)[lily["name"]], CHILD)
		self.assertEqual((lily["full_name"], lily["age"], lily["photo"]), ("Lily Smith", 7, None))
		self.assertTrue(lily["grade"].startswith("Grade"))
		self.assertTrue(can_edit(self.parent, lily["name"]))
		self.assertFalse(can_edit(self.neighbor, lily["name"]))

	def test_an_adult_whom_a_guardian_adds_is_a_guardian_and_an_other_adult_is_none(self):
		dan = self.call(self.parent, add_person, "Dan", "Smith", household_role=ADULT)["name"]
		eva = self.call(self.parent, add_person, "Eva", "Smith", household_role=OTHER_ADULT)["name"]
		self.assertEqual(get_guardians(self.home), [self.anna, dan])
		self.assertEqual(self.get_members(self.home)[eva], OTHER_ADULT)
		self.assertIsNone(frappe.db.get_value("Cmp Person", dan, "user"))

	def test_a_second_tap_adds_nobody(self):
		for values in (self.child, {"first_name": "Dan", "last_name": "", "household_role": ADULT}):
			with self.subTest(values):
				first = self.call(self.parent, add_person, **values)
				self.assertEqual(self.call(self.parent, add_person, **values), first)

	def test_someone_with_the_same_name_and_birth_date_is_not_added_twice(self):
		self.call(self.parent, add_person, **self.child)
		values = self.child | {"nickname": "Lil"}
		self.assertRaisesRegex(
			frappe.ValidationError, "already", self.call, self.parent, add_person, **values
		)

	def test_only_a_guardian_adds_people(self):
		self.assertRaises(frappe.PermissionError, self.call, self.lodger, add_person, **self.child)
		nobody = make_user("Camp Family")
		self.assertRaises(frappe.PermissionError, self.call, nobody, add_person, **self.child)
		self.assertEqual(len(self.get_members(self.home)), 3)

	def test_an_adult_without_a_household_gets_one(self):
		user = make_user("Camp Counselor")
		person = make_person("Micah", 20, user=user).name
		lily = self.call(user, add_person, **self.child)["name"]
		home = frappe.db.get_value("Cmp Person", person, "family")
		self.assertEqual(self.get_members(home), {person: ADULT, lily: CHILD})

	def test_what_the_camp_needs_is_asked(self):
		grown = add_years(nowdate(), -30)
		for change in (
			{"first_name": " "},
			{"first_name": "https://evil.example"},
			{"birth_date": None},
			{"birth_date": grown},
			{"birth_date": add_years(nowdate(), 1)},
			{"gender": None},
			{"gender": "Robot"},
			{"household_role": "Owner"},
			{"household_role": ADULT},
			{"primary_email": "not an address"},
		):
			with self.subTest(change), self.assertRaises(frappe.ValidationError):
				self.call(self.parent, add_person, **self.child | change)
