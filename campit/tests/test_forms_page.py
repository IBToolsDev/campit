# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Forms screen: whose items a user sees, and what they can open."""

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.derived import ADULT, CHILD, get_renewal_day
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.required_forms import add_response, mark_for_correction
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_required_forms import FormTestCase
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_profile
from campit.forms_page import get_forms
from campit.home import get_home, get_pass
from campit.tests.people import make_person, make_user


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

		self.assertEqual(read_to_do(), [{"label": "Forms to do: 2", "route": "/forms"}])
		add_response(self.waiver, self.registration)
		self.assertEqual(read_to_do(), [{"label": "Forms to do: 1", "route": "/forms"}])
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
		"""It opens for the last camp week for which it is not done, because that covers the earlier one too. The family
		reads the title and the due date of the earlier one all the same."""
		before = {item["form"]: self.get_week(item) for item in self.read()[self.ben]["items"]}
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
				self.assertEqual(self.get_week(item), before[item["form"]])

	def test_the_first_camp_week_that_is_open_gives_the_title_and_the_due_date(self):
		"""A signature that is over before the later camp week."""
		add_response(self.waiver, self.registration)
		week = self.make_week(60, title="Teen Week")
		self.register(self.ben, week)
		last = self.make_week(90, title="Canoe Trip")
		self.register(self.ben, last)
		response = frappe.get_last_doc("Cmp Form Response", {"question_set": self.waiver.name})
		response.db_set("valid_until", add_days(week.start_date, -1))
		[item] = [item for item in self.read()[self.ben]["items"] if item["form"] == self.waiver.name]
		self.assertEqual(item["state"], "Expired")
		self.assertEqual(item["session_title"], "Teen Week")
		self.assertLess(getdate(item["due_on"]), getdate(week.start_date))

	def get_week(self, item: dict) -> tuple:
		return item["session_title"], item["due_on"]

	def test_a_health_form_of_a_later_season_waits_for_its_season(self):
		"""With its consent. The family reads from which day on they can do it, and is not ready before."""
		make_waiver(title="Medical Consent", with_health_form=1)
		self.registration.db_set("status", "Cancelled")
		week = self.make_week(900)
		later = self.register(self.ben, week)
		first_day = get_renewal_day(week.start_date)
		found = {item["label"]: (item["opens"], item["opens_on"]) for item in self.read()[self.ben]["items"]}
		self.assertEqual(
			found,
			{
				"Health form": (None, first_day),
				"Medical Consent": (None, first_day),
				"Release Waiver": ("form", None),
			},
		)
		add_response(self.waiver, later)
		self.assertFalse(self.read()[self.ben]["ready"])
		self.assertEqual(self.call(self.parent, get_home)["cards"][0]["to_do"], [])

	def test_what_is_done_for_this_season_stands_beside_what_waits_for_the_next(self):
		make_waiver(title="Medical Consent", with_health_form=1)
		self.register(self.ben, self.make_week(900))
		make_profile(self.ben, confirmed_by_family_on=nowdate())
		found = [
			(item["label"], item["state"], item["opens"], item["opens_on"] is not None)
			for item in self.read()[self.ben]["items"]
			if item["form"] != self.waiver.name
		]
		self.assertEqual(
			found,
			[
				("Health form", "Done", "health", False),
				("Medical Consent", "Missing", "form", False),
				("Health form", "Expired", None, True),
				("Medical Consent", "Missing", None, True),
			],
		)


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

	def test_another_adult_of_the_household_is_on_neither_screen(self):
		"""Home and Forms have the same registrations. An adult tells their family about camp themselves."""
		session = self.make_week(60, session_type="Family Camp")
		dan_user = make_user("Camp Family")
		dan = self.join_household("Dan", 41, ADULT, user=dan_user)
		for person in (self.anna, dan, self.paul):
			self.register(person, session, household=self.home)
		for user, people in (
			(self.parent, {self.ben, self.anna}),
			(dan_user, {self.ben, dan}),
			(self.lodger, {self.paul}),
		):
			with self.subTest(user):
				self.assertEqual(self.read(user).keys(), people)
				self.assertEqual({card["attendee"] for card in self.get_cards(user)}, people)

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
