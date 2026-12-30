# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Registrations: what a save may change, how each status follows the last one, and who may do that."""

from unittest.mock import patch

import frappe
from frappe.client import insert, set_value
from frappe.desk.form.load import getdoc
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import (
	CAMP_APP,
	DECLINED,
	DESK,
	FIXED_FIELDS,
	PROTECTED_FIELDS,
)
from campit.cmp_camp.doctype.cmp_session.cmp_session import CmpSession
from campit.cmp_camp.doctype.cmp_session.test_cmp_session import make_session
from campit.cmp_camp.seats import is_staff_selection
from campit.cmp_camp.test_questions import make_form
from campit.tests.people import make_household, make_person, make_user


def make_open_session(**values):
	"""A camp week that takes registrations, for everyone unless *values* say more."""
	values = {"publish": 1, "session_type": "Retreat", "selections": [{"selection": "Camper"}], **values}
	# The check before publishing has its own tests. Here a week can have no limit and the site no email.
	with patch.object(CmpSession, "check_before_opening"):
		return make_session(**values).insert()


def get_comments(registration) -> str:
	filters = {"reference_doctype": registration.doctype, "reference_name": registration.name}
	return " ".join(
		frappe.get_all("Comment", filters={**filters, "comment_type": "Comment"}, pluck="content")
	)


def make_registration(session, attendee, by_code: bool = True, **values):
	"""A registration of the web app, or with *by_code* False one that the office types in. For a staff selection one
	of Add Staff.
	"""
	registration = {
		"doctype": "Cmp Registration",
		"event": session.name,
		"attendee": attendee.name,
		"selection": session.selections[0].selection if session.selections else None,
		**({"source": CAMP_APP} if by_code else {}),
		**values,
	}
	registration = frappe.get_doc(registration)
	if by_code and is_staff_selection(session, registration.selection):
		registration.update({"source": DESK, "is_staff": 1})
	registration.flags.set_by_code = by_code
	registration.insert(ignore_permissions=by_code or None)
	registration.flags.clear()
	return registration


class RegistrationTestCase(IntegrationTestCase):
	def tearDown(self):
		frappe.local.response.pop("answer_errors", None)
		frappe.clear_messages()
		# Nothing is stored, so no message about it may go out.
		frappe.db.after_commit.reset()
		super().tearDown()


class TestSaving(RegistrationTestCase):
	def test_the_office_registers_a_child_of_a_household(self):
		mother = make_person("Ruth", 40, primary_email="ruth@example.com", primary_phone="555-0100")
		child = make_person("Anna", 10)
		household = make_household("Testfamily", {mother.name: "Adult"}, primary_contact=mother.name)
		household.append("members", {"member": child.name, "household_role": "Child"})
		household.save()
		session = make_open_session(title="Junior Week")
		with self.set_user(make_user("Camp Office")):
			registration = make_registration(session, child, by_code=False)

		self.assertEqual(registration.title, "Anna Testfamily, Junior Week")
		self.assertEqual((registration.household, registration.person), (household.name, mother.name))
		self.assertEqual(
			(registration.registrant_name, registration.email), ("Ruth Testfamily", "ruth@example.com")
		)
		self.assertEqual((registration.status, registration.source), ("Confirmed", "Office"))
		self.assertTrue(registration.pass_key)

	def test_an_adult_without_a_household_registers_themselves(self):
		adult = make_person("Ben", 30)
		registration = make_registration(make_open_session(), adult)

		self.assertEqual((registration.person, registration.household), (adult.name, None))

	def test_a_save_changes_no_protected_field(self):
		office = make_user("Camp Office")
		session = make_open_session()
		sent = {
			field.fieldname: self.get_other_value(field)
			for field in frappe.get_meta("Cmp Registration").fields
			if field.fieldname in PROTECTED_FIELDS
		}
		with self.set_user(office):
			new = make_registration(session, make_person("Anna", 10), by_code=False, **sent)
			self.assertEqual(new.status, "Confirmed")
			for fieldname, value in sent.items():
				if fieldname not in ("status", "source"):
					with self.subTest("insert", field=fieldname):
						self.assertNotEqual(str(new.get(fieldname)), str(value))

			stored = make_registration(session, make_person("Ben", 10), by_code=False)
			before = {fieldname: stored.get(fieldname) for fieldname in (*PROTECTED_FIELDS, *FIXED_FIELDS)}
			stored.update({**sent, "event": make_open_session().name, "notes": "Called on Monday"})
			stored.save()
		stored.reload()
		self.assertEqual(stored.notes, "Called on Monday")
		for fieldname, value in before.items():
			with self.subTest("save", field=fieldname):
				self.assertEqual(stored.get(fieldname) or None, value or None)

	def get_other_value(self, field):
		"""A value that *field* can hold and that no new registration has."""
		if field.fieldtype == "Link":
			if field.options == "Cmp Cabin":
				return make_cabin().name
			return "Administrator" if field.options == "User" else self.make_organization()
		if field.fieldtype == "Select":
			return field.options.split("\n")[-1]
		return {"Currency": 5, "Check": 1, "Date": "2020-01-01", "Datetime": "2020-01-01 00:00:00"}.get(
			field.fieldtype, "x"
		)

	def make_organization(self) -> str:
		church = {
			"doctype": "Cmp Organization",
			"organization_name": f"Church {frappe.generate_hash(length=6)}",
		}
		return frappe.get_doc(church).insert(ignore_permissions=True).name

	def test_each_field_that_a_form_cannot_change_is_protected(self):
		set_on_each_save = {"registrant_name", "email", "phone", "attendee_name", "title"}
		read_only = {
			field.fieldname
			for field in frappe.get_meta("Cmp Registration").fields
			if field.read_only and field.fieldtype != "Table"
		}
		self.assertEqual(read_only - set_on_each_save, set(PROTECTED_FIELDS))

	def test_a_family_writes_nothing_through_frappes_api(self):
		session, child = make_open_session(), make_person("Anna", 10)
		registration = make_registration(session, child)
		values = {"doctype": "Cmp Registration", "event": session.name, "attendee": child.name}
		with self.set_user(make_user("Camp Family")):
			self.assertRaises(frappe.PermissionError, insert, values)
			self.assertRaises(
				frappe.PermissionError,
				set_value,
				"Cmp Registration",
				registration.name,
				"status",
				"Cancelled",
			)
			for method in ("approve", "decline", "reinstate"):
				self.assertRaises(frappe.PermissionError, getattr(registration, method))
			self.assertRaises(frappe.PermissionError, registration.cancel, "No reason")

	def test_only_the_office_reads_the_key_of_the_pass(self):
		registration = make_registration(make_open_session(), make_person("Anna", 10))
		for profile, is_shown in (("Camp Office", True), ("Camp Treasurer", False), ("Camp Nurse", False)):
			fields = ["name", "pass_key", "order_key"]
			with self.subTest(profile), self.set_user(make_user(profile)):
				[row] = frappe.get_list("Cmp Registration", {"name": registration.name}, fields)
				self.assertEqual("pass_key" in row and bool(row.pass_key), is_shown)
				self.assertEqual("order_key" in row, is_shown)
				guess = {"pass_key": ("like", f"{registration.pass_key[0]}%"), "name": registration.name}
				if not is_shown:
					self.assertRaises(frappe.PermissionError, frappe.get_list, "Cmp Registration", guess)

	def test_who_only_reads_it_opens_it_without_a_message(self):
		self.addCleanup(setattr, frappe.local, "response", frappe.local.response)
		registration = make_registration(make_open_session(), make_person("Anna", 10))
		for profile, has_items in (("Camp Office", True), ("Camp Treasurer", False), ("Camp Nurse", False)):
			user = make_user(profile)
			frappe.clear_messages()
			frappe.local.response = frappe._dict(docs=[])
			with self.subTest(profile), self.set_user(user):
				getdoc(registration.doctype, registration.name)
				[shown] = frappe.local.response.docs
				self.assertEqual("items" in shown.get("__onload"), has_items)
				self.assertEqual(frappe.local.message_log, [])

	def test_a_new_name_reaches_the_title(self):
		child, session = make_person("Ana", 10), make_open_session(title="Junior Week")
		registration = make_registration(session, child)
		child.first_name = "Anna"
		child.save()
		session.title = "Junior Week 1"
		session.save()

		registration.reload()
		self.assertEqual(registration.attendee_name, "Anna Testfamily")
		self.assertEqual(registration.title, "Anna Testfamily, Junior Week 1")


class TestAnswers(RegistrationTestCase):
	def setUp(self):
		form = make_form([{"label": "Shirt", "question_type": "Data", "is_required": 1}])
		self.session = make_open_session(question_set=form.name)
		self.child = make_person("Anna", 10)

	def test_the_answers_are_checked_and_kept_with_their_questions(self):
		self.assertRaises(frappe.ValidationError, make_registration, self.session, self.child)
		self.assertIn("shirt", frappe.local.response["answer_errors"]["errors"])

		answers = [{"question": "shirt", "answer": "Youth Medium"}]
		registration = make_registration(self.session, self.child, answers=answers)
		self.assertEqual(
			[(row.label, row.answer) for row in registration.answers], [("Shirt", "Youth Medium")]
		)

	def test_the_office_may_leave_the_questions_out(self):
		registration = make_registration(self.session, self.child, by_code=False)
		self.assertEqual(registration.answers, [])

		wrong = [{"question": "size", "answer": "Medium"}]
		self.assertRaises(
			frappe.ValidationError,
			make_registration,
			self.session,
			make_person("Ben", 10),
			by_code=False,
			answers=wrong,
		)


class TestStatus(RegistrationTestCase):
	def setUp(self):
		self.session = make_open_session(sign_up_requires_approval=1)
		self.registration = make_registration(self.session, make_person("Anna", 10))
		self.office = make_user("Camp Office")

	def test_approve_confirms(self):
		self.assertEqual(self.registration.status, "Pending")
		with self.set_user(self.office):
			self.registration.approve()
			self.assertRaises(frappe.ValidationError, self.registration.approve)

		self.registration.reload()
		self.assertEqual(
			(self.registration.status, self.registration.approved_by), ("Confirmed", self.office)
		)

	def test_decline_cancels_with_its_own_reason_and_a_note_for_the_office(self):
		self.registration.db_set("notes", "Called on Monday")
		with self.set_user(self.office):
			self.registration.decline("The family asked for another camp")

		self.registration.reload()
		self.assertEqual((self.registration.status, self.registration.cancel_reason), ("Cancelled", DECLINED))
		note = "Called on Monday\nDeclined: The family asked for another camp"
		self.assertEqual(self.registration.notes, note)
		# Camp Finance reads the comments.
		self.assertNotIn("another camp", get_comments(self.registration))

	def test_cancel_needs_a_reason_and_happens_once(self):
		with self.set_user(self.office):
			self.assertRaises(frappe.ValidationError, self.registration.cancel, " ")
			self.registration.cancel("Sick")
			self.registration.cancel("Another reason")

		self.registration.reload()
		self.assertEqual((self.registration.status, self.registration.cancel_reason), ("Cancelled", "Sick"))
		self.assertTrue(self.registration.cancelled_on)

	def test_reinstate_gives_the_status_that_a_new_one_gets(self):
		with self.set_user(self.office):
			self.assertRaises(frappe.ValidationError, self.registration.reinstate)
			self.registration.cancel("Sick")
			self.registration.reinstate()
			self.assertEqual(self.registration.status, "Pending")

			self.registration.approve()
			self.registration.cancel("Sick")
			self.registration.reinstate()

		self.registration.reload()
		self.assertEqual(self.registration.status, "Confirmed")
		self.assertFalse(self.registration.cancel_reason or self.registration.cancelled_on)

	def test_the_office_does_not_wait_for_its_own_approval(self):
		with self.set_user(self.office):
			registration = make_registration(self.session, make_person("Ben", 10), by_code=False)

		self.assertEqual((registration.status, registration.approved_by), ("Confirmed", self.office))

	def test_a_held_place_does_not_wait_for_the_office(self):
		self.registration.db_set("hold_expires_on", add_days(now_datetime(), 1))
		self.assertRaises(frappe.ValidationError, self.registration.approve)
		self.assertRaises(frappe.ValidationError, self.registration.decline)

	def test_code_that_checked_a_guardian_may_cancel(self):
		with self.set_user(make_user("Camp Family")):
			registration = frappe.get_doc("Cmp Registration", self.registration.name)
			registration.flags.ignore_permissions = True
			registration.cancel("We are away that week")

		self.registration.reload()
		self.assertEqual(self.registration.status, "Cancelled")

	def test_a_browser_cannot_send_that_mark(self):
		sent = {**self.registration.as_dict(), "flags": {"ignore_permissions": True}}
		with self.set_user(make_user("Camp Family")):
			self.assertRaises(frappe.PermissionError, frappe.get_doc(sent).cancel, "Not mine")
