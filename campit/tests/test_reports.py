# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Every report runs, and the camp's numbers count the right registrations."""

import frappe
from frappe.desk.query_report import run
from frappe.utils import add_days, add_years, getdate, nowdate

from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.numbers import (
	get_confirmed_card,
	get_missing_card,
	get_places_left_card,
	get_waitlist_card,
)
from campit.cmp_camp.readiness import save_summaries
from campit.cmp_camp.required_forms import add_response, mark_for_correction
from campit.cmp_camp.test_questions import make_form
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import make_type
from campit.tests.people import make_person, make_user
from campit.tests.shipped import get_shipped


class TestReports(RegistrationTestCase):
	def setUp(self):
		super().setUp()
		start = add_days(nowdate(), 1)
		self.session = make_open_session(start_date=start, end_date=add_days(start, 5), capacity=1)
		# Ten years old on the third day of camp.
		birth_date = add_years(add_days(start, 2), -10)
		self.camper = make_person("Anna", birth_date=birth_date, gender="Female")
		self.waiting = make_person("Ben", 11, gender="Male")
		for person in (self.camper, self.waiting):
			make_registration(self.session, person)
		self.office = make_user("Camp Office")
		self.addCleanup(frappe.set_user, "Administrator")

	def run_report(self, name: str, **filters) -> list:
		frappe.set_user(self.office)
		return run(name, filters={"session": self.session.name, **filters})["result"]

	def test_every_report_runs_with_and_without_a_camp_week(self):
		readers = {"Camp Manager": self.office, "Camp Health": make_user("Camp Nurse")}
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		frappe.db.set_single_value("Cmp Settings", {"enable_decisions": 1, "enable_health_center": 1})
		frappe.clear_document_cache("Cmp Settings")
		# The money reports are for Camp Finance and refuse in a free camp (cmp_money/test_money_papers.py).
		for report in [row for row in get_shipped("Report") if row["module"] != "Cmp Money"]:
			frappe.set_user(readers[report["roles"][0]["role"]])
			for filters in ({}, {"session": self.session.name}):
				with self.subTest(report=report["name"], filters=filters):
					self.assertTrue(run(report["name"], filters=filters)["columns"])

	def test_enrollment_counts_by_status_gender_and_grade(self):
		rows = self.run_report("Camp Enrollment")
		rows, total = rows[:-1], rows[-1]

		self.assertEqual(
			[(row["gender"], row["confirmed"], row["waitlisted"]) for row in rows],
			[("Female", 1, 0), ("Male", 0, 1)],
		)
		self.assertEqual(rows[0]["_session_link_title"], self.session.title)
		self.assertEqual(total[-1], 2)

	def test_the_roster_lists_who_has_a_place(self):
		rows = self.run_report("Camp Session Roster")
		self.assertEqual([row["attendee"] for row in rows], [self.camper.name])
		self.assertEqual(rows[0]["_attendee_link_title"], self.camper.full_name)
		rows = self.run_report("Camp Session Roster", status="Waitlisted")
		self.assertEqual([row["attendee"] for row in rows], [self.waiting.name])

	def test_staff_are_on_the_roster_with_their_position_and_in_no_list_or_count_of_campers(self):
		self.session.reload().append("selections", {"selection": "Cook", "is_staff": 1})
		self.session.save()
		frappe.set_user(self.office)
		before = get_confirmed_card()["value"]
		frappe.set_user("Administrator")
		# In the alphabet before the camper, and with a birthday on the same day.
		cook = make_person("Aaron", birth_date=add_years(self.camper.birth_date, -20), gender="Male")
		make_registration(self.session, cook, selection="Cook")

		rows = self.run_report("Camp Session Roster")
		self.assertEqual(
			[(row["attendee"], row["selection"]) for row in rows],
			[(self.camper.name, "Camper"), (cook.name, "Cook")],
		)
		self.assertEqual(self.run_report("Camp Enrollment")[-1][-1], 2)
		[birthday] = self.run_report("Camp Birthdays at Camp")
		self.assertEqual(birthday["attendee"], self.camper.name)
		card = get_confirmed_card()
		self.assertEqual((card["value"], card["route_options"]["is_staff"]), (before, 0))

	def test_the_roster_has_the_phone_number_of_today(self):
		mother = make_person("Ruth", 40, primary_phone="555-0100", primary_email="old@example.com")
		registration = frappe.get_doc("Cmp Registration", {"attendee": self.camper.name})
		registration.save_by_code(person=mother.name)
		mother.update({"last_name": "Hale", "primary_phone": "555-0199", "primary_email": "new@example.com"})
		mother.save()

		[row] = self.run_report("Camp Session Roster")
		self.assertEqual(
			(row["guardian"], row["phone"], row["email"]), ("Ruth Hale", "555-0199", "new@example.com")
		)
		frappe.set_user("Administrator")
		registration.reload()
		self.assertEqual((registration.registrant_name, registration.phone), ("Ruth Hale", "555-0199"))
		self.assertEqual(registration.attendee_name, "Anna Testfamily")

	def use_forms(self):
		"""A waiver and a confidential form that every camper needs."""
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		waiver = make_waiver(title="Release Waiver", due_days_before=20)
		make_form(title="Private", needed_for="Every Camper", is_confidential=1)
		registration = frappe.get_doc("Cmp Registration", {"attendee": self.camper.name})
		save_summaries({"name": registration.name})
		return waiver, registration

	def test_the_missing_items_come_with_the_first_due_day_first(self):
		waiver, registration = self.use_forms()
		rows = self.run_report("Camp Missing Items")
		self.assertEqual(
			[(row["_attendee_link_title"], row["item"], row["state"]) for row in rows],
			[("Anna Testfamily", "Release Waiver", "Missing"), ("Anna Testfamily", "Health form", "Missing")],
		)
		self.assertEqual(rows[0]["due_on"], getdate(add_days(self.session.start_date, -20)))
		self.assertEqual(
			self.run_report("Camp Session Roster")[0]["missing_items"], "Health form, Release Waiver"
		)

		frappe.set_user("Administrator")
		add_response(waiver, registration)
		self.assertEqual([row["item"] for row in self.run_report("Camp Missing Items")], ["Health form"])

	def test_the_forms_are_counted_by_their_state(self):
		waiver, registration = self.use_forms()
		response = add_response(waiver, registration)

		def get_counts() -> dict:
			return {row["item"]: row for row in self.run_report("Camp Forms Status")}

		self.assertEqual(
			get_counts(),
			{
				"Health form": {
					"item": "Health form",
					"group": "Campers",
					"needed": 1,
					"done": 0,
					"missing": 1,
					"expired": 0,
					"needs_correction": 0,
				},
				"Release Waiver": {
					"item": "Release Waiver",
					"group": "Campers",
					"needed": 1,
					"done": 1,
					"missing": 0,
					"expired": 0,
					"needs_correction": 0,
				},
			},
		)
		frappe.set_user("Administrator")
		mark_for_correction(response, "Please type your full name.")
		self.assertEqual(get_counts()["Release Waiver"]["needs_correction"], 1)

	def test_the_staff_are_a_group_of_their_own_and_on_no_card_of_campers(self):
		"""Whose first due day is before that of every camper. Their staff checks are in neither report."""
		self.use_forms()
		make_form(title="Agreement", needed_for="Every Staff Member", due_days_before=60)
		make_type()
		self.session.reload().append("selections", {"selection": "Cook", "is_staff": 1})
		self.session.save()
		frappe.set_user(self.office)
		before = get_missing_card()["value"]
		frappe.set_user("Administrator")
		cook = make_registration(self.session, make_person("Aaron", 30), selection="Cook")
		self.assertEqual(
			(cook.forms_status, cook.missing_items), ("Missing", "Health form\nAgreement\nStaff checks")
		)

		rows = self.run_report("Camp Missing Items")
		self.assertEqual(
			[(row["selection"], row["item"]) for row in rows],
			[
				("Camper", "Release Waiver"),
				("Camper", "Health form"),
				("Cook", "Agreement"),
				("Cook", "Health form"),
			],
		)
		rows = self.run_report("Camp Forms Status")
		self.assertEqual(
			[(row["group"], row["item"], row["needed"]) for row in rows],
			[
				("Campers", "Health form", 1),
				("Campers", "Release Waiver", 1),
				("Staff", "Agreement", 1),
				("Staff", "Health form", 1),
			],
		)
		self.assertEqual(get_missing_card()["value"], before)

	def test_the_card_counts_who_still_misses_something(self):
		self.use_forms()
		frappe.set_user(self.office)
		card = get_missing_card()
		found = frappe.get_list(
			"Cmp Registration",
			filters={**card["route_options"], "event": self.session.name},
			pluck="attendee",
		)
		self.assertEqual(found, [self.camper.name])
		self.assertGreaterEqual(card["value"], 1)

	def test_a_birthday_during_the_camp_week_is_listed_with_the_new_age(self):
		rows = self.run_report("Camp Birthdays at Camp")
		self.assertEqual(
			[(row["attendee"], row["birthday"], row["age"]) for row in rows],
			[(self.camper.name, add_days(getdate(), 3), 10)],
		)

	def test_the_number_cards_count_the_camp_weeks_to_come(self):
		frappe.set_user(self.office)
		for card in (get_confirmed_card, get_waitlist_card):
			found = card()
			self.assertIn(self.session.name, found["route_options"]["event"][1])
			self.assertGreaterEqual(found["value"], 1)
		self.assertGreaterEqual(get_places_left_card()["value"], 0)

	def test_a_family_opens_no_report_and_no_card(self):
		frappe.set_user(make_user("Camp Family"))
		for report in ("Camp Session Roster", "Camp Missing Items", "Camp Forms Status"):
			self.assertRaises(frappe.PermissionError, run, report, filters={})
		self.assertRaises(frappe.PermissionError, get_places_left_card)
