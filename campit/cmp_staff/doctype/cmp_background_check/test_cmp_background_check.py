# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""One staff check: its dates, and the comment that says who changed what."""

from unittest.mock import patch

import frappe
from frappe.client import set_value
from frappe.model.document import Document
from frappe.model.rename_doc import update_document_title
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_years, getdate, nowdate

from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import make_type
from campit.tests.people import make_person, make_user

CHECK = "Cmp Background Check"


def make_check(person: str, check_type: str, status: str = "Cleared", days: int = 0, **values) -> Document:
	"""A check of *person*, with a result that came *days* from today, which is a day in the past."""
	if status not in ("Requested", "Pending"):
		values.setdefault("completed_on", add_days(nowdate(), days))
	check = {"doctype": CHECK, "person": person, "check_type": check_type, "status": status, **values}
	return frappe.get_doc(check).insert()


class StaffCheckTestCase(IntegrationTestCase):
	def setUp(self):
		self.type = make_type(valid_for_years=2).name
		self.person = make_person("Micah", 25).name

	def make(self, status: str = "Cleared", days: int = 0, **values) -> Document:
		return make_check(self.person, self.type, status, days, **values)


class TestDates(StaffCheckTestCase):
	def test_a_result_needs_a_day_that_is_not_to_come(self):
		for status in ("Cleared", "Not Cleared", "Expired"):
			with self.subTest(status):
				self.assertRaisesRegex(
					frappe.ValidationError, "day of the result", self.make, status, completed_on=None
				)
				self.assertRaisesRegex(frappe.ValidationError, "in the future", self.make, status, days=1)
				self.assertTrue(self.make(status, expires_on=nowdate()).name)
		self.assertRaisesRegex(
			frappe.ValidationError, "cannot be before", self.make, expires_on=add_days(nowdate(), -1)
		)
		self.assertEqual(str(self.make("Requested").requested_on), nowdate())
		self.assertIsNone(self.make("Cleared").requested_on)

	def test_the_type_says_how_long_it_counts(self):
		self.assertEqual(self.make(days=-10).expires_on, getdate(add_years(add_days(nowdate(), -10), 2)))
		typed = add_days(nowdate(), 40)
		self.assertEqual(str(self.make(expires_on=typed).expires_on), typed)
		self.assertIsNone(self.make("Not Cleared").expires_on)
		self.assertIsNone(make_check(self.person, make_type().name).expires_on)

	def test_a_corrected_day_of_the_result_moves_the_day_that_came_from_the_type(self):
		check = self.make(days=-10).reload()
		check.update({"completed_on": add_days(nowdate(), -100)}).save()
		self.assertEqual(check.expires_on, getdate(add_years(add_days(nowdate(), -100), 2)))
		check.reload().update({"check_type": make_type().name}).save()
		self.assertIsNone(check.expires_on)

		typed = add_days(nowdate(), 40)
		check = self.make(days=-10, expires_on=typed).reload()
		check.update({"completed_on": add_days(nowdate(), -100)}).save()
		self.assertEqual(str(check.expires_on), typed)

	def test_the_office_reads_when_the_last_day_stays_behind(self):
		"""The camp changed the years of the type, so the stored day looks like one that the office typed."""
		check = self.make(days=-300)
		frappe.db.set_value("Cmp Background Check Type", self.type, "valid_for_years", 1)
		last_day = check.expires_on
		for values, is_said in (
			({"notes": "Called"}, False),
			({"completed_on": add_days(nowdate(), -200)}, True),
			({"completed_on": add_days(nowdate(), -100), "expires_on": add_days(nowdate(), 90)}, False),
			({"check_type": make_type().name}, True),
		):
			frappe.clear_messages()
			check.reload().update(values).save()
			with self.subTest(values):
				self.assertEqual("Look at Expires On" in str(frappe.get_message_log()), is_said)
				self.assertEqual(str(check.expires_on), str(values.get("expires_on") or last_day))
			last_day = check.expires_on

	def test_a_result_does_not_go_back_to_a_request(self):
		"""An older Cleared would count again without it."""
		self.make(days=-200)
		for result in ("Not Cleared", "Expired", "Cleared"):
			check = self.make(result, days=-10)
			for status in ("Requested", "Pending"):
				with self.subTest(result, status=status):
					check.reload().status = status
					self.assertRaisesRegex(frappe.ValidationError, "Add a new check", check.save)
					self.assertEqual(check.reload().status, result)
		self.make("Requested").update({"status": "Pending"}).save()

	def test_a_check_that_has_ended_is_stored_as_expired(self):
		check = self.make(days=-40, expires_on=add_days(nowdate(), -1))
		self.assertEqual(check.status, "Expired")
		self.assertEqual(self.make(days=-40, expires_on=nowdate()).status, "Cleared")

	def test_another_last_day_brings_the_reminder_back(self):
		check = self.make(expires_on=add_days(nowdate(), 20))
		check.db_set("reminded_on", nowdate())
		check.reload().update({"notes": "Called"}).save()
		self.assertTrue(check.reminded_on)
		check.reload().update({"expires_on": add_days(nowdate(), 25)}).save()
		self.assertIsNone(check.reload().reminded_on)

	def test_a_copy_has_no_result(self):
		check = self.make("Not Cleared", notes="Slow", reference="R-77")
		copy = frappe.copy_doc(check, ignore_no_copy=False).insert()
		self.assertEqual(copy.status, "Requested")
		for field in ("completed_on", "expires_on", "notes", "reference"):
			self.assertFalse(copy.get(field), field)

	def test_a_public_report_is_refused(self):
		self.assertRaisesRegex(frappe.ValidationError, "public", self.make, report="/files/report.pdf")


class TestWhoChangedWhat(StaffCheckTestCase):
	def setUp(self):
		super().setUp()
		self.office = make_user("Camp Office")

	def get_comments(self, check: Document) -> list[frappe._dict]:
		return frappe.get_all(
			"Comment",
			filters={"reference_doctype": CHECK, "reference_name": check.name},
			fields=["comment_type", "content", "owner"],
			order_by="creation",
		)

	def test_a_change_of_what_decides_writes_one_comment_with_the_user(self):
		check = self.make("Pending", provider="Checkers", reference="R-77", notes="Slow")
		self.assertEqual(self.get_comments(check), [])
		with self.set_user(self.office):
			check = frappe.get_doc(CHECK, check.name)
			last_day = add_days(nowdate(), 90)
			check.update({"status": "Cleared", "completed_on": nowdate(), "expires_on": last_day}).save()
			set_value(CHECK, check.name, "status", "Not Cleared")

		first, second = self.get_comments(check)
		self.assertEqual((first.comment_type, first.owner), ("Info", self.office))
		self.assertEqual(
			first.content,
			f"changed Status from Pending to Cleared, Completed On from nothing to {check.get_formatted('completed_on')}"
			f", and Expires On from nothing to {check.get_formatted('expires_on')}",
		)
		self.assertEqual(second.content, "changed Status from Cleared to Not Cleared")

	def test_another_day_of_the_result_is_named(self):
		"""It decides which one is the newest."""
		check = self.make("Not Cleared").reload()
		check.update({"completed_on": add_days(nowdate(), -300)}).save()
		[comment] = self.get_comments(check)
		self.assertIn("Completed On", comment.content)

	def test_another_person_and_another_type_are_named(self):
		check, other = self.make(), make_person("<i>Eve</i>", 30).name
		new_type = make_type(valid_for_years=2).name
		check.reload().update({"person": other, "check_type": new_type}).save()
		[comment] = self.get_comments(check)
		for text in (f"Micah Testfamily ({self.person})", f"({other})", self.type, new_type):
			self.assertIn(text, comment.content)
		self.assertNotIn("<i>", comment.content)

	def test_a_last_day_of_today_that_is_taken_away_is_named_too(self):
		"""Frappe reads an empty date as today, and would see no change."""
		check = make_check(self.person, make_type().name, expires_on=nowdate()).reload()
		check.update({"expires_on": None}).save()
		self.assertIn("to nothing", self.get_comments(check)[0].content)

	def test_the_other_fields_are_in_no_comment_and_no_version(self):
		check = self.make().reload()
		check.update({"provider": "Checkers", "reference": "R-77", "notes": "Slow"})
		# Frappe writes no Version in a test unless a save asks for it.
		check.save(ignore_version=False)
		self.assertEqual(self.get_comments(check), [])
		check.update({"status": "Not Cleared"}).save(ignore_version=False)
		self.assertFalse(frappe.db.exists("Version", {"ref_doctype": CHECK, "docname": check.name}))

	def test_a_merge_keeps_the_checks_of_both(self):
		other = make_person("Mike", 25).name
		checks = [self.make().name, make_check(other, self.type, "Not Cleared").name]
		with self.set_user(self.office):
			update_document_title(doctype="Cmp Person", docname=other, name=self.person, merge=True)
			person = frappe.get_doc("Cmp Person", self.person)
			person.update({"first_name": "Mikael"}).save()
		for name in checks:
			self.assertEqual(
				frappe.db.get_value(CHECK, name, ("person", "person_name")),
				(self.person, "Mikael Testfamily"),
			)
