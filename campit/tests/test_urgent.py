# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The urgent message: who gets it, that it leaves at once and once, and whom the camp has to call afterwards."""

from functools import partial
from smtplib import SMTPRecipientsRefused, SMTPServerDisconnected
from unittest.mock import Mock, patch

import frappe
from frappe import client
from frappe.email.doctype.email_queue.email_queue import EmailQueue
from frappe.model.document import Document
from frappe.utils import add_to_date, now_datetime
from requests.exceptions import HTTPError

from campit.cmp_camp import delivery, stays
from campit.cmp_camp.consent import record
from campit.cmp_camp.delivery import EMAIL_CHANNEL, TEXT_CHANNEL, deliver, send_due_messages
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import CAMP_APP, GIVEN, SMS
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import (
	CAMP_SAFETY,
	CAMP_UPDATES,
)
from campit.cmp_camp.doctype.cmp_message.cmp_message import CmpMessage
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.recipients import Reach, Recipient
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR
from campit.cmp_staff.test_duty import DutyTestCase
from campit.tests.clock import at
from campit.tests.people import make_household, make_person
from campit.tests.test_order_races import RaceTestCase, run_at_once
from campit.tests.test_orders import make_key
from campit.tests.test_sample_data import make_email_account
from campit.urgent import (
	get_reach,
	get_result,
	get_sent,
	get_staff_reach,
	message_staff,
	send_again,
	send_urgent,
)

MESSAGE = "Cmp Message"
WORDS = "What has happened: a tree fell on the dining hall, and nobody is hurt.\nWhere to call: 555-0100"
LINK_MARK = "<!--unsubscribe_url-->"


class UrgentTestCase(DutyTestCase):
	"""Anna is at camp. Her mother Ruth has an email address, a phone, and said yes to texts."""

	def setUp(self):
		super().setUp()
		make_email_account()
		self.queue = self.enterContext(patch.object(delivery, "queue"))
		commit, rollback = partial(frappe.db.savepoint, "stored"), frappe.db.rollback
		commit()
		self.enterContext(patch.object(frappe.db, "commit", commit))
		self.enterContext(
			patch.object(frappe.db, "rollback", lambda save_point="stored": rollback(save_point=save_point))
		)
		frappe.db.set_single_value("SMS Settings", "sms_gateway_url", "https://sms.example.com")
		self.enterContext(patch.object(delivery, "check_sms_permission"))
		self.send_sms = self.enterContext(patch.object(delivery, "send_sms"))
		frappe.db.delete(MESSAGE, {"is_urgent": 1})
		self.director = self.users[DIRECTOR]
		self.last_phone = 1000
		self.ruth = self.make_adult("Ruth")
		self.anna = make_person("Anna", 9)
		self.make_home(self.anna, self.ruth)
		self.stay = self.let_in(self.anna)

	def make_adult(self, first_name: str, has_agreed: bool = True, **values) -> Document:
		self.last_phone += 1
		phone = f"+1 555 234 {self.last_phone}"
		adult = make_person(
			first_name, 40, **{"primary_email": make_address(), "primary_phone": phone, **values}
		)
		if has_agreed and adult.primary_phone:
			record(adult.name, SMS, CAMP_SAFETY, GIVEN, CAMP_APP)
		return adult

	def make_home(self, child: Document, *adults: Document) -> str:
		roles = {**{adult.name: "Adult" for adult in adults}, child.name: "Child"}
		return make_household(child.last_name, roles).name

	def let_in(self, person: Document, week: Document | None = None, **values) -> Document:
		"""*person* has a place in the camp week and came an hour ago. Returns the check-in."""
		home = {"parenttype": "Cmp Household", "member": person.name}
		values.setdefault("household", frappe.db.get_value("Cmp Household Member", home, "parent"))
		registration = make_registration(week or self.week, person, override_reason="Late", **values)
		return make_check_in(registration, arrived_on=add_to_date(now_datetime(), hours=-1))

	def add_family(self, first_name: str, **values) -> Document:
		"""One more child at camp. Returns the mother, who is *first_name*."""
		mother = self.make_adult(first_name, **values)
		child = make_person(f"Child of {first_name}", 9)
		self.make_home(child, mother)
		self.let_in(child)
		return mother

	def send(self, key: str | None = None, message: str = WORDS) -> str:
		return self.call(self.director, send_urgent, "Everyone is safe", message, key or make_key())

	def send_and_deliver(self) -> dict:
		"""Send it, run its jobs, and return the result."""
		name = self.send()
		for call in self.queue.call_args_list:
			self.call(self.director, deliver, call.args[0])
		return self.get_result(name)

	def get_result(self, name: str) -> dict:
		return self.call(self.director, get_result, name)

	def get_counts(self, answer: dict) -> list[int]:
		return [answer[count] for count in ("families", "email", "text", "both", "nobody")]

	def get_emailed(self) -> set[str]:
		"""The addresses of all emails."""
		return set(
			frappe.get_all(
				"Email Queue Recipient", {"creation": (">", self.stay.creation)}, pluck="recipient"
			)
		)


class TestWhoGetsIt(UrgentTestCase):
	def assert_reaches(self, *adults: Document) -> None:
		self.send_and_deliver()
		self.assertEqual(self.get_emailed(), {adult.primary_email for adult in adults})
		texted = [call.args[0][0] for call in self.send_sms.call_args_list]
		self.assertCountEqual(texted, [adult.primary_phone for adult in adults])

	def test_the_guardians_of_who_is_here_and_nobody_else(self):
		stays = self.add_family("Lydia")
		self.add_family("Released")
		child = frappe.db.get_value("Cmp Person", {"first_name": "Child of Released"}, "name")
		left = frappe.get_doc("Cmp Check In", {"person": child})
		left.save_by_code(status=RELEASED, collected_at=add_to_date(now_datetime(), minutes=-1))
		to_come = self.make_adult("To come")
		child = make_person("Eva", 9)
		self.make_home(child, to_come)
		make_registration(self.week, child, override_reason="Late")
		# A day camper whom nobody released yesterday: nobody knows who came for them.
		day_camp = self.make_running_week("Day Camp", -2, 2, session_type="Day Camp Week")
		child = make_person("Leo", 9)
		self.make_home(child, self.make_adult("Yesterday"))
		self.let_in(child, day_camp).db_set("arrived_on", f"{self.day(-1)} 09:00:00")
		self.assert_reaches(self.ruth, stays)

	def test_a_child_who_is_still_here_after_the_last_day(self):
		with at(f"{self.day(6)} 09:00"):
			self.assertEqual(self.get_counts(self.call(self.director, get_reach)), [1, 1, 1, 1, 0])

	def test_brothers_and_sisters_give_one_family_and_one_message(self):
		ben = make_person("Ben", 7)
		self.add_to_home(ben, "Child")
		self.let_in(ben)
		self.assertEqual(self.get_counts(self.call(self.director, get_reach)), [1, 1, 1, 1, 0])
		self.assert_reaches(self.ruth)

	def add_to_home(self, person: Document, role: str) -> None:
		"""Into the household that registered Anna."""
		home = frappe.db.get_value("Cmp Registration", self.stay.registration, "household")
		home = frappe.get_doc("Cmp Household", home)
		home.append("members", {"member": person.name, "household_role": role})
		home.save()

	def test_parents_with_two_homes_both_get_it(self):
		father = self.make_adult("Peter")
		self.make_home(self.anna, father)
		self.assertEqual(self.get_counts(self.call(self.director, get_reach)), [1, 1, 1, 1, 0])
		self.assert_reaches(self.ruth, father)

	def test_an_adult_camper_reads_it_and_the_adult_staff_hear_it(self):
		walter = self.make_adult("Walter")
		self.let_in(walter)
		make_check_in(self.place, arrived_on=now_datetime())
		self.assert_reaches(self.ruth, walter)

	def test_the_guardians_of_a_young_counselor(self):
		"""Under the adult age. The counselor hears it at camp, and the guardians do not."""
		mother = self.make_adult("Lois")
		helper = make_person("Eli", 16, primary_email=make_address())
		self.make_home(helper, mother)
		self.let_in(helper, selection="Counselor")
		self.assert_reaches(self.ruth, mother)

	def test_somebody_whom_a_restriction_keeps_away_gets_nothing_and_stands_nowhere(self):
		peter = self.make_adult("Peter")
		self.add_to_home(peter, "Adult")
		self.assert_no_trace_of(peter)

	def test_nor_in_another_home(self):
		peter = self.make_adult("Peter")
		self.make_home(self.anna, peter)
		self.assert_no_trace_of(peter)

	def assert_no_trace_of(self, peter: Document) -> None:
		"""Also when the mother has the same address and the same phone, and he would read along."""
		restrict(self.anna.name, peter.name)
		result = self.send_and_deliver()
		self.assertEqual(self.get_emailed(), {self.ruth.primary_email})
		self.assertEqual(self.send_sms.call_count, 1)
		for answer in (result, self.call(self.director, get_reach)):
			self.assertEqual(self.get_counts(answer), [1, 1, 1, 1, 0])
			self.assertNotIn("Peter", frappe.as_json(answer))

		same = {"primary_phone": peter.primary_phone, "primary_email": peter.primary_email}
		self.ruth.reload().update(same).save()
		reach = self.call(self.director, get_reach)
		self.assertEqual(self.get_counts(reach), [1, 0, 0, 0, 1])
		self.assertEqual([adult["phone"] for adult in reach["to_call"][0]["adults"]], [None])

	def test_it_is_about_who_was_here_when_it_was_written(self):
		"""A family that comes later reads nothing about what is over, also when the message goes on afterwards."""
		name = self.send()
		late = self.add_family("Late")
		frappe.db.set_value(
			"Cmp Check In",
			{"person": ("!=", self.anna.name)},
			"arrived_on",
			add_to_date(now_datetime(), minutes=5),
		)
		self.call(self.director, deliver, name)
		self.assertNotIn(late.primary_email, self.get_emailed())
		self.assertEqual(self.get_result(name)["families"], 1)

	def test_a_child_who_stays_for_the_next_camp_week_was_here_all_the_time(self):
		week = self.make_running_week("Senior Week", 4, 9)
		again = make_registration(week, self.anna, override_reason="Yes")
		with at(f"{self.day(4)} 10:00"):
			name = self.send()
		with at(f"{self.day(4)} 14:00"):
			self.call(self.director, stays.begin, again)
		with at(f"{self.day(4)} 14:05"):
			subjects = frappe.get_doc("Cmp Message", name).get_subjects()
			self.assertEqual([subject.person for subject in subjects], [self.anna.name])


class TestReachAndResult(UrgentTestCase):
	"""Whom each message reaches, before the send and after it."""

	def setUp(self):
		super().setUp()
		self.lydia = self.add_family("Lydia", has_agreed=False)
		self.joan = self.add_family("Joan", primary_email=None)
		self.dorcas = self.add_family("Dorcas")
		frappe.get_doc(
			{"doctype": "Email Unsubscribe", "email": self.dorcas.primary_email, "global_unsubscribe": 1}
		).insert()
		self.lost = self.add_family("Mary", primary_email=None, primary_phone=None)
		self.no_yes = self.add_family("Martha", has_agreed=False, primary_email=None)

	def get_kinds(self, answer: dict) -> dict[str, str]:
		return {family["campers"][0]["name"].split()[2]: family["reached_by"] for family in answer["to_call"]}

	def test_the_counts_before_and_after(self):
		reach = self.call(self.director, get_reach)
		self.assertEqual(self.get_counts(reach), [6, 2, 3, 1, 2])
		self.assertEqual(reach["problems"], [])
		kinds = {"Mary": "nobody", "Martha": "nobody", "Lydia": "email", "Joan": "text", "Dorcas": "text"}
		self.assertEqual(self.get_kinds(reach), kinds)

		result = self.send_and_deliver()
		self.assertEqual(self.get_counts(result), [6, 2, 3, 1, 2])
		self.assertEqual(self.get_kinds(result), kinds)
		self.assertEqual((result["gone"], result["all"], result["is_on_its_way"]), (5, 5, False))
		self.assertFalse(result["can_send_again"])
		self.assertIn("a tree fell", result["message"])

	def test_the_children_for_whom_nobody_was_reached_come_first_with_the_phones(self):
		result = self.send_and_deliver()
		self.assertEqual([family["reached_by"] for family in result["to_call"]][:2], ["nobody", "nobody"])
		martha, mary = result["to_call"][:2]
		self.assertEqual(martha["campers"][0]["name"], "Child of Martha Testfamily")
		self.assertEqual(
			martha["adults"],
			[
				{
					"name": "Martha Testfamily",
					"phone": self.no_yes.primary_phone,
					"reasons": ["No email address"],
					"is_reached": False,
				}
			],
		)
		self.assertIsNone(mary["adults"][0]["phone"])

	def test_an_address_that_is_blocked_shows_and_the_text_goes(self):
		result = self.send_and_deliver()
		[blocked] = [f for f in result["to_call"] if f["campers"][0]["name"].startswith("Child of Dorcas")]
		self.assertEqual(blocked["adults"][0]["reasons"], ["Email blocked by a site-wide unsubscribe"])
		self.assertNotIn(self.dorcas.primary_email, self.get_emailed())
		self.assertIn([self.dorcas.primary_phone], [call.args[0] for call in self.send_sms.call_args_list])

	def test_a_parent_who_got_nothing_shows_when_the_other_one_did(self):
		father = self.make_adult("Peter", primary_email=None, has_agreed=False)
		self.make_home(self.anna, father)
		result = self.send_and_deliver()
		[anna] = [family for family in result["to_call"] if family["reached_by"] == "not_everyone"]
		self.assertEqual([adult["is_reached"] for adult in anna["adults"]], [True, False])
		self.assertEqual(anna["adults"][1]["phone"], father.primary_phone)

	def test_a_child_whom_nobody_reads_about(self):
		"""A child without a guardian in Campit, whose brother is not at camp."""
		self.let_in(make_person("Moses", 9))
		reach = self.call(self.director, get_reach)
		[moses] = [
			family for family in reach["to_call"] if family["campers"][0]["name"] == "Moses Testfamily"
		]
		self.assertEqual((moses["reached_by"], moses["adults"]), ("nobody", []))

	def test_who_was_released_since_leaves_the_list(self):
		name = self.send()
		self.assertEqual(self.get_counts(self.get_result(name)), [6, 2, 3, 1, 2])
		for stay in frappe.get_all("Cmp Check In", pluck="name"):
			frappe.get_doc("Cmp Check In", stay).save_by_code(status=RELEASED, collected_at=now_datetime())
		self.assertEqual(self.get_counts(self.get_result(name)), [0, 0, 0, 0, 0])

	def test_without_a_text_service_the_email_goes_alone(self):
		frappe.db.set_single_value("SMS Settings", "sms_gateway_url", "")
		reach = self.call(self.director, get_reach)
		self.assertEqual(self.get_counts(reach), [6, 2, 0, 0, 4])
		[problem] = reach["problems"]
		self.assertIn("can't send texts yet", problem)
		result = self.send_and_deliver()
		self.assertEqual(frappe.db.count(MESSAGE, {"is_urgent": 1, "status": "Sent"}), 1)
		self.assertEqual(self.get_counts(result), [6, 2, 0, 0, 4])

	def test_without_an_email_account_the_text_goes_alone(self):
		with patch.object(delivery, "can_send_email", return_value=False):
			self.assertEqual(self.get_counts(self.call(self.director, get_reach)), [6, 0, 3, 0, 3])
			result = self.send_and_deliver()
			self.assertEqual((result["text"], result["email"]), (3, 0))
			self.assertEqual(result["message"], "{{ camp_name }}: " + WORDS)
			frappe.db.set_single_value("SMS Settings", "sms_gateway_url", "")
			self.assertRaisesRegex(frappe.ValidationError, "call them", self.send)


class TestSend(UrgentTestCase):
	def test_the_words_go_by_email_and_by_text_at_once(self):
		# Frappe drops the words of an email that has left.
		with patch.object(EmailQueue, "redact_message"):
			self.send_and_deliver()
		email, text = [
			frappe.get_doc(MESSAGE, name)
			for name in frappe.get_all(MESSAGE, {"is_urgent": 1}, pluck="name", order_by="creation, name")
		]
		for message, channel in ((email, EMAIL_CHANNEL), (text, TEXT_CHANNEL)):
			self.assertEqual(
				(message.channel, message.send_to, message.purpose), (channel, "On Site", CAMP_SAFETY)
			)
			self.assertEqual((message.status, message.recipients, message.owner), ("Sent", 1, self.director))
		self.assertEqual(
			[call.args for call in self.queue.call_args_list], [(email.name, True), (text.name, True)]
		)

		[queued] = get_queued(self.ruth.primary_email)
		self.assertEqual(queued["subject"], "Everyone is safe")
		self.assertIn("a tree fell on the dining hall, and nobody is hurt.<br>Where to call", queued["html"])
		self.assertNotIn(LINK_MARK, queued["html"] + queued["text"])
		# Not with the next run of the queue.
		self.assertEqual(frappe.db.get_value("Email Queue", queued["name"], "status"), "Sent")
		[(numbers, words), _options] = self.send_sms.call_args
		self.assertEqual(numbers, [self.ruth.primary_phone])
		self.assertTrue(words.endswith(f": {WORDS}"))

	def test_a_second_tap_sends_nothing_again(self):
		key = make_key()
		name = self.send(key)
		self.assertEqual([self.send(key), self.send(key)], [name, name])
		self.assertEqual(self.queue.call_count, 2)
		self.assertEqual(frappe.db.count(MESSAGE, {"is_urgent": 1}), 2)
		# The same moment: the first one is stored after this one has looked.
		with patch("campit.urgent.find_sent", side_effect=[None, name]):
			self.assertEqual(self.send(key), name)
		self.assertEqual(frappe.db.count(MESSAGE, {"is_urgent": 1}), 2)

	def test_what_nobody_filled_in_does_not_go_out(self):
		frappe.db.set_single_value("Cmp Settings", "phone", "555-0100")
		frappe.clear_document_cache("Cmp Settings")
		first = self.call(self.director, get_reach)["message"]
		self.assertEqual(first, "What has happened: \nWhere to call: 555-0100")
		for words, refusal in ((first, "Write what has happened"), (" ", "Write a subject and a message")):
			with self.subTest(words), self.assertRaisesRegex(frappe.ValidationError, refusal):
				self.send(message=words)
		self.queue.assert_not_called()

	def test_what_somebody_types_is_text(self):
		message = frappe.get_doc(MESSAGE, self.send(message="Come to <b>gate 2</b> & call\n\nThank you"))
		self.assertIn("Come to &lt;b&gt;gate 2&lt;/b&gt; &amp; call", message.message)
		self.assertEqual(message.message.count("<p>"), 2)

	def test_nobody_at_camp(self):
		self.stay.save_by_code(status=RELEASED, collected_at=now_datetime())
		self.assertRaisesRegex(frappe.ValidationError, "reaches a family", self.send)

	def test_only_a_camp_manager_counts_sends_and_reads_the_result(self):
		name = self.send()
		for method, args in (
			(get_reach, ()),
			(get_sent, ()),
			(get_result, (name,)),
			(send_again, (name,)),
			(send_urgent, ("Fire", WORDS, make_key())),
			(get_staff_reach, (self.week.name,)),
			(message_staff, (self.week.name, "Meeting", "At nine.", EMAIL_CHANNEL, make_key())),
		):
			with self.subTest(method.__name__):
				self.assert_only(DIRECTOR, method, *args)
		self.assertEqual(self.queue.call_count, 2)

	def test_nor_through_the_form_or_a_copy(self):
		"""The same people on the form of Cmp Message, and with the methods that Frappe has for every record."""
		urgent = frappe.get_doc(MESSAGE, self.send())
		new = {
			"doctype": MESSAGE,
			"send_to": "On Site",
			"purpose": CAMP_SAFETY,
			"subject": "Fire",
			"message": "Fire",
		}
		for job, user in self.users.items():
			if job == DIRECTOR:
				continue
			for way, call in {
				"insert": lambda: client.insert(new),
				"copy": lambda: frappe.copy_doc(urgent).insert(),
				"read": lambda: client.get(MESSAGE, urgent.name),
				"count": lambda: client.get_count(MESSAGE),
				"send": lambda: frappe.get_doc(MESSAGE, urgent.name).send(),
				"change": lambda: client.set_value(MESSAGE, urgent.name, "status", "Draft"),
			}.items():
				with self.subTest(job, way=way), self.assertRaises(frappe.PermissionError):
					self.call(user, call)
		self.assertEqual(self.queue.call_count, 2)

		# A Camp Manager who copies one gets a draft that is like any other message, and changes no urgent one.
		copy = self.call(self.director, lambda: frappe.copy_doc(urgent).insert())
		self.assertEqual((copy.reload().is_urgent, copy.status, copy.send_key), (0, "Draft", None))
		with self.set_user(self.director), self.assertRaisesRegex(frappe.ValidationError, "was sent"):
			urgent.reload().update({"message": "All is well"}).save()

	def test_the_tab_leads_to_the_last_ones(self):
		name = self.send()
		[row] = self.call(self.director, get_sent)
		self.assertEqual(
			(row["message"], row["subject"], row["sent_by"]), (name, "Everyone is safe", "Boaz Testfamily")
		)
		frappe.db.set_value(MESSAGE, {"is_urgent": 1}, "creation", add_to_date(now_datetime(), hours=-25))
		self.assertEqual(self.call(self.director, get_sent), [])

	def test_no_other_message_has_a_result_here(self):
		message = {"doctype": MESSAGE, "send_to": "On Site", "subject": "Hello", "message": "Hello"}
		message = frappe.get_doc(message).insert()
		for name in (message.name, "nothing"):
			with self.assertRaisesRegex(frappe.PermissionError, "find this message"):
				self.get_result(name)


class TestWhenAServiceIsDown(UrgentTestCase):
	def setUp(self):
		super().setUp()
		self.others = [self.add_family(name) for name in ("Joan", "Lydia")]

	def deliver(self, name: str) -> None:
		self.call(self.director, deliver, name)

	def get_pair(self) -> list[str]:
		return frappe.get_all(MESSAGE, {"is_urgent": 1}, pluck="name", order_by="creation, name")

	def test_the_email_service(self):
		"""Its queue goes on later. Until then these families are to be called."""
		self.send()
		email, text = self.get_pair()
		with patch.object(EmailQueue, "send", side_effect=SMTPServerDisconnected) as send:
			self.deliver(email)
		self.assertEqual(send.call_count, 1, "One try is enough to know")
		self.assertEqual(frappe.db.get_value(MESSAGE, email, "status"), "Sent")
		self.assertEqual(len(self.get_emailed()), 3)
		result = self.get_result(email)
		self.assertEqual(self.get_counts(result), [3, 0, 3, 0, 0])
		self.assertTrue(result["is_on_its_way"])
		self.assertFalse(result["can_send_again"])
		self.assertEqual(result["to_call"][0]["adults"][0]["reasons"], ["The email has not gone out yet"])

		frappe.db.set_value("Email Queue", {"reference_name": email}, "status", "Sent")
		self.deliver(text)
		self.assertEqual(self.get_counts(self.get_result(email)), [3, 3, 3, 3, 0])

	def test_one_address_that_the_email_service_refuses(self):
		self.send()
		email, _text = self.get_pair()
		with patch.object(EmailQueue, "send", side_effect=SMTPRecipientsRefused({})) as send:
			self.deliver(email)
		self.assertEqual(send.call_count, 3)

	def test_the_text_service_and_then_it_goes_on(self):
		self.send()
		email, text = self.get_pair()
		self.send_sms.side_effect = HTTPError(response=Mock(status_code=503))
		self.deliver(text)
		self.deliver(email)
		# Nobody can change the words of an urgent message, so it is no draft again.
		self.assertEqual(frappe.db.get_value(MESSAGE, text, "status"), "Sent")
		result = self.get_result(email)
		self.assertEqual((self.get_counts(result), result["can_send_again"]), ([3, 3, 0, 0, 0], True))

		self.send_sms.side_effect = None
		self.queue.reset_mock()
		self.call(self.director, send_again, email)
		self.queue.assert_called_once_with(text, True)
		self.call(self.director, send_again, email)
		self.queue.assert_called_once()
		self.deliver(text)
		result = self.get_result(email)
		self.assertEqual((self.get_counts(result), result["can_send_again"]), ([3, 3, 3, 3, 0], False))
		self.assertEqual(len(self.get_emailed()), 3)

	def test_a_job_that_died_is_found_after_minutes(self):
		self.send()
		pair = self.get_pair()
		self.queue.reset_mock()
		send_due_messages()
		self.queue.assert_not_called()
		stalled = add_to_date(now_datetime(), minutes=-delivery.URGENT_STALLED_AFTER - 1)
		frappe.db.set_value(MESSAGE, {"is_urgent": 1}, "modified", stalled, update_modified=False)
		send_due_messages()
		self.assertCountEqual(
			[call.args for call in self.queue.call_args_list], [(name, True) for name in pair]
		)


class TestStaff(UrgentTestCase):
	def test_the_staff_of_a_camp_week_and_nobody_else(self):
		micah = self.people[COUNSELOR]
		micah.reload().update({"primary_email": make_address()}).save()
		eli = make_person("Eli", 25)
		make_registration(self.week, eli, selection="Lifeguard", override_reason="Late")
		reach = self.call(self.director, get_staff_reach, self.week.name)
		self.assertEqual((reach["staff"], reach["ways"][EMAIL_CHANNEL]["count"]), (2, 1))
		self.assertEqual(
			reach["ways"][EMAIL_CHANNEL]["missed"], [{"name": "Eli Testfamily", "reason": "No email address"}]
		)

		key = make_key()
		words = (self.week.name, "Staff meeting", "At nine in the dining hall.", EMAIL_CHANNEL, key)
		name = self.call(self.director, message_staff, *words)
		self.assertEqual(self.call(self.director, message_staff, *words), name)
		self.queue.assert_called_once_with(name, False)
		message = frappe.get_doc(MESSAGE, name)
		self.assertEqual(
			(message.send_to, message.purpose, message.is_urgent), ("Staff of a Session", CAMP_UPDATES, 0)
		)
		self.call(self.director, deliver, name)
		self.assertEqual(self.get_emailed(), {micah.primary_email})

	def test_a_text_needs_a_yes(self):
		words = (self.week.name, "", "The meeting begins now.", TEXT_CHANNEL)
		with self.assertRaisesRegex(frappe.ValidationError, "Nobody gets this message"):
			self.call(self.director, message_staff, *words, make_key())
		micah = self.people[COUNSELOR]
		micah.reload().update({"primary_phone": "+1 555 010 2030"}).save()
		record(micah.name, SMS, CAMP_UPDATES, GIVEN, CAMP_APP)
		name = self.call(self.director, message_staff, *words, make_key())
		self.assertEqual(
			frappe.db.get_value(MESSAGE, name, "text_message"), "{{ camp_name }}: The meeting begins now."
		)

	def test_it_begins_with_the_first_camp_week_that_has_staff(self):
		empty = self.make_running_week("Canoe Trip", -4, 5)
		make_registration(self.week, make_person("Lena", 25), selection="Lifeguard", override_reason="Late")
		self.assertEqual(self.call(self.director, get_staff_reach)["session"], self.week.name)
		self.assertEqual(self.call(self.director, get_staff_reach, empty.name)["staff"], 0)

	def test_only_a_camp_week_that_runs(self):
		later = self.make_running_week("Canoe Trip", 20, 25)
		for method, args in ((get_staff_reach, ()), (message_staff, ("Hi", "Hi", EMAIL_CHANNEL, make_key()))):
			with self.subTest(method.__name__), self.assertRaisesRegex(frappe.PermissionError, "not running"):
				self.call(self.director, method, later.name, *args)


class TestTwoTapsAtOnce(RaceTestCase):
	def test_they_send_one_message(self):
		key = make_key()[:32]
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.delete, MESSAGE, {"send_key": ("like", f"{key}%")})
		reach = Reach([Recipient("Ruth", "ruth@example.com")], [], {})
		self.enterContext(patch("campit.urgent.check_duty"))
		self.enterContext(patch.object(CmpMessage, "get_reach", return_value=reach))
		self.enterContext(patch.object(delivery, "get_sending_problem", return_value=None))
		# The first message of a site also makes the counter of the numbers, which the taps would fight for.
		send_urgent("Fire", WORDS, f"{key}-before")
		frappe.db.commit()  # nosemgrep: frappe-manual-commit (the taps wait for the counter)

		tap = partial(send_urgent, "Fire", WORDS, key)
		names = run_at_once(tap, tap, tap)
		self.assertEqual(len(set(names)), 1, names)
		self.assertEqual(frappe.db.count(MESSAGE, {"send_key": ("in", (key, f"{key}-text"))}), 2)
