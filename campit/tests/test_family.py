# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a family changes in the web app: their own household and nobody else's."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_years, getdate, nowdate

from campit.accounts import get_address
from campit.cmp_camp.consent import allowed, people_to_invite, record
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.household import OTHER_ADULT, can_edit, get_family_children, get_guardians
from campit.family import add_person, get_family, save_household, save_person, save_preferences
from campit.tests.people import make_household, make_person, make_user


class FamilyTestCase(IntegrationTestCase):
	"""The Smiths: a guardian and an Other Adult with a login each, and a child. The Jones family next door."""

	def setUp(self):
		super().setUp()
		self.parent, self.lodger = make_user("Camp Family"), make_user("Camp Family")
		self.anna = make_person("Anna", 40, user=self.parent, primary_email=get_address(self.parent)).name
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

	def test_a_pupil_of_eighteen_is_a_child_of_the_family(self):
		self.child["birth_date"] = add_years(nowdate(), -18)
		this_year = getdate().year
		for year in (None, this_year - 2):
			with self.subTest(year), self.assertRaisesRegex(frappe.ValidationError, "Add them as an adult"):
				self.call(self.parent, add_person, **self.child, graduation_year=year)
		lily = self.call(self.parent, add_person, **self.child, graduation_year=this_year + 1)["name"]
		self.assertEqual(self.get_members(self.home)[lily], CHILD)
		self.assertIn(lily, get_family_children(self.parent))
		self.assertFalse(can_edit(self.parent, lily))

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


class TestGetFamily(FamilyTestCase):
	def test_a_guardian_sees_their_own_household_only(self):
		family = self.call(self.parent, get_family)
		self.assertTrue(family["can_edit"])
		self.assertEqual(family["household"]["city"], "Pine Hollow")
		self.assertEqual([adult["name"] for adult in family["adults"]], [self.anna, self.paul])
		self.assertEqual([child["name"] for child in family["children"]], [self.ben])
		self.assertEqual(family["children"][0]["birth_date"], getdate(add_years(nowdate(), -9)))
		self.assertEqual([adult["can_edit"] for adult in family["adults"]], [True, False])
		self.assertEqual([adult["has_account"] for adult in family["adults"]], [True, True])

	def test_an_other_adult_sees_who_lives_there_and_no_details(self):
		family = self.call(self.lodger, get_family)
		self.assertFalse(family["can_edit"])
		anna, paul = family["adults"]
		ben = family["children"][0]
		for person in (anna, ben):
			self.assertEqual(
				set(person),
				{"name", "first_name", "full_name", "is_you", "can_edit"}
				| ({"is_guardian"} if person is anna else set()),
			)
			self.assertFalse(person["can_edit"])
		self.assertTrue(paul["is_you"] and paul["can_edit"])
		self.assertIn("primary_phone", paul)

	def test_a_child_of_two_households_shows_in_both(self):
		household = frappe.get_doc("Cmp Household", self.next_door)
		household.append("members", {"member": self.ben, "household_role": CHILD})
		household.save()
		for user in (self.parent, self.neighbor):
			children = self.call(user, get_family)["children"]
			self.assertIn((self.ben, True), [(child["name"], child["can_edit"]) for child in children])

	def test_someone_without_a_household_or_a_person(self):
		user = make_user("Camp Counselor")
		self.assertRaises(frappe.PermissionError, self.call, user, get_family)
		person = make_person("Micah", 20, user=user).name
		family = self.call(user, get_family)
		self.assertEqual([adult["name"] for adult in family["adults"]], [person])
		self.assertIsNone(family["household"]["family_name"])
		self.assertTrue(family["can_edit"])


class TestSavePerson(FamilyTestCase):
	def get(self, person: str, field: str):
		return frappe.db.get_value("Cmp Person", person, field)

	def test_who_changes_whom(self):
		for user, person in (
			(self.parent, self.anna),
			(self.parent, self.ben),
			(self.lodger, self.paul),
			(self.neighbor, self.clara),
		):
			with self.subTest(user=user, person=person):
				self.call(user, save_person, person, nickname="Sunny")
				self.assertEqual(self.get(person, "nickname"), "Sunny")

		refusals = set()
		for user, person in (
			(self.parent, self.paul),
			(self.parent, self.clara),
			(self.parent, "CPER-none"),
			(self.lodger, self.ben),
			(self.lodger, self.anna),
			(self.neighbor, self.ben),
		):
			with self.subTest(user=user, person=person):
				with self.assertRaises(frappe.PermissionError) as refusal:
					self.call(user, save_person, person, nickname="Mine")
				refusals.add(str(refusal.exception))
		self.assertEqual(len(refusals), 1, "The words tell who exists")

	def test_a_second_guardian_changes_the_children_and_not_the_other_adult(self):
		dan = self.call(self.parent, add_person, "Dan", "Smith", household_role=ADULT)["name"]
		user = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", dan, "user", user)
		self.call(user, save_person, self.ben, nickname="Benny")
		self.assertRaises(frappe.PermissionError, self.call, user, save_person, self.anna, nickname="Annie")

	def test_what_is_left_out_keeps_the_value_that_someone_else_saved(self):
		self.call(self.parent, save_person, self.ben, nickname="Benny")
		self.call(self.parent, save_person, self.ben, graduation_year=2036)
		self.assertEqual(self.get(self.ben, "nickname"), "Benny")
		self.assertTrue(self.get(self.ben, "grade"))
		self.call(self.parent, save_person, self.ben, nickname="", graduation_year=0)
		self.assertFalse(self.get(self.ben, "nickname") or self.get(self.ben, "grade"))

	def test_a_wrong_detail_is_refused(self):
		for person, change in (
			(self.ben, {"first_name": ""}),
			(self.ben, {"birth_date": ""}),
			(self.ben, {"birth_date": add_years(nowdate(), -30)}),
			(self.ben, {"birth_date": "soon"}),
			(self.ben, {"gender": ""}),
			(self.anna, {"birth_date": add_years(nowdate(), -3)}),
			(self.anna, {"primary_phone": "call me"}),
		):
			with self.subTest(change), self.assertRaises(frappe.ValidationError):
				self.call(self.parent, save_person, person, **change)

	def test_an_adult_does_not_become_a_child(self):
		"""Nor in two steps. Those without a household, and those whom it calls a child, are adults by their age."""
		lone, grown = make_user("Camp Family"), make_user("Camp Family")
		micah = make_person("Micah", 35, user=lone).name
		emma = make_person("Emma", 20, user=grown, gender="Female").name
		household = frappe.get_doc("Cmp Household", self.home)
		household.append("members", {"member": emma, "household_role": CHILD}).insert()
		for user, person in ((lone, micah), (grown, emma)):
			for birth_date in (add_years(nowdate(), -16), ""):
				with self.subTest(person, birth_date=birth_date), self.assertRaises(frappe.ValidationError):
					self.call(user, save_person, person, birth_date=birth_date)
			self.call(
				user,
				save_person,
				person,
				birth_date=add_years(nowdate(), -25),
				graduation_year=getdate().year + 1,
			)
			self.assertEqual(self.get(person, "age"), 25)

	def test_a_child_with_a_login_leaves_their_age_and_the_photos_to_a_parent(self):
		"""With the birth date of an adult they would sign their own forms."""
		child = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, {"user": child, "photo_permission": "Not Allowed"})
		self.assertTrue(self.call(child, get_family)["needs_guardian"])
		self.assertFalse(self.call(self.parent, get_family)["needs_guardian"])
		stored = frappe.get_doc("Cmp Person", self.ben).as_dict()
		in_school = {"birth_date": add_years(nowdate(), -19), "graduation_year": getdate().year + 1}
		for change in (
			in_school,
			{"birth_date": add_years(nowdate(), -10)},
			{"graduation_year": in_school["graduation_year"]},
			{"photo_permission": "Allowed"},
		):
			with (
				self.subTest(change),
				self.assertRaisesRegex(frappe.PermissionError, "ask a parent or guardian"),
			):
				self.call(child, save_person, self.ben, nickname="Benny", **change)
		self.assertEqual(frappe.get_doc("Cmp Person", self.ben).as_dict(), stored)

		self.call(child, save_person, self.ben, nickname="Benny")
		self.assertEqual(self.get(self.ben, "nickname"), "Benny")
		self.call(self.parent, save_person, self.ben, photo_permission="Allowed", graduation_year=2036)
		self.assertEqual(self.get(self.ben, "photo_permission"), "Allowed")

	def test_a_minor_without_a_household_does_not_make_themselves_an_adult(self):
		user = make_user("Camp Counselor")
		person = make_person("Micah", 16, user=user).name
		grown = add_years(nowdate(), -19)
		self.assertRaises(frappe.PermissionError, self.call, user, save_person, person, birth_date=grown)

	def test_a_camper_of_adult_age_answers_for_themselves(self):
		user = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, {"user": user, "birth_date": add_years(nowdate(), -18)})
		self.assertFalse(self.call(user, get_family)["needs_guardian"])
		year = getdate().year + 1
		self.call(user, save_person, self.ben, photo_permission="Not Allowed", graduation_year=year)
		self.assertEqual(self.get(self.ben, "photo_permission"), "Not Allowed")
		self.assertRaises(
			frappe.PermissionError, self.call, self.parent, save_person, self.ben, photo_permission="Allowed"
		)

	def test_a_young_parent_can_still_change_their_phone(self):
		frappe.db.set_value("Cmp Person", self.anna, "birth_date", add_years(nowdate(), -17))
		self.call(self.parent, save_person, self.anna, primary_phone="+1 555 0177")
		self.assertEqual(self.get(self.anna, "primary_phone"), "+1 555 0177")


class TestSaveHousehold(FamilyTestCase):
	def test_only_a_guardian_changes_the_address(self):
		self.call(self.parent, save_household, address_line1="1 Oak Street", country="Canada")
		household = frappe.get_doc("Cmp Household", self.home)
		self.assertEqual((household.address_line1, household.city), ("1 Oak Street", "Pine Hollow"))
		self.assertRaises(frappe.PermissionError, self.call, self.lodger, save_household, city="Here")
		self.assertRaises(frappe.ValidationError, self.call, self.parent, save_household, family_name=" ")
		self.assertFalse(frappe.db.get_value("Cmp Household", self.next_door, "address_line1"))

	def test_an_adult_without_a_household_gets_one(self):
		user = make_user("Camp Counselor")
		person = make_person("Micah", 20, user=user).name
		self.call(user, save_household, city="Pine Hollow")
		home = frappe.db.get_value("Cmp Person", person, "family")
		self.assertEqual(frappe.db.get_value("Cmp Household", home, "city"), "Pine Hollow")


class TestSavePreferences(FamilyTestCase):
	def get_switches(self, messages: dict) -> dict[str, bool]:
		return {row["purpose"]: row["is_on"] for row in messages["purposes"]}

	def count_answers(self) -> int:
		return frappe.db.count("Cmp Communication Consent", {"person": self.anna})

	def test_a_switch_keeps_one_answer_from_the_camp_app(self):
		for _tap in range(2):
			messages = self.call(self.parent, save_preferences, emails={"Camp Promotions": True})
		self.assertTrue(self.get_switches(messages)["Camp Promotions"])
		self.assertEqual(self.count_answers(), 1)
		consent = frappe.get_last_doc("Cmp Communication Consent", {"person": self.anna})
		self.assertEqual((consent.method, consent.status, consent.channel), ("Camp App", "Given", "Email"))
		self.assertFalse(frappe.db.exists("Cmp Communication Consent", {"person": self.paul}))

	def test_an_offer_that_nobody_answered_can_be_refused(self):
		"""The switch is off, and an invitation to the next season would come all the same."""

		def get_refusable(messages: dict) -> list[str]:
			return [row["purpose"] for row in messages["purposes"] if row["can_refuse"]]

		messages = self.call(self.parent, get_family)["messages"]
		self.assertFalse(self.get_switches(messages)["Camp Promotions"])
		self.assertEqual(get_refusable(messages), ["Camp Promotions"])
		self.assertEqual(self.count_answers(), 0)

		for _tap in range(2):
			messages = self.call(self.parent, save_preferences, emails={"Camp Promotions": False})
		self.assertEqual(get_refusable(messages), [])
		self.assertEqual(self.count_answers(), 1)
		self.assertEqual(people_to_invite([self.anna, self.paul]), {self.paul})

		messages = self.call(self.parent, save_preferences, emails={"Camp Promotions": True})
		self.assertEqual(get_refusable(messages), [])
		self.call(self.parent, save_preferences, emails={"Camp Promotions": False})
		self.assertEqual(self.count_answers(), 3)

		# News that is off and on again brings the invitation back, and the screen says so.
		for is_on in (False, True):
			messages = self.call(self.parent, save_preferences, emails={"Camp Updates": is_on})
			self.assertEqual(get_refusable(messages), ["Camp Promotions"] if is_on else [])
			self.assertEqual(people_to_invite([self.anna]), {self.anna} if is_on else set())
		messages = self.call(self.parent, save_preferences, emails={"Camp Promotions": False})
		self.assertEqual((get_refusable(messages), people_to_invite([self.anna])), ([], set()))

	def test_what_an_unsubscribe_link_turned_off_can_be_turned_on_again(self):
		record(self.anna, "Email", "Camp Updates", "Withdrawn", "Unsubscribe Link")
		messages = self.call(self.parent, get_family)["messages"]
		self.assertFalse(self.get_switches(messages)["Camp Updates"])
		self.call(self.parent, save_preferences, emails={"Camp Updates": True})
		self.assertTrue(allowed(self.anna, "Email", "Camp Updates"))

	def test_emails_about_safety_and_unknown_purposes_have_no_switch(self):
		for purpose in ("Camp Safety", "No Such Purpose"):
			with self.subTest(purpose):
				self.assertRaises(
					frappe.ValidationError, self.call, self.parent, save_preferences, emails={purpose: False}
				)

	def test_texts_go_to_the_number_that_said_yes(self):
		self.assertRaises(frappe.ValidationError, self.call, self.parent, save_preferences, texts=True)
		self.call(self.parent, save_person, self.anna, primary_phone="+1 555 0177")
		self.assertTrue(self.call(self.parent, save_preferences, texts=True)["texts"])
		self.assertTrue(allowed(self.anna, "SMS", "Camp Safety"))

		self.call(self.parent, save_person, self.anna, primary_phone="+1 555 0188")
		self.assertFalse(self.call(self.parent, get_family)["messages"]["texts"])
		self.call(self.parent, save_preferences, texts=True)
		self.assertFalse(self.call(self.parent, save_preferences, texts=False)["texts"])

	def test_an_address_that_the_site_never_writes_to_says_so(self):
		self.assertFalse(self.call(self.parent, get_family)["messages"]["is_email_blocked"])
		unsubscribe = {
			"doctype": "Email Unsubscribe",
			"email": get_address(self.parent),
			"global_unsubscribe": 1,
		}
		frappe.get_doc(unsubscribe).insert(ignore_permissions=True)
		self.assertTrue(self.call(self.parent, get_family)["messages"]["is_email_blocked"])
