# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The audience Missing Forms and the weekly reminder: who gets it and when, and that it names nothing."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_url, nowdate

from campit.cmp_camp import delivery
from campit.cmp_camp.consent import record
from campit.cmp_camp.delivery import deliver
from campit.cmp_camp.derived import CHILD
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	CAMP_APP,
	EMAIL,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import CAMP_UPDATES
from campit.cmp_camp.doctype.cmp_message.test_cmp_message import MessageTestCase
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.forms_reminder import send_forms_reminder
from campit.cmp_camp.required_forms import add_response
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_sending import get_queued, make_address


class ReminderTestCase(MessageTestCase):
	"""Anna goes to Junior Week in 30 days, and only her Release Waiver is missing."""

	def setUp(self):
		super().setUp()
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		frappe.db.delete("Cmp Message", {"send_key": ("like", "forms-%")})
		self.week.reload().update({"health_form_needed": "Not Needed"}).save()
		self.registration = frappe.get_doc(
			"Cmp Registration", {"attendee": self.anna.name, "event": self.week.name}
		)
		frappe.db.set_value(
			"Cmp Registration", {"name": ("!=", self.registration.name)}, "status", "Cancelled"
		)
		self.waiver = make_waiver(title="Release Waiver")

	def move_week(self, days: int):
		"""Let the camp week start in *days* days."""
		self.week.reload().update(
			{"start_date": add_days(nowdate(), days), "end_date": add_days(nowdate(), days + 5)}
		)
		self.week.save()

	def get_audience(self, **values) -> list[str]:
		return self.get_waiting(self.make_message(send_to="Missing Forms", event=None, **values))


class TestAudience(ReminderTestCase):
	def test_only_those_who_still_miss_something(self):
		other = self.add_family()
		self.assertCountEqual(self.get_audience(), [self.mother.name, other.name])
		add_response(self.waiver, self.registration)
		self.assertEqual(self.get_audience(), [other.name])

	def test_a_camp_week_can_be_chosen(self):
		"""Then it does not matter how soon the forms are due."""
		self.move_week(200)
		self.assertEqual(self.get_audience(), [])
		message = self.make_message(send_to="Missing Forms", event=self.week.name)
		self.assertEqual(self.get_waiting(message), [self.mother.name])
		other = self.make_message(send_to="Missing Forms", event=self.make_week("Canoe Trip", 60).name)
		self.assertEqual(self.get_waiting(other), [])

	def test_from_four_weeks_before_the_first_due_day_until_camp_starts(self):
		"""The waiver is due 14 days before camp."""
		for days, is_asked in ((43, False), (42, True), (10, True), (1, True), (0, False), (-2, False)):
			with self.subTest(days):
				self.move_week(days)
				self.assertEqual(bool(self.get_audience()), is_asked)

		self.move_week(80)
		make_form(title="Travel", needed_for="Every Camper", due_days_before=60)
		self.assertEqual(self.get_audience(), [self.mother.name])

	def test_nobody_is_asked_for_what_they_cannot_do_yet(self):
		"""The health form of the next season."""
		add_response(self.waiver, self.registration)
		self.move_week(900)
		self.week.update({"health_form_needed": "Every Camper"}).save()
		frappe.db.set_value("Cmp Form Response", {"subject": self.anna.name}, "valid_until", None)
		message = self.make_message(send_to="Missing Forms", event=self.week.name)
		self.assertEqual(self.get_waiting(message), [])

	def test_an_adult_without_an_address_is_reminded_through_the_guardians(self):
		"""Emma is 18 and signs alone, whatever the household calls her."""
		add_response(self.waiver, self.registration)
		for role in (CHILD, "Other Adult"):
			with self.subTest(role):
				emma = self.add_adult(
					f"Emma {role}", household_role=role, birth_date=add_days(nowdate(), -18 * 366)
				)
				registration = make_registration(self.week, emma, household=self.household.name)
				self.assertEqual(self.get_audience(), [self.mother.name])
				emma.reload().update({"primary_email": make_address()}).save()
				self.assertIn(emma.name, self.get_audience())
				registration.db_set("status", "Cancelled")

	def test_who_must_not_collect_the_child_hears_nothing(self):
		father = self.add_adult("Peter", primary_email=self.other_address)
		self.assertCountEqual(self.get_audience(), [self.mother.name, father.name])
		restrict(self.anna.name, father.name)
		self.assertEqual(self.get_audience(), [self.mother.name])


class TestReminder(ReminderTestCase):
	def remind(self) -> str | None:
		"""Run the job, and send what it made. Returns the message."""
		self.queue.reset_mock()
		send_forms_reminder()
		if not self.queue.call_args:
			return None
		[name] = self.queue.call_args.args
		deliver(name)
		return name

	def test_one_message_with_a_link_and_no_name_of_a_child_or_a_form(self):
		add_response(self.waiver, self.registration)
		make_form(title="Private", needed_for="Every Camper", is_confidential=1)
		name = self.remind()
		message = frappe.get_doc("Cmp Message", name)
		self.assertEqual((message.status, message.recipients, message.purpose), ("Sent", 1, "Camp Updates"))
		[email] = get_queued(self.address)
		self.assertIn("Hello Ruth", email["text"])
		self.assertIn(get_url("/camp/forms"), email["html"])
		for text in (email["subject"], email["html"], message.subject, message.message):
			for secret in ("Anna", "Private", "Waiver", "Health", "health"):
				self.assertNotIn(secret, text)

	def test_a_second_run_in_the_week_sends_nothing(self):
		first = self.remind()
		self.add_family()
		self.assertIsNone(self.remind())
		# A scheduler that was off ran the last one late.
		frappe.db.set_value(
			"Cmp Message", first, {"creation": add_days(nowdate(), -3), "send_key": "forms-2020-W01"}
		)
		self.assertIsNone(self.remind())
		frappe.db.set_value("Cmp Message", first, "creation", add_days(nowdate(), -7))
		self.assertTrue(self.remind())
		self.assertEqual(len(get_queued(self.address)), 2)

	def test_two_jobs_at_once_make_one_message(self):
		"""The second does not see the message of the first, but its key says which week it is for."""
		frappe.db.set_value("Cmp Message", self.remind(), "creation", add_days(nowdate(), -7))
		self.assertIsNone(self.remind())

	def test_nothing_is_made_when_nobody_would_get_it(self):
		count = frappe.db.count("Cmp Message")
		record(self.mother.name, EMAIL, CAMP_UPDATES, WITHDRAWN, CAMP_APP)
		self.assertIsNone(self.remind())
		frappe.db.delete("Cmp Communication Consent", {"person": self.mother.name})
		with patch.object(delivery, "can_send_email", return_value=False):
			self.assertIsNone(self.remind())
		add_response(self.waiver, self.registration)
		self.assertIsNone(self.remind())
		self.assertEqual(frappe.db.count("Cmp Message"), count)
