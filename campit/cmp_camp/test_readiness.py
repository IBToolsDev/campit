# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a registration still needs, and the summary that it keeps."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.derived import get_renewal_day
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.readiness import (
	get_items,
	get_missing,
	get_missing_names,
	refresh_open,
	save_summaries,
)
from campit.cmp_camp.required_forms import add_response, mark_for_correction, receive_on_paper
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_required_forms import FormTestCase
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_profile
from campit.tests.people import make_person, make_user


def get_onload(registration: str) -> dict:
	"""What the page of *registration* gets with it."""
	doc = frappe.get_doc("Cmp Registration", registration)
	doc.run_method("onload")
	return doc.get("__onload") or {}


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
			"response": None,
			"note": None,
			"blocks_check_in": True,
			"is_confidential": False,
			"opens_on": None,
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
			("Every Camper", (True, True, True)),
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
		first_day = get_renewal_day(start)
		items = {item["kind"]: item for item in get_items(registration.name)}
		self.assertEqual(
			{kind: (item["opens"], item["opens_on"]) for kind, item in items.items()},
			{"Health Form": (None, first_day), "Form": ("form", None)},
		)
		[now] = [item for item in get_items(self.registration.name) if item["kind"] == "Health Form"]
		self.assertNotEqual(now["key"], items["Health Form"]["key"], "One does not cover the other")

	def test_a_consent_of_the_health_form_waits_with_it_for_a_later_season(self):
		consent = make_waiver(title="Medical Consent", with_health_form=1)
		start = add_days(nowdate(), 900)
		registration = self.register_for(start)

		def get_consent() -> tuple:
			[item] = [item for item in get_items(registration.name) if item["form"] == consent.name]
			return item["state"], item["opens"], item["opens_on"]

		self.assertEqual(get_consent(), ("Missing", None, get_renewal_day(start)))
		add_response(consent, registration)
		self.assertEqual(get_consent(), ("Done", "form", None))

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


class TestOffice(FormTestCase):
	"""What the office reads on the page of a registration."""

	def open(self, user: str, registration=None) -> dict:
		return self.call(user, get_onload, (registration or self.registration).name)

	def test_the_office_sees_the_items_and_nobody_else(self):
		mark_for_correction(add_response(self.waiver, self.registration), "Please type your full name.")
		opened = self.open(make_user("Camp Office"))
		self.assertEqual(
			[(item["label"], item["state"], item["note"]) for item in opened["items"]],
			[
				("Health form", "Missing", None),
				("Release Waiver", "Needs Correction", "Please type your full name."),
			],
		)
		self.assertFalse(opened["needs_account"])
		for profile in ("Camp Nurse", "Camp Treasurer"):
			with self.subTest(profile):
				self.assertNotIn("items", self.open(make_user(profile)))

	def test_the_office_reads_that_an_adult_cannot_sign(self):
		"""Nobody else signs for them, so they need an account or a paper."""
		session = make_open_session(start_date=add_days(nowdate(), 90), end_date=None)
		session.update({"health_form_needed": "Not Needed"}).save()
		emma = make_person("Emma", 18).name
		registration = self.register(emma, session, household=self.home)
		office = make_user("Camp Office")
		self.assertTrue(self.open(office, registration)["needs_account"])
		receive_on_paper(self.waiver.name, registration.name, nowdate())
		self.assertFalse(self.open(office, registration)["needs_account"])


class TestSummary(FormTestCase):
	"""`forms_status` and `missing_items`, and each change that brings them up to date."""

	def setUp(self):
		super().setUp()
		# The waiver came after the registration.
		self.refresh_all()

	def get_summary(self, registration=None) -> tuple[str | None, str | None]:
		name = (registration or self.registration).name
		return frappe.db.get_value("Cmp Registration", name, ["forms_status", "missing_items"])

	def refresh_all(self):
		"""The nightly job, whose commit would keep what this test makes."""
		with patch.object(frappe.db, "commit"):
			refresh_open()

	def test_a_registration_has_it_from_its_first_save(self):
		registration = self.register_for(add_days(nowdate(), 60))
		self.assertEqual(self.get_summary(registration), ("Missing", "Health form\nRelease Waiver"))

	def test_it_ends_with_the_place_and_comes_back_with_it(self):
		self.registration.cancel("Ill")
		self.assertEqual(self.get_summary(), (None, None))
		self.registration.reinstate()
		self.assertEqual(self.get_summary(), ("Missing", "Health form\nRelease Waiver"))

	def test_it_follows_a_move_to_another_camp_week(self):
		start = add_days(nowdate(), 60)
		other = make_open_session(start_date=start, end_date=None, health_form_needed="Not Needed")
		self.registration.move(other.name)
		self.assertEqual(self.get_summary(), ("Missing", "Release Waiver"))

	def test_a_browser_cannot_write_it(self):
		self.registration.reload().update({"forms_status": "Complete", "missing_items": None}).save()
		self.assertEqual(self.get_summary(), ("Missing", "Health form\nRelease Waiver"))

	def test_a_response_changes_it(self):
		other = self.register_for(add_days(nowdate(), 60))
		response = add_response(self.waiver, self.registration)
		self.assertEqual(self.get_summary(), ("Missing", "Health form"))
		self.assertEqual(self.get_summary(other), ("Missing", "Health form"))
		mark_for_correction(response, "Please type your full name.")
		self.assertEqual(self.get_summary(), ("Missing", "Health form\nRelease Waiver"))
		add_response(self.waiver, self.registration)
		self.assertEqual(self.get_summary(), ("Missing", "Health form"))
		frappe.db.delete("Cmp Form Response", {"name": response})
		newest = frappe.get_last_doc("Cmp Form Response", {"subject": self.ben})
		frappe.delete_doc("Cmp Form Response", newest.name, force=True)
		self.assertEqual(self.get_summary(), ("Missing", "Health form\nRelease Waiver"))

	def test_the_health_form_changes_it(self):
		profile = make_profile(self.ben, confirmed_by_family_on=nowdate())
		self.assertEqual(self.get_summary(), ("Missing", "Release Waiver"))
		add_response(self.waiver, self.registration)
		self.assertEqual(self.get_summary(), ("Complete", None))
		profile.reload().delete()
		self.assertEqual(self.get_summary(), ("Missing", "Health form"))

	def test_the_pickup_list_changes_it(self):
		start = add_days(nowdate(), 60)
		session = make_open_session(
			session_type="Day Camp Week", start_date=start, end_date=add_days(start, 4)
		)
		registration = self.register(self.ben, session)
		self.assertEqual(self.get_summary(registration)[1], "Health form\nRelease Waiver\nPickup list")
		household = frappe.get_doc("Cmp Household", self.home)
		household.update({"pickup_confirmed_on": nowdate()}).save()
		self.assertEqual(self.get_summary(registration)[1], "Health form\nRelease Waiver")

	def test_a_change_of_a_form_or_a_camp_week_queues_the_job_once(self):
		with patch("frappe.enqueue") as enqueue:
			self.waiver.update({"description": "Read this.", "due_days_before": 5}).save()
			self.session.reload().update({"description": "Fun."}).save()
			make_form(title="Shirts")
			make_form(title="Not in use yet", needed_for="Every Camper", is_active=0)
			make_open_session(start_date=add_days(nowdate(), 90), end_date=None)
			enqueue.assert_not_called()
			self.waiver.update({"needed_for": "Every Staff Member"}).save()
			self.session.reload().update({"health_form_needed": "Not Needed"}).save()
			make_form(title="Travel", needed_for="Every Camper").delete()
		# Frappe queues a job of its own for the deleted form.
		jobs = [call.kwargs for call in enqueue.call_args_list if call.args[0] == refresh_open]
		self.assertEqual(len(jobs), 4)
		for job in jobs:
			self.assertEqual(job, jobs[0])
			self.assertTrue(job["deduplicate"] and job["enqueue_after_commit"])
		self.refresh_all()
		self.assertEqual(self.get_summary(), ("Complete", None))

	def test_it_never_names_a_confidential_form(self):
		"""More people read the summary than may know about such a form."""
		add_response(self.waiver, self.registration)
		make_profile(self.ben, confirmed_by_family_on=nowdate())
		make_form(title="Private", needed_for="Every Camper", is_confidential=1)
		self.refresh_all()
		self.assertEqual(self.get_summary(), ("Missing", None))

	def test_the_nightly_job_finds_a_form_that_ran_out(self):
		response = add_response(self.waiver, self.registration)
		frappe.db.set_value("Cmp Form Response", response, "valid_until", add_days(nowdate(), -1))
		self.refresh_all()
		self.assertEqual(self.get_summary(), ("Missing", "Health form\nRelease Waiver"))

	def test_the_summary_of_a_camp_week_that_is_over_stays(self):
		self.move_session(-6)
		frappe.clear_document_cache("Cmp Session", self.session.name)
		add_response(self.waiver, self.registration)
		save_summaries({"name": self.registration.name})
		self.registration.reload().save()
		self.assertEqual(self.get_summary(), ("Missing", "Health form\nRelease Waiver"))

	def test_a_run_without_a_change_writes_nothing(self):
		self.refresh_all()
		before = frappe.db.get_value("Cmp Registration", self.registration.name, "modified")
		with patch.object(frappe.db, "set_value") as set_value:
			self.refresh_all()
		set_value.assert_not_called()
		add_response(self.waiver, self.registration)
		self.assertEqual(frappe.db.get_value("Cmp Registration", self.registration.name, "modified"), before)

	def test_many_campers_need_no_more_questions_to_the_database_than_one(self):
		def count_queries() -> int:
			with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
				save_summaries({"event": session.name})
			return sql.call_count

		start = add_days(nowdate(), 90)
		session = make_open_session(start_date=start, end_date=None, capacity=9, session_type="Family Camp")
		self.register(self.ben, session)
		count_queries()
		one = count_queries()
		for person in (self.anna, self.paul):
			self.register(person, session)
		self.assertEqual(count_queries(), one)

	def test_the_lines_are_read_in_the_language_of_the_reader(self):
		with patch("campit.cmp_camp.readiness._", str.upper):
			self.assertEqual(get_missing_names("Health form\nPickup list"), ["HEALTH FORM", "PICKUP LIST"])
		self.assertEqual(get_missing_names(None), [])
