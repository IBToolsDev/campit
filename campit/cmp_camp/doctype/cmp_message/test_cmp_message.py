# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Messages to an audience: who gets one, one copy for each of them, and never a second one after a crash."""

import re
from functools import partial
from pathlib import Path
from unittest.mock import Mock, patch

import frappe
from frappe.utils import add_days, add_to_date, getdate, now_datetime
from requests.exceptions import HTTPError
from rq.timeouts import JobTimeoutException

from campit.accounts import get_address
from campit.cmp_camp import delivery, recipients
from campit.cmp_camp.consent import record
from campit.cmp_camp.delivery import deliver, send_due_messages, send_once
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	CAMP_APP,
	EMAIL,
	GIVEN,
	SMS,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import (
	CAMP_PROMOTIONS,
	CAMP_SAFETY,
	CAMP_UPDATES,
)
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_message.cmp_message import get_summary
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.email_templates import SEASON_INVITATION, TEMPLATES
from campit.cmp_camp.test_sending import SendingTestCase, get_queued, make_address
from campit.setup.sample_data import get_sample_email
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_order_races import RaceTestCase, run_at_once

LINK_MARK = "<!--unsubscribe_url-->"
# One white pixel.
PICTURE = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="


class DeliveryTestCase(SendingTestCase):
	"""Messages that go out in the test: their queue is a mock."""

	def setUp(self):
		super().setUp()
		self.queue = self.enterContext(patch.object(delivery, "queue"))
		frappe.db.delete("Cmp Check In")
		# A stored part is a savepoint here, so that the test still ends with a rollback.
		commit, rollback = partial(frappe.db.savepoint, "stored"), frappe.db.rollback
		commit()
		self.enterContext(patch.object(frappe.db, "commit", commit))
		self.enterContext(patch.object(frappe.db, "rollback", lambda: rollback(save_point="stored")))

	def make_message(self, **values):
		message = {
			"doctype": "Cmp Message",
			"send_to": "Session",
			"event": self.week.name if values.get("send_to", "Session") == "Session" else None,
			"subject": "Hello {{ first_name }}",
			"message": "<p>Camp starts soon, {{ full_name }}.</p>",
			**values,
		}
		return frappe.get_doc(message).insert()

	def make_text(self, **values):
		text = "{{ camp_name }}: camp starts soon, {{ first_name }}"
		return self.make_message(channel="Text Message", text_message=text, **values)

	def send(self, message) -> None:
		message.send()
		deliver(message.name)
		message.reload()

	def get_waiting(self, message) -> list[str]:
		return [recipient.person for recipient in message.get_reach().waiting]


class MessageTestCase(DeliveryTestCase):
	"""A camp week with Anna in it."""

	def setUp(self):
		super().setUp()
		self.week = self.make_week()
		make_registration(self.week, self.anna, household=self.household.name)

	def add_family(self, first_name: str = "Joan", **values) -> object:
		"""One more family with a child in the camp week. Returns the mother."""
		mother = make_person(first_name, 38, **{"primary_email": make_address(), **values})
		child = make_person("Noah", 9)
		household = self.make_family(mother, child)
		make_registration(self.week, child, household=household.name)
		return mother


class TestAudience(MessageTestCase):
	def test_a_camp_week_means_the_guardians_of_the_confirmed(self):
		other = self.add_family()
		counselor = make_person("Micah", 25, primary_email=make_address())
		make_registration(self.week, counselor)
		waiting = make_person("Ezra", 9)
		household = self.make_family(make_person("Lydia", 30, primary_email=make_address()), waiting)
		registration = make_registration(self.week, waiting, household=household.name)
		registration.db_set("status", "Waitlisted")

		message = self.make_message()
		self.assertCountEqual(self.get_waiting(message), [self.mother.name, other.name, counselor.name])

	def test_the_other_adults_of_the_household_read_along_when_asked(self):
		father = self.add_adult("Peter", primary_email=self.other_address)
		self.household.reload()
		next(row for row in self.household.members if row.member == father.name).is_guardian = 0
		self.household.save()
		aunt = self.add_adult("Joan", primary_email=make_address(), household_role="Other Adult")

		for values, expected in (
			({}, [self.mother]),
			({"include_household": 1}, [self.mother, father]),
			(
				{"include_household": 1, "household_roles": "Adults and Other Adults"},
				[self.mother, father, aunt],
			),
		):
			with self.subTest(values=values):
				message = self.make_message(**values)
				self.assertCountEqual(self.get_waiting(message), [person.name for person in expected])

	def test_a_group_means_its_families_and_its_leader(self):
		self.add_family("Someone else")
		leader = make_person("Walter", 50, primary_email=make_address())
		group = make_group(self.week, leader=leader.name)
		frappe.db.set_value("Cmp Registration", {"attendee": self.anna.name}, "group_reservation", group.name)

		message = self.make_message(send_to="Group Reservation", group_reservation=group.name)
		self.assertEqual(self.get_waiting(message), [leader.name, self.mother.name])

	def test_one_household_means_its_guardians(self):
		self.add_family()
		message = self.make_message(send_to="One Household", household=self.household.name)
		self.assertEqual(self.get_waiting(message), [self.mother.name])

	def test_a_cabin_means_the_families_of_its_campers_and_not_its_staff(self):
		self.add_family("In another cabin")
		counselor = make_person("Micah", 25, primary_email=make_address())
		place = make_registration(self.week, counselor)
		place.db_set("is_staff", 1)
		cabin = make_cabin().name
		in_it = {"attendee": ("in", (self.anna.name, counselor.name))}
		frappe.db.set_value("Cmp Registration", in_it, "cabin", cabin)
		# The same cabin in another camp week.
		other = make_registration(self.make_week("Canoe Trip", 40), make_person("Noah", 25))
		other.db_set("cabin", cabin)

		message = self.make_message(send_to="Cabin", event=self.week.name, cabin=cabin)
		self.assertEqual(self.get_waiting(message), [self.mother.name])
		for field in ("event", "cabin"):
			with self.subTest(field), self.assertRaisesRegex(frappe.ValidationError, "Choose the"):
				self.make_message(send_to="Cabin", **{"event": self.week.name, "cabin": cabin, field: None})
		message.update({"send_to": "Session"}).save()
		self.assertIsNone(message.cabin)

	def test_on_site_means_the_guardians_in_each_home_of_who_is_here(self):
		"""Not the adult staff, who are there, and not the family of somebody who has left or is still to come."""
		father = make_person("Peter", 41, primary_email=self.other_address)
		self.make_family(father, self.anna)
		make_check_in(frappe.get_last_doc("Cmp Registration", {"attendee": self.anna.name}))
		self.add_family("Lydia")
		noah = make_person("Noah", 9)
		stay = self.let_in(
			noah, self.make_family(make_person("Joan", 38, primary_email=make_address()), noah)
		)
		stay.save_by_code(status=RELEASED, collected_at=now_datetime())
		adult = make_person("Walter", 50, primary_email=make_address())
		self.let_in(adult)
		self.let_in(make_person("Micah", 25, primary_email=make_address()), is_staff=1)
		helper = make_person("Eli", 16, primary_email=make_address())
		guardian = make_person("Lois", 44, primary_email=make_address())
		self.let_in(helper, self.make_family(guardian, helper), is_staff=1)

		message = self.make_message(send_to="On Site", include_household=1)
		self.assertFalse(message.include_household)
		here = [self.mother.name, father.name, adult.name, guardian.name]
		self.assertCountEqual(self.get_waiting(message), here)

	def let_in(self, person, household=None, is_staff: int = 0):
		"""*person* has a place in the camp week and is at camp now. Returns the check-in."""
		registration = make_registration(self.week, person, household=household and household.name)
		registration.db_set("is_staff", is_staff)
		return make_check_in(registration)

	def test_the_season_ends_when_the_next_one_starts(self):
		frappe.db.set_single_value("Cmp Settings", "season_start_month", f"{getdate():%B}")
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings", "Cmp Settings")
		message = self.make_message(send_to="Everyone This Season")
		self.assertIn(self.mother.name, self.get_waiting(message))

		self.week.db_set("start_date", add_days(self.week.start_date, 366))
		self.assertNotIn(self.mother.name, self.get_waiting(message))

	def test_the_audience_is_named_and_only_that_one_stays(self):
		self.assertRaisesRegex(frappe.ValidationError, "Session", self.make_message, event=None)
		message = self.make_message(household=self.household.name)
		self.assertIsNone(message.household)


class TestReach(MessageTestCase):
	def test_the_form_says_who_is_left_out_and_why(self):
		no_address = self.add_family("Lois", primary_email=None)
		withdrawn = self.add_family("Eunice")
		record(withdrawn.name, EMAIL, CAMP_UPDATES, WITHDRAWN, CAMP_APP)
		blocked = self.add_family("Dorcas")
		self.unsubscribe(blocked.primary_email)
		same = self.add_family("Joanna", primary_email=self.address.upper())
		orphan = make_person("Mark", 9)
		household = make_household("Alone", {orphan.name: "Child"})
		make_registration(self.week, orphan, household=household.name)

		message = self.make_message()
		with self.set_user(make_user("Camp Office")):
			summary = get_summary(message.name)
		[reader] = summary["people"]
		self.assertEqual((summary["count"], summary["problem"]), (1, None))
		self.assertIn(reader["name"], (self.mother.name, same.name))
		left_out = {
			row["reason"]: [person["name"] for person in row["people"]] for row in summary["left_out"]
		}
		self.assertEqual(
			left_out,
			{
				"No guardian in the household": [orphan.name],
				"No email address": [no_address.name],
				"Did not agree to Camp Updates by email": [withdrawn.name],
				"Email blocked by a site-wide unsubscribe": [blocked.name],
				"Same email address as someone who gets it": [
					same.name if reader["name"] == self.mother.name else self.mother.name
				],
			},
		)

	def test_an_offer_needs_a_yes_and_an_urgent_email_reaches_everyone(self):
		offer = self.make_message(purpose=CAMP_PROMOTIONS)
		self.assertEqual(self.get_waiting(offer), [])
		record(self.mother.name, EMAIL, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		self.assertEqual(self.get_waiting(offer), [self.mother.name])

		record(self.mother.name, EMAIL, None, WITHDRAWN, CAMP_APP)
		self.assertEqual(self.get_waiting(self.make_message(purpose=CAMP_SAFETY)), [self.mother.name])


class TestSend(MessageTestCase):
	def test_everyone_gets_one_copy_and_a_resend_goes_only_to_the_others(self):
		message = self.make_message()
		self.send(message)
		self.assertEqual((message.status, message.recipients), ("Sent", 1))
		[email] = get_queued(self.address)
		self.assertEqual(email["subject"], "Hello Ruth")
		self.assertIn("Camp starts soon, Ruth Testfamily.", email["html"])
		self.assertRaisesRegex(frappe.ValidationError, "Nobody gets this message", message.send)

		late = self.add_family()
		self.assertEqual(get_summary(message.name)["count"], 1)
		self.send(message)
		self.assertEqual((message.status, message.recipients), ("Sent", 2))
		self.assertEqual(len(get_queued(late.primary_email)), 1)
		self.assertEqual(len(get_queued(self.address)), 1)

	def test_nobody_makes_an_urgent_message_by_hand(self):
		"""Only the camp app does, for everyone at camp. A copy of one is a message like any other."""
		message = self.make_message(is_urgent=1, status="Sending", send_key="k" * 32)
		self.assertEqual((message.reload().is_urgent, message.status, message.send_key), (0, "Draft", None))
		message.update({"is_urgent": 1}).save()
		self.assertEqual(message.reload().is_urgent, 0)
		message.save_by_code(is_urgent=1, status="Sent")
		copy = frappe.copy_doc(message).insert()
		self.assertEqual((copy.reload().is_urgent, copy.status), (0, "Draft"))

	def test_nobody_changes_a_message_on_its_way(self):
		message = self.make_message()
		message.update({"status": "Sent", "recipients": 40}).save()
		self.assertEqual((message.status, message.recipients), ("Draft", 0))

		message.send()
		self.assertRaisesRegex(frappe.ValidationError, "was sent", message.update({"subject": "New"}).save)
		self.assertRaisesRegex(frappe.ValidationError, "on its way", message.send)
		deliver(message.name)
		message.reload()
		self.assertRaisesRegex(frappe.ValidationError, "was sent", message.update({"subject": "New"}).save)

	def test_a_mistake_shows_before_anything_goes_out(self):
		self.assertRaisesRegex(
			frappe.ValidationError, "allergies", self.make_message, message="{{ allergies }}"
		)
		self.assertRaisesRegex(frappe.ValidationError, "empty", self.make_message(subject="").send)
		self.assertRaisesRegex(
			frappe.ValidationError, "empty", self.make_message(message="<p>&nbsp;</p>").send
		)
		with patch.object(delivery, "can_send_email", return_value=False):
			self.assertRaisesRegex(frappe.ValidationError, "email account", self.make_message().send)
		self.queue.assert_not_called()

	def test_the_form_offers_no_template_that_campit_sends_itself(self):
		"""Only the first words of the invitation are for somebody who writes a message."""
		script = Path(__file__).with_name("cmp_message.js").read_text()
		own = script.partition("OWN_TEMPLATES = [")[2].partition("]")[0]
		self.assertCountEqual(re.findall('"(.+)"', own), set(TEMPLATES) - {SEASON_INVITATION})
		self.assertIn(f'INVITATION = "{SEASON_INVITATION}"', script)

	def test_only_a_camp_manager_sends(self):
		message = self.make_message()
		for profile in ("Camp Nurse", "Camp Treasurer", "Camp Family"):
			with self.subTest(profile=profile), self.set_user(make_user(profile)):
				for call in (message.send, message.send_test, message.back_to_draft):
					self.assertRaises(frappe.PermissionError, call)
				self.assertRaises(frappe.PermissionError, get_summary, message.name)

	def test_only_news_has_a_link_to_stop_it(self):
		self.send(self.make_message())
		self.send(self.make_message(purpose=CAMP_SAFETY))
		news, urgent = get_queued(self.address)
		for part in ("html", "text"):
			# Frappe puts the link of each reader there when it sends.
			self.assertIn(LINK_MARK, news[part])
			self.assertNotIn(LINK_MARK, urgent[part])
		self.assertIn("Unsubscribe from Camp Updates", news["html"])

	def test_a_file_goes_along_and_a_picture_in_the_text_opens_for_the_readers(self):
		message = self.make_message(message=f'<p>The lake: <img src="data:image/png;base64,{PICTURE}"></p>')
		about = {"attached_to_doctype": message.doctype, "attached_to_name": message.name}
		file = {"doctype": "File", "file_name": "packing-list.txt", "content": "Bible", "is_private": 1}
		file = frappe.get_doc({**file, **about}).insert()
		self.assertIn('src="/private/files/', message.message)
		self.send(message)

		self.assertNotIn("/private/files/", message.message)
		picture = frappe.get_doc("File", {**about, "is_private": 0})
		[email] = get_queued(self.address)
		self.assertIn(frappe.utils.get_url(picture.file_url), email["html"])
		self.assertEqual(file.reload().is_private, 1)
		queued = frappe.get_doc("Email Queue", email["name"])
		self.assertEqual([row["fid"] for row in frappe.parse_json(queued.attachments)], [file.name])

	def test_nobody_opens_a_private_file_that_they_cannot_read(self):
		about = {"attached_to_doctype": "Note", "attached_to_name": frappe.generate_hash(length=8)}
		frappe.get_doc(
			{"doctype": "Note", "title": about["attached_to_name"], "name": about["attached_to_name"]}
		).insert()
		file = {"doctype": "File", "file_name": "nurse.png", "content": "x", "is_private": 1, **about}
		file = frappe.get_doc(file).insert()
		message = self.make_message(message=f'<p>Hello <img src="{file.unique_url}"></p>')
		with self.set_user(make_user("Camp Office")):
			self.assertRaises(frappe.PermissionError, message.send)
		self.assertEqual(file.reload().is_private, 1)

	def test_the_test_goes_to_the_user_alone_and_at_once(self):
		message = self.make_message()
		office = make_user("Camp Office")
		with self.set_user(office), patch.object(delivery, "send_now") as send_now:
			address = message.send_test()
		self.assertEqual(address, get_address(office))
		send_now.assert_called_once()
		self.assertEqual([email["subject"] for email in get_queued(address)], ["Test: Hello Ruth"])
		self.assertEqual(get_queued(self.address), [])
		self.assertEqual(message.reload().get_copies(), [])

		frappe.db.set_value("User", office, "email", get_sample_email("Deborah", "Ephraim"))
		with self.set_user(office):
			self.assertRaisesRegex(frappe.ValidationError, "sample login", message.send_test)


class TestSchedule(MessageTestCase):
	def test_a_message_waits_for_its_time(self):
		message = self.make_message(send_after=add_to_date(now_datetime(), hours=2))
		message.send()
		self.assertEqual(message.status, "Scheduled")
		self.assertRaisesRegex(frappe.ValidationError, "Back to Draft", message.save)
		send_due_messages()
		self.queue.assert_not_called()

		message.reload().db_set("send_after", add_to_date(now_datetime(), minutes=-1))
		send_due_messages()
		self.queue.assert_called_once_with(message.name)
		self.assertEqual(message.reload().status, "Sending")
		self.assertRaisesRegex(frappe.ValidationError, "not waiting", message.back_to_draft)

	def test_the_office_can_take_it_back(self):
		message = self.make_message(send_after=add_to_date(now_datetime(), hours=2))
		message.send()
		message.back_to_draft()
		message.update({"subject": "New"}).save()
		self.assertEqual(message.status, "Draft")

	def test_a_scheduled_message_waits_while_the_site_cannot_send(self):
		message = self.make_message(send_after=add_to_date(now_datetime(), hours=2))
		message.send()
		message.db_set("send_after", add_to_date(now_datetime(), minutes=-1))
		with patch.object(delivery, "can_send_email", return_value=False):
			send_due_messages()
		self.assertEqual(message.reload().status, "Scheduled")


class TestCrash(MessageTestCase):
	def setUp(self):
		super().setUp()
		self.mothers = [self.mother, *(self.add_family(name) for name in ("Joan", "Lydia", "Phoebe"))]
		self.enterContext(patch.object(delivery, "EMAILS_AT_ONCE", 2))
		self.message = self.make_message()
		self.message.send()

	def break_at(self, number: int, error: BaseException):
		"""The email with *number* fails with *error*. The ones before it work."""
		calls = iter(range(1, 100))

		def send_email(*args, **kwargs):
			if next(calls) == number:
				raise error
			return real(*args, **kwargs)

		real = delivery.send_email
		return patch.object(delivery, "send_email", send_email)

	def count_emails(self) -> list[int]:
		return sorted(len(get_queued(mother.primary_email)) for mother in self.mothers)

	def test_a_half_sent_message_goes_on_where_the_dead_job_stopped(self):
		with self.break_at(4, JobTimeoutException()):
			self.assertRaises(JobTimeoutException, deliver, self.message.name)
		# What the job did not store is lost with it.
		frappe.db.rollback()
		self.assertEqual(self.message.reload().status, "Sending")
		self.assertEqual(self.count_emails(), [0, 0, 1, 1])

		send_due_messages()
		self.assertEqual(self.queue.call_count, 1)
		long_ago = add_to_date(now_datetime(), minutes=-delivery.STALLED_AFTER - 1)
		self.message.db_set("modified", long_ago, update_modified=False)
		send_due_messages()
		self.assertEqual(self.queue.call_count, 2)
		deliver(self.message.name)
		self.assertEqual(self.count_emails(), [1, 1, 1, 1])
		self.assertEqual(self.message.reload().status, "Sent")

	def test_a_failure_before_the_first_copy_gives_the_draft_back(self):
		with self.break_at(1, ValueError("no <server>")):
			deliver(self.message.name)
		self.assertEqual(self.message.reload().status, "Draft")
		self.assertEqual(self.count_emails(), [0, 0, 0, 0])
		comment = frappe.get_last_doc("Comment", {"reference_name": self.message.name})
		self.assertIn("Sending stopped: no &lt;server&gt;", comment.content)

	def test_a_failure_later_keeps_the_words_and_leaves_the_others_waiting(self):
		with self.break_at(3, ValueError("no server")):
			deliver(self.message.name)
		self.message.reload()
		self.assertEqual((self.message.status, self.message.recipients), ("Sent", 2))
		self.send(self.message)
		self.assertEqual(self.count_emails(), [1, 1, 1, 1])

	def test_someone_who_unsubscribes_meanwhile_gets_nothing(self):
		with self.break_at(3, JobTimeoutException()):
			self.assertRaises(JobTimeoutException, deliver, self.message.name)
		frappe.db.rollback()
		[last, _other] = self.message.get_reach().waiting
		record(last.person, EMAIL, CAMP_UPDATES, WITHDRAWN, CAMP_APP)
		deliver(self.message.name)
		self.assertEqual(get_queued(last.address), [])


class TestText(MessageTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.set_single_value("SMS Settings", "sms_gateway_url", "https://sms.example.com")
		self.send_sms = self.enterContext(patch.object(delivery, "send_sms"))
		self.change_mother(primary_phone="555-0100")

	def agree(self, person: str) -> None:
		record(person, SMS, CAMP_UPDATES, GIVEN, CAMP_APP)

	def test_a_text_goes_only_to_the_number_that_agreed(self):
		message = self.make_text()
		self.assertEqual(self.get_waiting(message), [])
		self.agree(self.mother.name)
		self.assertEqual(self.get_waiting(message), [self.mother.name])
		self.change_mother(primary_phone="555-0101")
		self.assertEqual(self.get_waiting(message), [])

	def test_a_text_is_kept_with_its_number(self):
		self.agree(self.mother.name)
		message = self.make_text()
		self.assertEqual(message.subject, "{{ camp_name }}: camp starts soon, {{ first_name }}")
		self.send(message)
		[(numbers, text), options] = self.send_sms.call_args
		self.assertEqual((numbers, options), (["555-0100"], {"success_msg": False}))
		self.assertTrue(text.endswith(": camp starts soon, Ruth"))
		copy = frappe.get_last_doc("Communication", {"reference_name": self.mother.name})
		self.assertEqual((copy.phone_no, copy.delivery_status), ("555-0100", "Sent"))
		self.assertEqual((message.status, message.recipients), ("Sent", 1))

	def test_a_refused_number_is_tried_again_only_when_it_changes(self):
		self.agree(self.mother.name)
		message = self.make_text()
		self.send_sms.side_effect = HTTPError(response=Mock(status_code=400))
		self.send(message)
		self.assertEqual((message.status, message.recipients), ("Sent", 0))
		[left_out] = get_summary(message.name)["left_out"]
		self.assertEqual(left_out["reason"], "The text did not go out")

		self.change_mother(primary_phone="555-0102")
		self.agree(self.mother.name)
		self.send_sms.side_effect = None
		self.send(message)
		self.assertEqual(self.send_sms.call_args.args[0], ["555-0102"])
		self.assertEqual(message.recipients, 1)

	def test_a_gateway_that_is_down_stops_the_message(self):
		self.agree(self.mother.name)
		message = self.make_text()
		self.send_sms.side_effect = HTTPError(response=Mock(status_code=503))
		self.send(message)
		self.assertEqual(message.status, "Draft")
		self.assertEqual(self.get_waiting(message), [self.mother.name])

	def test_a_job_that_dies_while_it_texts_never_texts_that_person_again(self):
		self.agree(self.mother.name)
		message = self.make_text()
		message.send()
		self.send_sms.side_effect = SystemExit
		self.assertRaises(SystemExit, deliver, message.name)
		self.send_sms.side_effect = None
		deliver(message.name)
		self.assertEqual(self.send_sms.call_count, 1)
		self.assertEqual(message.reload().recipients, 0)
		self.assertIn(recipients.FAILED, message.get_reach().left_out)

	def test_the_form_says_what_keeps_texts_from_going_out(self):
		message = self.make_text()
		with self.set_user(make_user("Camp Office")):
			self.assertIn("add your role to SMS Settings", get_summary(message.name)["problem"])
		frappe.db.set_single_value("SMS Settings", "sms_gateway_url", "")
		self.assertIn("fill in SMS Settings", get_summary(message.name)["problem"])
		self.assertRaisesRegex(frappe.ValidationError, "SMS Settings", message.send)


class TestSendOnce(MessageTestCase):
	def test_a_second_run_of_a_job_sends_nothing(self):
		values = {
			"send_to": "One Household",
			"household": self.household.name,
			"subject": "Forms",
			"message": "<p>Hello</p>",
		}
		name = send_once("forms-2027-W14", **values)
		self.queue.assert_called_once_with(name)
		deliver(name)
		self.assertIsNone(send_once("forms-2027-W14", **values))
		self.queue.assert_called_once()
		self.assertEqual(len(get_queued(self.address)), 1)
		self.assertEqual(frappe.db.get_value("Cmp Message", name, ["status", "recipients"]), ("Sent", 1))


class TestSendOnceRace(RaceTestCase):
	def test_two_jobs_at_once_make_one_message(self):
		household = make_household("Testfamily", {make_person("Ruth", 40).name: "Adult"})
		self.households.append(household.name)
		self.people += [row.member for row in household.members]
		frappe.db.commit()  # nosemgrep: frappe-manual-commit (the other connections read it)
		key = frappe.generate_hash(length=12)
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.delete, "Cmp Message", {"send_key": ("like", f"{key}%")})
		values = {"send_to": "One Household", "household": household.name, "subject": "Hello"}
		# The first message of a site also makes the counter of the numbers, which the jobs would fight for.
		send_once(f"{key}-before", **values)

		job = partial(send_once, key, **values)
		results = run_at_once(job, job, job)
		self.assertEqual(sum(result is None for result in results), 2, results)
		self.assertEqual(frappe.db.count("Cmp Message", {"send_key": key}), 1)
