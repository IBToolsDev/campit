# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The stages of an application: who moves a card, and who gets and loses the access of the staff by it."""

import json
from unittest.mock import patch

import frappe
from frappe.client import bulk_update, set_value
from frappe.desk.form.load import getdoc
from frappe.desk.form.save import savedocs
from frappe.utils import add_days, add_to_date, get_datetime, now_datetime, nowdate

from campit.accounts import get_address
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_camp.hiring import follow_stage, get_warnings
from campit.cmp_camp.test_sending import get_queued
from campit.roles import STAFF_PROFILE, grant_camp_access
from campit.staff_applications import withdraw_application
from campit.tests.people import make_person, make_user
from campit.tests.test_staff_applications import RESPONSE, ApplicationTestCase


class HiringTestCase(ApplicationTestCase):
	def setUp(self):
		super().setUp()
		self.application = self.apply()

	def is_staff(self, user: str | None = None) -> bool:
		return "Camp Staff" in frappe.get_roles(user or self.micah)

	def get_welcomes(self) -> list[str]:
		"""The names of the welcome emails to Micah, whether they wait or are gone."""
		return [email["name"] for email in get_queued(get_address(self.micah))]

	def get_said(self) -> str:
		said = " ".join(row.message for row in frappe.get_message_log())
		frappe.clear_messages()
		return said


class TestHired(HiringTestCase):
	def test_each_way_to_hire_gives_the_access_and_one_email(self):
		def save_form(application):
			doc = frappe.get_doc(RESPONSE, application.name).as_dict()
			savedocs(frappe.as_json({**doc, "stage": "Hired"}), "Save")

		def move_card(application):
			set_value(RESPONSE, application.name, "stage", "Hired")

		def move_cards(application):
			card = {"doctype": RESPONSE, "docname": application.name, "stage": "Hired"}
			self.assertEqual(bulk_update(json.dumps([card])), {"failed_docs": []})

		def call_api(application):
			# What `PUT /api/resource/Cmp Form Response/<name>` does.
			doc = frappe.get_doc(RESPONSE, application.name, for_update=True)
			doc.update({"stage": "Hired"}).save()

		for way in (save_form, move_card, move_cards, call_api):
			user = self.make_applicant("Tim")
			application = self.apply(user)
			with self.subTest(way.__name__):
				self.call(self.office, way, application)
				self.assertTrue(self.is_staff(user))
				# Saving it again as Hired does nothing.
				self.call(self.office, way, application)
				[email] = get_queued(get_address(user))
				self.assertIn("Hello Tim", email["html"])
				self.assertIn("/camp/serve", email["html"])
				waits = frappe.get_doc("Email Queue", email["name"])
				self.assertEqual(waits.status, "Not Sent")
				minutes = (get_datetime(waits.send_after) - now_datetime()).total_seconds() / 60
				self.assertTrue(9 < minutes <= 10, minutes)

	def test_a_card_on_the_wrong_column_writes_to_nobody(self):
		person = {"reference_doctype": "Cmp Person", "reference_name": self.person}
		for stage in ("Interview", "Withdrawn"):
			self.move(self.application, "Hired")
			self.assertEqual(len(self.get_welcomes()), 1)
			self.assertTrue(frappe.db.exists("Communication", person))
			self.move(self.application, stage)
			with self.subTest(stage):
				self.assertEqual(self.get_welcomes(), [])
				self.assertFalse(frappe.db.exists("Communication", person))
				self.assertFalse(self.is_staff())

	def test_an_email_that_is_gone_stays_and_the_next_move_sends_another(self):
		self.move(self.application, "Hired")
		[first] = self.get_welcomes()
		frappe.db.set_value("Email Queue", first, "status", "Sent")
		self.move(self.application, "Offered")
		self.assertEqual(self.get_welcomes(), [first])
		self.move(self.application, "Hired")
		self.assertEqual(len(self.get_welcomes()), 2)

	def test_nobody_but_a_camp_manager_moves_a_card(self):
		admin = frappe.get_doc("User", make_user("Camp Treasurer"))
		admin.append_roles("System Manager")
		admin.save()
		users = [
			self.micah,
			admin.name,
			*(make_user(profile) for profile in ("Camp Family", "Camp Nurse", "Camp Counselor")),
			*(make_user(profile) for profile in ("Camp Treasurer", "Camp Gate Volunteer")),
		]
		name = self.application.name
		card = {"doctype": RESPONSE, "docname": name, "stage": "Hired"}
		for user in users:
			with self.subTest(frappe.get_roles(user)):
				before = frappe.get_roles(self.micah)
				self.assertRaises(
					frappe.PermissionError, self.call, user, set_value, RESPONSE, name, "stage", "Hired"
				)
				self.assertEqual(len(self.call(user, bulk_update, json.dumps([card]))["failed_docs"]), 1)
				# Also through code that has passed over the permissions.
				doc = frappe.get_doc(RESPONSE, name)
				doc.stage = "Hired"
				self.assertRaises(frappe.PermissionError, self.call, user, doc.save, ignore_permissions=True)
				self.assertEqual(self.application.reload().stage, "Applied")
				self.assertEqual(frappe.get_roles(self.micah), before)

	def test_the_office_can_hire_nobody_with_a_form_that_it_typed(self):
		values = {"doctype": RESPONSE, "question_set": self.form.name, "stage": "Offered"}
		values |= {"person": self.person, "answers": [{"question": "experience", "answer": "None"}]}
		typed = self.call(self.office, lambda: frappe.get_doc(values).insert())
		self.assertFalse(typed.person or typed.stage)
		self.assertRaisesRegex(frappe.ValidationError, "sent in the camp app", self.move, typed, "Hired")
		reference = self.get_references(self.application)[0]
		self.assertRaisesRegex(frappe.ValidationError, "sent in the camp app", self.move, reference, "Hired")
		self.assertRaisesRegex(
			frappe.ValidationError, "sent in the camp app", self.move, self.application, ""
		)

	def test_hired_needs_an_account(self):
		frappe.db.set_value("Cmp Person", self.person, "user", None)
		self.assertRaisesRegex(frappe.ValidationError, "has no account", self.move, self.application, "Hired")
		self.assertEqual(self.application.reload().stage, "Applied")

	def test_a_move_that_fails_stores_no_stage(self):
		"""Frappe goes on with the next card after an error, so half of the move would stay."""
		card = {"doctype": RESPONSE, "docname": self.application.name, "stage": "Hired"}

		def fail(application, before):
			follow_stage(application, before)
			raise OSError

		with patch("campit.cmp_camp.hiring.follow_stage", fail):
			failed = self.call(self.office, bulk_update, json.dumps([card]))["failed_docs"]
		self.assertEqual(len(failed), 1)
		frappe.clear_cache(user=self.micah)
		self.assertEqual((self.application.reload().stage, self.is_staff()), ("Applied", False))
		self.assertEqual(self.get_welcomes(), [])

	def test_the_office_reads_when_no_email_can_go_out(self):
		frappe.get_doc(
			{"doctype": "Email Unsubscribe", "email": get_address(self.micah), "global_unsubscribe": 1}
		).insert()
		self.get_said()
		self.move(self.application, "Hired")
		self.assertIn("gets no email", self.get_said())
		self.assertTrue(self.is_staff())


class TestLosingAccess(HiringTestCase):
	def hire(self, application=None) -> None:
		self.move(application or self.application, "Hired")
		self.assertTrue(self.is_staff())

	def test_leaving_hired_takes_the_access_away(self):
		for stage in ("Applied", "Interview", "Offered", "Not Hired", "Withdrawn"):
			self.hire()
			self.move(self.application, stage)
			with self.subTest(stage):
				self.assertFalse(self.is_staff())
				self.assertIn("Camp User", frappe.get_roles(self.micah))

	def test_not_hired_takes_it_from_someone_of_last_summer(self):
		self.hire()
		self.backdate(self.application, 366)
		newest = self.apply()
		self.move(newest, "Interview")
		self.assertTrue(self.is_staff())
		self.move(newest, "Not Hired")
		self.assertFalse(self.is_staff())
		self.assertEqual(self.application.reload().stage, "Hired")

	def test_the_newest_application_decides(self):
		self.hire()
		self.backdate(self.application, 366)
		newest = self.apply()
		self.hire(newest)
		self.move(self.application, "Not Hired")
		self.assertTrue(self.is_staff())
		self.assertRaisesRegex(
			frappe.ValidationError, "newer application", self.move, self.application, "Hired"
		)

		self.move(newest, "Applied")
		self.assertFalse(self.is_staff())

	def test_an_older_card_takes_it_away_while_the_newest_is_only_applied(self):
		self.hire()
		self.backdate(self.application, 366)
		self.apply()
		self.move(self.application, "Offered")
		self.assertFalse(self.is_staff())

	def test_a_withdrawn_one_comes_back_only_while_it_is_the_newest(self):
		self.call(self.micah, withdraw_application, self.application.name)
		self.move(self.application, "Interview")
		self.call(self.micah, withdraw_application, self.application.name)
		self.apply()
		for stage in ("Interview", "Hired"):
			with self.subTest(stage), self.assertRaisesRegex(frappe.ValidationError, "newer application"):
				self.move(self.application, stage)

	def test_other_role_profiles_stay(self):
		"""Such as that of another app on the site."""
		member = {"doctype": "Role", "role_name": "Test Choir Member", "desk_access": 0}
		frappe.get_doc(member).insert(ignore_if_duplicate=True)
		profile = {"doctype": "Role Profile", "role_profile": "Test Choir"}
		profile = {**profile, "roles": [{"role": "Test Choir Member"}]}
		frappe.get_doc(profile).insert(ignore_if_duplicate=True)
		user = frappe.get_doc("User", self.micah)
		user.append("role_profiles", {"role_profile": "Test Choir"})
		user.save()

		self.hire()
		self.assertIn("Test Choir Member", frappe.get_roles(self.micah))
		self.get_said()
		self.move(self.application, "Not Hired")
		self.assertNotIn("System Manager", self.get_said())
		for _save in range(2):
			user = frappe.get_doc("User", self.micah)
			self.assertEqual({row.role for row in user.roles}, {"Test Choir Member", "Camp User"})
			user.save()

	def test_an_account_whose_only_role_profile_is_counselor_loses_the_role(self):
		user = frappe.get_doc("User", self.micah)
		user.append("role_profiles", {"role_profile": STAFF_PROFILE})
		user.save()
		self.assertTrue(self.is_staff())
		self.move(self.application, "Not Hired")
		user = frappe.get_doc("User", self.micah)
		self.assertEqual(({row.role for row in user.roles}, user.role_profiles), ({"Camp User"}, []))

	def test_the_office_reads_that_another_profile_gives_the_access(self):
		user = frappe.get_doc("User", self.micah)
		user.append("role_profiles", {"role_profile": "Camp Nurse"})
		user.save()
		self.hire()
		self.get_said()
		self.move(self.application, "Offered")
		self.assertIn("Ask a System Manager", self.get_said())
		self.assertLessEqual({"Camp Staff", "Camp Health", "Camp User"}, set(frappe.get_roles(self.micah)))

	def test_the_office_reads_where_the_person_still_stands(self):
		person = frappe.get_doc("Cmp Person", self.person)
		places = [
			make_registration(
				make_open_session(
					title=title,
					session_type="Family Camp",
					selections=[{"selection": "Adult"}, {"selection": "Cook", "is_staff": 1}],
					start_date=add_days(nowdate(), first),
					end_date=add_days(nowdate(), first + 5),
				),
				person,
				selection="Cook",
				override_reason="We know him.",
			)
			for title, first in (("Week One", 30), ("Week Two", 60))
		]
		past = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -3)}
		frappe.db.set_value("Cmp Session", places[1].event, past)
		self.hire()
		self.get_said()
		self.move(self.application, "Not Hired")
		said = self.get_said()
		self.assertIn("Week One", said)
		self.assertIn(places[0].name, said)
		self.assertNotIn("Week Two", said)
		self.assertEqual(places[0].reload().status, "Confirmed")


class TestWarnings(HiringTestCase):
	def setUp(self):
		super().setUp()
		for doctype in ("Cmp Pickup Restriction", "Cmp Background Check"):
			frappe.db.delete(doctype)
		frappe.db.delete(RESPONSE, {"stage": "Not Hired"})

	def add_check(self, person: str, status: str) -> None:
		check = {"doctype": "Cmp Background Check", "person": person, "check_type": "Background Check"}
		frappe.get_doc({**check, "status": status, "completed_on": nowdate()}).insert()

	def load(self, user: str) -> dict:
		"""What the page of the application gets."""
		self.call(user, getdoc, RESPONSE, self.application.name)
		return frappe.response.docs[-1].get("__onload")

	def test_there_is_no_warning_about_most_people(self):
		make = make_person("Other", 30)
		self.add_check(make.name, "Not Cleared")
		self.add_check(self.person, "Cleared")
		self.assertEqual(get_warnings(self.application), {"restrictions": [], "people": []})

	def test_a_pickup_restriction_that_means_the_applicant(self):
		restriction = {"doctype": "Cmp Pickup Restriction", "child": make_person("Ruth", 8).name}
		named = frappe.get_doc({**restriction, "restricted_name": "micah testfamily"}).insert()
		over = {**restriction, "restricted_person": self.person, "valid_until": add_days(nowdate(), -1)}
		over = frappe.get_doc({**over, "valid_until": nowdate()}).insert()
		over.db_set("valid_until", add_days(nowdate(), -1))
		self.assertEqual(self.load(self.office)["warnings"]["restrictions"], [named.name])

	def test_people_of_this_name_with_an_earlier_no(self):
		"""Everyone can open a second account."""
		self.add_check(make_person("Micah", 22).name, "Not Cleared")
		before = self.make_applicant()
		earlier = self.apply(before)
		self.move(earlier, "Not Hired")
		self.add_check(self.person, "Not Cleared")
		people = self.load(self.office)["warnings"]["people"]
		self.assertEqual(
			sorted(
				(row["is_not_cleared"], row["is_not_hired"], row["person"] == self.person) for row in people
			),
			[(False, True, False), (True, False, False), (True, False, True)],
		)

	def test_only_who_may_read_checks_and_restrictions_gets_a_warning(self):
		"""Also when a camp lets another role read the forms."""
		self.add_check(self.person, "Not Cleared")
		reader = make_user("Camp Treasurer")
		frappe.permissions.add_permission(RESPONSE, "Camp Finance")
		self.addCleanup(frappe.clear_cache, doctype=RESPONSE)
		self.assertNotIn("warnings", self.load(reader))
		self.assertEqual(
			[row.full_name for row in self.load(self.office)["referees"]], ["John Miller", "Mary Hill"]
		)
