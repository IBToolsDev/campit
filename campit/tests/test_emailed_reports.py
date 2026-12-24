# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Which reports go out by email on a schedule, and who may set one up."""

import json
from unittest.mock import patch

import frappe
from frappe.email.doctype.auto_email_report.auto_email_report import (
	download,
	process_auto_email_report,
	send_now,
)
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.test_sending import make_address
from campit.tests.people import make_user

SEALED_REPORTS = (
	"Camp Staff Clearance",
	"Camp Health Profiles Not Reviewed",
	"Camp Health Log",
	"Camp Allergies by Cabin",
	"Camp Medications by Pass Time",
	"Camp Missed Doses",
)
# The office may take these out of Campit, and no email has them.
QUIET_REPORTS = ("Camp Attendance", "Camp Decisions")


class TestEmailedReports(IntegrationTestCase):
	def setUp(self):
		self.address = make_address()
		# Frappe commits before it sends.
		self.sendmail = self.enterContext(patch.object(frappe, "sendmail"))
		self.reporter = self.make_reporter("Camp Family", "Report Manager")
		self.manager = self.make_reporter("Camp Office", "Report Manager")

	def make_reporter(self, profile: str, role: str) -> str:
		user = make_user(profile)
		frappe.get_doc("User", user).add_roles(role)
		return user

	def make_report(self, user: str, report_type: str = "Report Builder", **values) -> Document:
		report = {"doctype": "Report", "report_name": frappe.generate_hash(length=10), "is_standard": "No"}
		with self.set_user(user):
			return frappe.get_doc({**report, "report_type": report_type, **values}).insert()

	def make_email(self, user: str, report: str, based_on: str = "Administrator") -> Document:
		"""An email of *report* on every day, as *user* sets it up."""
		values = {"doctype": "Auto Email Report", "report": report, "user": based_on, "filters": "{}"}
		values |= {"email_to": self.address, "frequency": "Daily", "format": "HTML", "send_if_data": 0}
		with self.set_user(user):
			return frappe.get_doc(values).insert()

	def test_nobody_sends_what_is_about_health_or_safety(self):
		for user in (self.reporter, self.manager, self.make_reporter("Camp Nurse", "System Manager")):
			for report in (*SEALED_REPORTS, *QUIET_REPORTS):
				with self.subTest(frappe.get_roles(user), report=report):
					self.assertRaises(frappe.PermissionError, self.make_email, user, report, user)
					self.assertRaises(frappe.PermissionError, self.make_email, user, report)

	def test_a_report_of_their_own_is_no_way_around(self):
		custom = {"report_type": "Custom Report", "ref_doctype": "ToDo", "json": "{}"}
		for values in (
			{"ref_doctype": "Cmp Background Check"},
			{"ref_doctype": "Cmp Pickup Restriction"},
			# Who changed what on a staff check.
			{"ref_doctype": "Comment"},
			{**custom, "reference_report": SEALED_REPORTS[0]},
		):
			with self.subTest(values):
				report = self.make_report(self.reporter, **values).name
				self.assertRaises(frappe.PermissionError, self.make_email, self.reporter, report)
		for doctype in ("Cmp Check In", "Cmp Decision"):
			with self.subTest(doctype):
				report = self.make_report(self.manager, ref_doctype=doctype).name
				with self.assertRaisesRegex(frappe.PermissionError, "Campit sends no email with this report"):
					self.make_email(self.manager, report, self.manager)

	def test_whoever_sets_it_up_needs_the_right_to_take_the_data_out(self):
		for report in ("Camp Enrollment", "Camp Session Roster"):
			with self.subTest(report):
				self.assertRaises(frappe.PermissionError, self.make_email, self.reporter, report)
		answers = self.make_report(self.reporter, ref_doctype="Cmp Answer").name
		self.assertRaises(frappe.PermissionError, self.make_email, self.reporter, answers)

		email = self.make_email(self.manager, "Camp Enrollment", self.manager)
		process_auto_email_report(email)
		self.sendmail.assert_called_once()
		# Whoever changes the address sends it.
		email.reload().email_to = make_address()
		self.assertRaises(frappe.PermissionError, self.save, self.reporter, email)

	def save(self, user: str, doc: Document) -> None:
		with self.set_user(user):
			doc.save()

	def test_a_report_that_changes_later_is_not_sent(self):
		report = self.make_report(self.reporter, ref_doctype="ToDo")
		email = self.make_email(self.reporter, report.name, self.reporter)
		process_auto_email_report(email)
		self.sendmail.assert_called_once()

		columns = {"fields": [["person_name", "Cmp Background Check"], ["status", "Cmp Background Check"]]}
		report.update({"ref_doctype": "Cmp Background Check", "json": json.dumps(columns)})
		self.save(self.reporter, report)
		process_auto_email_report(email)
		for method in (send_now, download):
			with self.subTest(method.__name__), self.set_user(self.reporter):
				self.assertRaises(frappe.PermissionError, method, email.name)
		self.sendmail.assert_called_once()
