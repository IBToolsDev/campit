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
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_message.test_cmp_message import MessageTestCase
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.forms_reminder import send_forms_reminder
from campit.cmp_camp.recipients import NO_ADDRESS
from campit.cmp_camp.required_forms import add_response
from campit.cmp_camp.sending import send_change
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_sending import get_queued, make_address


class ReminderTestCase(MessageTestCase):
	"""Anna goes to Junior Week in 30 days, and only her Release Waiver is missing."""

	def setUp(self):
		super().setUp()
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		frappe.db.delete("Cmp Message", {"send_key": ("like", "forms-%")})
		self.week.reload().append("selections", {"selection": "Counselor", "is_staff": 1})
		self.week.update({"health_form_needed": "Not Needed"}).save()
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

	def serve(self, person):
		"""Place *person* on the staff of the camp week."""
		return make_registration(self.week, person, selection="Counselor", household=self.household.name)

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

	def test_someone_of_adult_age_without_an_address(self):
		"""The parents hear of Emma, who is 18 and a child of the household, and they see her forms in the camp app.
		Of another adult they see nothing there, so the office calls him.
		"""
		add_response(self.waiver, self.registration)
		emma = self.add_adult("Emma", 18, household_role=CHILD)
		make_registration(self.week, emma, household=self.household.name)
		self.assertEqual(self.get_audience(), [self.mother.name])
		emma.reload().update({"primary_email": make_address()}).save()
		self.assertCountEqual(self.get_audience(), [self.mother.name, emma.name])

		peter = self.add_adult("Peter")
		make_registration(self.week, peter, household=self.household.name)
		message = self.make_message(send_to="Missing Forms", event=None)
		self.assertEqual(message.get_reach().left_out, {"no address": [peter.name]})

	def test_the_reminder_of_a_counselor_reaches_nobody_else(self):
		"""Micah is 20 and lives with his parents. An address of his own or not, they hear nothing of his place."""
		add_response(self.waiver, self.registration)
		make_form(title="Agreement", needed_for="Every Staff Member")
		micah = self.add_adult("Micah", 20, household_role=CHILD)
		self.serve(micah)
		message = self.make_message(send_to="Missing Forms", event=None)
		self.assertEqual(
			(self.get_waiting(message), message.get_reach().left_out), ([], {NO_ADDRESS: [micah.name]})
		)
		micah.reload().update({"primary_email": make_address()}).save()
		self.assertEqual(self.get_waiting(message), [micah.name])

	def test_a_parent_hears_of_a_junior_counselor(self):
		add_response(self.waiver, self.registration)
		make_form(title="Agreement", needed_for="Every Staff Member")
		self.serve(self.add_adult("Joel", 16, household_role=CHILD))
		self.assertEqual(self.get_audience(), [self.mother.name])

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

	def test_nobody_is_asked_twice_or_right_after_a_confirmation(self):
		"""The reminder waits a week when a family heard about a registration today, about whichever child."""
		ben = make_registration(self.week, self.ben, household=self.household.name).name
		for send in (
			lambda: send_change(ben, "Approved"),
			lambda: self.send(self.make_message(send_to="Missing Forms", event=self.week.name)),
		):
			frappe.db.delete("Communication")
			frappe.db.delete("Communication Link")
			self.assertEqual(self.get_audience(), [self.mother.name])
			send()
			self.assertIsNone(self.remind())
			# The office may still ask at once.
			message = self.make_message(send_to="Missing Forms", event=self.week.name)
			self.assertEqual(self.get_waiting(message), [self.mother.name])
			frappe.db.set_value(
				"Communication Link", {"parenttype": "Communication"}, "creation", add_days(nowdate(), -1)
			)
			self.assertEqual(self.get_audience(), [self.mother.name])

	def test_a_message_of_the_office_on_each_monday_holds_no_reminder_back(self):
		group = make_group(self.week, 5)
		self.registration.reload().update({"group_reservation": group.name}).save()
		self.send(self.make_message())
		self.send(self.make_message(send_to="Group Reservation", group_reservation=group.name))
		self.assertEqual(self.get_audience(), [self.mother.name])
		self.assertTrue(self.remind())
		self.assertIn(get_url("/camp/forms"), get_queued(self.address)[-1]["html"])

	def test_an_email_about_another_camp_week_or_another_family_stops_no_reminder(self):
		other = self.add_family()
		noah = frappe.db.get_value("Cmp Registration", {"registrant_name": other.full_name}, "name")
		send_change(noah, "Approved")
		self.assertEqual(self.get_audience(), [self.mother.name])
		later = make_registration(self.make_week("Canoe Trip", 60), self.ben, household=self.household.name)
		later.db_set("status", "Waitlisted")
		send_change(later.name, "Reinstated")
		self.assertEqual(self.get_audience(), [self.mother.name])

	def test_an_email_to_the_staff_stops_no_reminder_to_a_family_and_the_other_way_round(self):
		"""Micah lives with his parents, and his sister Anna goes to the camp week in which he serves."""
		make_form(title="Agreement", needed_for="Every Staff Member")
		micah = self.add_adult("Micah", 20, household_role=CHILD, primary_email=make_address())
		place = self.serve(micah)
		both = [self.mother.name, micah.name]
		self.assertCountEqual(self.get_audience(), both)

		def write(send_to: str) -> None:
			self.send(self.make_message(send_to=send_to, event=self.week.name))

		for number, (send, still_waiting) in enumerate(
			(
				(lambda: send_change(place.name, "Reinstated"), [self.mother.name]),
				(lambda: send_change(self.registration.name, "Approved"), [micah.name]),
				(lambda: write("Staff of a Session"), both),
				(lambda: write("Session"), both),
				# This one asks the staff too.
				(lambda: write("Missing Forms"), []),
			)
		):
			with self.subTest(number):
				frappe.db.delete("Communication")
				frappe.db.delete("Communication Link")
				send()
				self.assertTrue(frappe.db.exists("Communication Link", {"parenttype": "Communication"}))
				self.assertCountEqual(self.get_audience(), still_waiting)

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
