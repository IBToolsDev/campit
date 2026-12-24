# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a registration still needs, and the summary that it keeps."""

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.readiness import get_items, get_missing
from campit.cmp_camp.required_forms import add_response, mark_for_correction
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_required_forms import FormTestCase
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_profile


class TestItems(FormTestCase):
	def get_states(self, registration=None) -> dict[str, str]:
		items = get_items((registration or self.registration).name)
		return {item["label"]: item["state"] for item in items}

	def make_day_camp(self, **values):
		start = add_days(nowdate(), 60)
		return make_open_session(
			title="Day Camp",
			session_type="Day Camp Week",
			start_date=start,
			end_date=add_days(start, 4),
			**values,
		)

	def test_an_item_says_what_is_needed_by_when_and_where_to_do_it(self):
		self.waiver.update({"due_days_before": 10, "blocks_check_in": 1}).save()
		start = getdate(self.session.start_date)
		about = {
			"registration": self.registration.name,
			"person": self.ben,
			"session": self.session.name,
			"session_title": "Junior Week",
			"state": "Missing",
			"note": None,
			"blocks_check_in": True,
			"is_confidential": False,
		}
		self.assertEqual(
			get_items(self.registration.name),
			[
				{
					**about,
					"key": "health",
					"kind": "Health Form",
					"label": "Health form",
					"form": None,
					"due_on": add_days(start, -14),
					"opens": "health",
				},
				{
					**about,
					"key": self.waiver.name,
					"kind": "Form",
					"label": "Release Waiver",
					"form": self.waiver.name,
					"due_on": add_days(start, -10),
					"opens": "form",
				},
			],
		)

	def test_an_item_stays_when_it_is_done(self):
		self.assertEqual(len(get_missing(self.registration.name)), 2)
		response = add_response(self.waiver, self.registration)
		self.assertEqual(self.get_states(), {"Health form": "Missing", "Release Waiver": "Done"})
		self.assertEqual([item["kind"] for item in get_missing(self.registration.name)], ["Health Form"])

		mark_for_correction(response, "Please type your full name.")
		form = get_missing(self.registration.name)[1]
		self.assertEqual((form["state"], form["note"]), ("Needs Correction", "Please type your full name."))

	def test_only_a_confirmed_registration_of_a_camp_week_that_is_not_over_has_items(self):
		for status in ("Pending", "Waitlisted", "Cancelled"):
			with self.subTest(status):
				self.registration.db_set("status", status)
				self.assertEqual(self.get_states(), {})
		self.registration.db_set("status", "Confirmed")
		self.assertTrue(self.get_states())
		self.move_session(-6)
		frappe.clear_document_cache("Cmp Session", self.session.name)
		self.assertEqual(self.get_states(), {})

	def test_the_camp_week_says_who_needs_a_health_form(self):
		session = make_open_session(
			session_type="Family Camp",
			selections=[{"selection": "Adult"}, {"selection": "Cook", "is_staff": 1}],
			start_date=add_days(nowdate(), 90),
			end_date=None,
		)
		adult, child = self.register(self.anna, session), self.register(self.ben, session)
		cook = self.register(self.paul, session, selection="Cook", override_reason="We know him.")
		for needed, expected in (
			("Every Camper", (True, True, False)),
			("Children Only", (False, True, False)),
			("Not Needed", (False, False, False)),
		):
			session.reload().update({"health_form_needed": needed}).save()
			with self.subTest(needed):
				found = tuple("Health form" in self.get_states(row) for row in (adult, child, cook))
				self.assertEqual(found, expected)

	def test_someone_of_adult_age_is_no_child_whatever_their_household_calls_them(self):
		session = self.make_day_camp(health_form_needed="Children Only")
		registration = self.register(self.ben, session)
		self.assertEqual(set(self.get_states(registration)), {"Health form", "Pickup list", "Release Waiver"})
		frappe.db.set_value("Cmp Person", self.ben, "birth_date", add_days(nowdate(), -18 * 366))
		self.assertEqual(set(self.get_states(registration)), {"Release Waiver"})

	def test_the_health_form_and_the_pickup_list_count_for_one_season(self):
		registration = self.register(self.ben, self.make_day_camp())
		household = frappe.get_doc("Cmp Household", self.home)
		profile = make_profile(self.ben)
		for day, state in ((None, "Missing"), (add_days(nowdate(), -500), "Expired"), (nowdate(), "Done")):
			with self.subTest(state):
				profile.reload().update({"confirmed_by_family_on": day}).save()
				household.reload().update({"pickup_confirmed_on": day}).save()
				states = self.get_states(registration)
				self.assertEqual((states["Health form"], states["Pickup list"]), (state, state))

	def test_nobody_can_do_the_health_form_of_a_later_season_yet(self):
		"""What is written today counts for the season of today."""
		start = add_days(nowdate(), 900)
		registration = self.register_for(start)
		items = {item["kind"]: item for item in get_items(registration.name)}
		self.assertEqual((items["Health Form"]["opens"], items["Form"]["opens"]), (None, "form"))

	def test_a_consent_of_the_health_form_is_signed_there_until_the_health_form_is_done(self):
		consent = make_waiver(title="Medical Consent", with_health_form=1)

		def get_place(registration) -> str:
			[item] = [item for item in get_items(registration.name) if item["form"] == consent.name]
			return item["opens"]

		self.assertEqual(get_place(self.registration), "health")
		make_profile(self.ben, confirmed_by_family_on=nowdate())
		self.assertEqual(get_place(self.registration), "form")
		no_health = self.register_for(add_days(nowdate(), 90), health_form_needed="Not Needed")
		self.assertEqual(get_place(no_health), "form")

	def test_a_form_for_each_camp_week_has_a_key_for_each(self):
		form = make_form(title="Travel", needed_for="Every Camper", valid_for="Per Session")
		later = self.register_for(add_days(nowdate(), 90))
		keys = {
			item["key"]
			for registration in (self.registration, later)
			for item in get_items(registration.name)
			if item["form"] == form.name
		}
		self.assertEqual(len(keys), 2)
