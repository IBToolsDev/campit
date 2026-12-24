# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The email about a check that ends soon: one for each check, to staff only, and without a trace on a timeline."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, format_date, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.email_templates import insert_starter_templates
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.cmp_staff import clearance
from campit.cmp_staff.clearance import send_expiry_reminders
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import CHECK, make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import make_type
from campit.tests.people import make_household, make_person
from campit.tests.test_sample_data import make_email_account


class TestExpiryReminders(RegistrationTestCase):
	def setUp(self):
		make_email_account()
		insert_starter_templates()
		# Nothing but the checks of the test ends soon.
		frappe.db.delete(CHECK)
		self.type = make_type(kind="Certification").name
		self.address = make_address()
		self.person = make_person("Micah", 25, primary_email=self.address)
		self.week = make_open_session(
			selections=[{"selection": "Camper"}, {"selection": "Cook", "is_staff": 1}]
		)
		self.enterContext(patch.object(clearance, "store"))

	def place(self, person):
		"""Put *person* on the staff as a cook. How the office does that is not the matter here."""
		registration = make_registration(self.week, person)
		registration.db_set({"selection": "Cook", "status": "Confirmed", "is_staff": 1})
		return registration

	def make(self, days: int = 20, person=None, **values):
		"""A check whose last day is *days* from today."""
		values = {
			"completed_on": add_days(nowdate(), -300),
			"expires_on": add_days(nowdate(), days),
			**values,
		}
		person = person or self.person
		return make_check(person.name, values.pop("check_type", self.type), **values)

	def get_emails(self, address: str | None = None) -> list[dict]:
		return get_queued(address or self.address)

	def test_one_email_goes_per_check_also_when_the_job_missed_a_day(self):
		self.place(self.person)
		check = self.make(days=27)
		first_aid = self.make(days=12, check_type=make_type().name)
		send_expiry_reminders()
		send_expiry_reminders()

		emails = self.get_emails()
		self.assertEqual(len(emails), 2)
		self.assertEqual(str(check.reload().reminded_on), nowdate())
		self.assertEqual(str(first_aid.reload().reminded_on), nowdate())
		text = " ".join(email["text"] for email in emails)
		for word in ("Hello Micah", self.type, format_date(check.expires_on, "medium")):
			self.assertIn(word, text)

		check.update({"expires_on": add_days(nowdate(), 25)}).save()
		send_expiry_reminders()
		self.assertEqual(len(self.get_emails()), 3, "The other last day is news")

	def test_it_goes_from_thirty_days_before_until_the_last_day(self):
		self.place(self.person)
		checks = {days: self.make(days=days, check_type=make_type().name) for days in (0, 30, 31)}
		checks[None] = self.make(expires_on=None, check_type=make_type().name)
		over = self.make(days=1, check_type=make_type().name)
		over.db_set("expires_on", add_days(nowdate(), -1))
		send_expiry_reminders()

		reminded = {days for days, check in checks.items() if check.reload().reminded_on}
		self.assertEqual(reminded, {0, 30})
		self.assertFalse(over.reload().reminded_on)
		self.assertEqual(len(self.get_emails()), 2)

	def test_only_staff_of_a_camp_week_that_is_not_over_get_it(self):
		registration, check = self.place(self.person), self.make()
		yesterday = add_days(nowdate(), -1)
		for doctype, name, field, value in (
			("Cmp Registration", registration.name, "selection", "Camper"),
			("Cmp Registration", registration.name, "status", "Pending"),
			("Cmp Registration", registration.name, "status", "Cancelled"),
			("Cmp Session", self.week.name, "end_date", yesterday),
		):
			with self.subTest(field=field, value=value):
				before = frappe.db.get_value(doctype, name, field)
				frappe.db.set_value(doctype, name, field, value)
				send_expiry_reminders()
				self.assertEqual(self.get_emails(), [])
				self.assertFalse(check.reload().reminded_on, "The office may place them tomorrow")
				frappe.db.set_value(doctype, name, field, before)

		frappe.db.set_value("Cmp Session", self.week.name, "end_date", nowdate())
		send_expiry_reminders()
		self.assertEqual(len(self.get_emails()), 1)

	def test_a_newer_result_needs_no_reminder(self):
		self.place(self.person)
		for status in ("Cleared", "Not Cleared", "Expired"):
			with self.subTest(status):
				check_type = make_type().name
				self.make(check_type=check_type)
				newer = {"completed_on": add_days(nowdate(), -5), "expires_on": add_days(nowdate(), 300)}
				self.make(check_type=check_type, status=status, **newer)
				send_expiry_reminders()
				self.assertEqual(self.get_emails(), [])
		self.make()
		make_check(self.person.name, self.type, "Requested")
		send_expiry_reminders()
		self.assertEqual(len(self.get_emails()), 1, "A request is no result")

	def test_a_type_that_the_camp_no_longer_uses_needs_no_reminder(self):
		self.place(self.person)
		frappe.db.set_value("Cmp Background Check Type", self.type, "is_active", 0)
		self.make()
		send_expiry_reminders()
		self.assertEqual(self.get_emails(), [])

	def test_nothing_about_it_stays_behind(self):
		self.place(self.person)
		self.make()
		communications = frappe.db.count("Communication")
		send_expiry_reminders()

		self.assertEqual(frappe.db.count("Communication"), communications)
		[email] = self.get_emails()
		self.assertNotIn(self.type, email["subject"])
		fields = ["redact_message_after_send", "reference_doctype", "reference_name", "communication"]
		queued = frappe.db.get_value("Email Queue", email["name"], fields)
		self.assertEqual(queued, (1, None, None, None))

	def test_the_guardians_read_it_for_someone_under_age(self):
		"""And a parent whom a restriction keeps from them does not."""
		father_address = make_address()
		mother = make_person("Ruth", 40, primary_email=self.address)
		father = make_person("Dan", 42, primary_email=father_address)
		ben = make_person("Ben", 16, primary_email=make_address())
		make_household("Testfamily", {mother.name: "Adult", father.name: "Adult", ben.name: "Child"})
		restrict(ben.name, father.name)
		self.place(ben)
		self.make(person=ben)
		send_expiry_reminders()

		[email] = self.get_emails()
		self.assertIn("Hello Ruth", email["text"])
		self.assertIn(f"{self.type} of Ben", email["text"])
		self.assertEqual(self.get_emails(father_address), [])
		self.assertEqual(self.get_emails(ben.primary_email), [])

	def test_an_address_that_gets_no_email_leaves_the_check_as_it_is(self):
		frappe.get_doc(
			{"doctype": "Email Unsubscribe", "email": self.address, "global_unsubscribe": 1}
		).insert(ignore_permissions=True)
		self.place(self.person)
		check = self.make()
		send_expiry_reminders()
		self.assertEqual(self.get_emails(), [])
		self.assertFalse(check.reload().reminded_on)

	def test_without_an_email_account_nothing_is_marked(self):
		self.place(self.person)
		check = self.make()
		with patch.object(clearance, "can_send_email", return_value=False):
			send_expiry_reminders()
		self.assertFalse(check.reload().reminded_on)

	def test_one_that_fails_stops_no_other_and_tells_nothing(self):
		other = make_person("Eve", 30, primary_email=make_address())
		for person in (self.person, other):
			self.place(person)
			self.make(person=person)
		queue_email = clearance.queue_email

		def fail_once(address: str, *args, **options):
			if address == self.address:
				raise RuntimeError(f"{self.type} of {self.person.full_name}")
			return queue_email(address, *args, **options)

		errors = set(frappe.get_all("Error Log", pluck="name", limit=0))
		with (
			patch.object(clearance, "queue_email", fail_once),
			patch.object(frappe.db, "rollback") as rollback,
		):
			send_expiry_reminders()

		rollback.assert_called_once()
		self.assertEqual(len(self.get_emails(other.primary_email)), 1)
		rows = frappe.get_all("Error Log", filters={"name": ("not in", errors)}, fields=["*"], limit=0)
		self.assertEqual(len(rows), 1)
		for text in (self.type, self.person.full_name, self.person.name, self.address):
			self.assertNotIn(text, frappe.as_json(rows))
