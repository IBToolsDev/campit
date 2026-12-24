# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Forms screen: whose items a user sees, and what they can open."""

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.required_forms import add_response, mark_for_correction
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_required_forms import FormTestCase
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_profile
from campit.forms_page import get_forms
from campit.home import get_home, get_pass
from campit.tests.people import make_household, make_person, make_user


class FormsPageTestCase(FormTestCase):
	def read(self, user: str | None = None) -> dict[str, dict]:
		"""{person: what the user sees of them}."""
		return {row["person"]: row for row in self.call(user or self.parent, get_forms)["people"]}

	def get_states(self, person: str, user: str | None = None) -> dict[str, str]:
		return {item["label"]: item["state"] for item in self.read(user)[person]["items"]}

	def join_household(self, first_name: str, age: int, role: str, **values) -> str:
		person = make_person(first_name, age, **values).name
		household = frappe.get_doc("Cmp Household", self.home)
		household.append("members", {"member": person, "household_role": role})
		household.save()
		return person

	def make_week(self, days: int, **values):
		start = add_days(nowdate(), days)
		values = {"title": "Later Week", "start_date": start, "end_date": add_days(start, 4), **values}
		return make_open_session(**values)


class TestGetForms(FormsPageTestCase):
	def test_a_guardian_sees_what_each_child_needs(self):
		self.assertEqual(self.get_states(self.ben), {"Health form": "Missing", "Release Waiver": "Missing"})
		ben = self.read()[self.ben]
		self.assertEqual(
			[ben[key] for key in ("first_name", "photo", "ready", "signs_alone")], ["Ben", None, False, False]
		)
		self.assertEqual([item["opens"] for item in ben["items"]], ["health", "form"])

		add_response(self.waiver, self.registration)
		make_profile(self.ben, confirmed_by_family_on=nowdate())
		ben = self.read()[self.ben]
		self.assertEqual(({item["state"] for item in ben["items"]}, ben["ready"]), ({"Done"}, True))

	def test_home_and_the_pass_count_what_is_open(self):
		def read_to_do():
			[card] = self.call(self.parent, get_home)["cards"]
			self.assertEqual(self.call(self.parent, get_pass, card["registration"])["to_do"], card["to_do"])
			return card["to_do"]

		self.assertEqual(read_to_do(), [{"label": "2 to do", "route": "/forms"}])
		add_response(self.waiver, self.registration)
		self.assertEqual(read_to_do(), [{"label": "1 to do", "route": "/forms"}])
		make_profile(self.ben, confirmed_by_family_on=nowdate())
		self.assertEqual(read_to_do(), [])

	def test_nobody_else_sees_the_child(self):
		for user in (self.neighbor, self.lodger, make_user("Camp Family")):
			with self.subTest(user):
				self.assertEqual(self.call(user, get_forms), {"people": []})

	def test_a_registration_that_is_not_confirmed_asks_for_nothing(self):
		self.registration.db_set("status", "Pending")
		self.assertEqual(self.read(), {})

	def test_the_family_reads_what_to_correct(self):
		mark_for_correction(add_response(self.waiver, self.registration), "Please type your full name.")
		[item] = [item for item in self.read()[self.ben]["items"] if item["form"] == self.waiver.name]
		self.assertEqual((item["state"], item["note"]), ("Needs Correction", "Please type your full name."))

	def test_no_one_reads_that_a_form_is_confidential(self):
		make_form(title="Private", needed_for="Every Camper", is_confidential=1)
		for item in self.read()[self.ben]["items"]:
			self.assertNotIn("is_confidential", item)

	def test_what_covers_two_camp_weeks_stands_there_once(self):
		"""With the last camp week for which it is not done, because that covers the earlier one too. It is due before
		the earlier one all the same."""
		due_on = {item["form"]: item["due_on"] for item in self.read()[self.ben]["items"]}
		travel = make_form(title="Travel", needed_for="Every Camper", valid_for="Per Session")
		later = self.register(self.ben, self.make_week(60))
		found = {}
		for item in self.read()[self.ben]["items"]:
			found.setdefault(item["form"] or item["kind"], []).append(item["registration"])
		self.assertEqual(
			found,
			{
				"Health Form": [later.name],
				self.waiver.name: [later.name],
				travel.name: [self.registration.name, later.name],
			},
		)
		for item in self.read()[self.ben]["items"]:
			if item["form"] != travel.name:
				self.assertEqual(item["due_on"], due_on[item["form"]])

	def test_a_health_form_of_a_later_season_waits_for_its_season(self):
		self.registration.db_set("status", "Cancelled")
		self.register(self.ben, self.make_week(900))
		self.assertEqual(self.get_states(self.ben), {"Release Waiver": "Missing"})


class TestAdults(FormsPageTestCase):
	def test_a_child_of_adult_age_signs_alone(self):
		"""Also when the household still calls her a child. Her mother reads how far she is."""
		emma_user = make_user("Camp Family")
		emma = self.join_household("Emma", 18, CHILD, user=emma_user)
		registration = self.register(emma, self.make_week(60))
		mark_for_correction(add_response(self.waiver, registration), "This is not your name.")

		seen = self.read()[emma]
		self.assertTrue(seen["signs_alone"])
		self.assertEqual(
			self.get_states(emma), {"Health form": "Missing", "Release Waiver": "Needs Correction"}
		)
		self.assertEqual({(item["opens"], item["note"]) for item in seen["items"]}, {(None, None)})

		own = self.read(emma_user)
		self.assertEqual(list(own), [emma])
		self.assertFalse(own[emma]["signs_alone"])
		self.assertEqual([item["opens"] for item in own[emma]["items"]], ["health", "form"])
		self.assertEqual(own[emma]["items"][1]["note"], "This is not your name.")

	def test_a_guardian_reads_how_far_the_other_adults_of_the_household_are(self):
		session = self.make_week(60, session_type="Family Camp")
		dan_user = make_user("Camp Family")
		dan = self.join_household("Dan", 41, ADULT, user=dan_user)
		for person in (self.anna, dan, self.paul):
			self.register(person, session, household=self.home)
		alone = {person: row["signs_alone"] for person, row in self.read().items()}
		self.assertEqual(alone, {self.ben: False, self.anna: False, dan: True, self.paul: True})
		self.assertEqual({item["opens"] for item in self.read()[dan]["items"]}, {None})
		# An Other Adult has no say in the household, and sees only what is theirs.
		self.assertEqual(list(self.read(self.lodger)), [self.paul])

	def test_a_household_does_not_learn_what_another_one_registered(self):
		"""Dan registered himself before he came into this household."""
		dan = make_person("Dan", 41).name
		elsewhere = make_household("Reed", {dan: ADULT}).name
		registration = self.register(dan, self.make_week(60), household=elsewhere)
		self.assertEqual(registration.household, elsewhere)
		self.assertNotIn(dan, self.read())

	def test_a_child_with_a_login_reads_and_opens_nothing(self):
		user = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ben, "user", user)
		ben = self.read(user)[self.ben]
		self.assertEqual(({item["opens"] for item in ben["items"]}, ben["signs_alone"]), ({None}, False))
		[card] = self.call(user, get_home)["cards"]
		self.assertEqual((card["attendee"], card["to_do"]), (self.ben, []))


class TestPickupList(FormsPageTestCase):
	def setUp(self):
		super().setUp()
		self.lily = self.join_household("Lily", 7, CHILD)
		self.father = make_user("Camp Family")
		self.dan = self.join_household("Dan", 41, ADULT, user=self.father)
		session = self.make_week(60, session_type="Day Camp Week", health_form_needed="Not Needed")
		for child in (self.ben, self.lily):
			self.register(child, session, household=self.home)

	def test_a_guardian_confirms_it_once_for_all_children(self):
		for child in (self.ben, self.lily):
			self.assertEqual(self.get_states(child, self.father)["Pickup list"], "Missing")
		frappe.db.set_value("Cmp Household", self.home, "pickup_confirmed_on", nowdate())
		for child in (self.ben, self.lily):
			self.assertEqual(self.get_states(child, self.father)["Pickup list"], "Done")

	def test_who_must_not_collect_one_child_sees_neither_the_child_nor_the_list(self):
		restrict(self.ben, self.dan)
		self.assertEqual(self.get_states(self.lily, self.father), {"Release Waiver": "Missing"})
		self.assertNotIn(self.ben, self.read(self.father))
		self.assertIn("Pickup list", self.get_states(self.ben))
