# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""References: a key opens the page for one answer, and only the Camp Managers read it."""

import json
from unittest.mock import patch

import frappe
from frappe.client import get as client_get
from frappe.client import get_list, set_value
from frappe.desk.form.linked_with import get as get_linked
from frappe.desk.form.load import getdoc
from frappe.utils import add_days, now_datetime, nowdate, set_request
from frappe.website.doctype.personal_data_download_request.personal_data_download_request import (
	get_user_data,
)

from campit import references
from campit.accounts import get_address
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.public_pages import CALLS_FROM_ONE_PLACE
from campit.references import answer_reference, ask_again, get_hash, send_reference_reminders
from campit.staff_applications import get_staff_page, withdraw_application
from campit.tests.logs import get_rows
from campit.tests.people import forget_user, make_person, make_user
from campit.tests.reads import REFUSED, answer, get_reads
from campit.tests.test_staff_applications import RESPONSE, ApplicationTestCase

ENDED = "This link has ended."
# What John Miller writes. No other text of a test has it.
SECRET = "He shouted at a Zebra"
ANSWERS = {"how_long": "Ten years", "any_reason": "Yes", "details": SECRET}


class ReferenceTestCase(ApplicationTestCase):
	def setUp(self):
		super().setUp()
		self.application = self.apply()
		self.reference = self.get_references(self.application)[0]
		self.address = self.addresses[0]
		[self.key] = self.get_keys(self.address)

	def answer(self, key: str | None = None, **answers) -> None:
		with self.set_user("Guest"):
			answer_reference(key or self.key, {**ANSWERS, **answers})

	def open_page(self, key: str | None = None) -> tuple[int, str]:
		return self.open_as_guest(f"camp/reference/{key or self.key}")

	def set_requested(self, days_ago: int) -> None:
		values = {"requested_on": add_days(now_datetime(), -days_ago)}
		frappe.db.set_value(RESPONSE, self.reference.name, values, update_modified=False)

	def get_answers(self) -> dict:
		self.reference.reload()
		return {row.question: row.answer for row in self.reference.answers}

	def refuse(self, words: str, method, *args, **kwargs) -> None:
		with self.assertRaisesRegex(frappe.ValidationError, words):
			method(*args, **kwargs)


class TestReferees(ApplicationTestCase):
	def test_each_referee_gets_one_email_with_both_names_and_nothing_else(self):
		application = self.apply(experience="Win a prize at evil.example")
		for address, name in zip(self.addresses, ("John Miller", "Mary Hill"), strict=True):
			[email] = get_queued(address)
			for part in ("html", "text"):
				self.assertIn(f"Hello {name}", email[part])
				self.assertIn("Micah Testfamily would like to serve", email[part])
				for typed in ("evil.example", "youth group", application.name, self.micah):
					self.assertNotIn(typed, email[part])
			self.assertNotIn("Micah", email["subject"])
		for reference in self.get_references(application):
			self.assertEqual((reference.status, reference.kind), ("Requested", "Reference"))
			self.assertEqual((reference.person, reference.subject), (None, None))
			self.assertEqual(reference.relationship, "He led our youth group")

	def test_a_referee_who_cannot_be_one_is_refused(self):
		wife = make_person("Anna", 21, primary_email=make_address())
		household = frappe.get_doc("Cmp Household", frappe.db.get_value("Cmp Person", self.person, "family"))
		household.append("members", {"member": wife.name, "household_role": "Adult"}).insert()
		own = frappe.db.get_value("User", self.micah, "email")
		first, second = self.addresses
		for addresses, words in (
			((first, own), "neither yourself"),
			((first, own.upper().replace("@", "+camp@")), "neither yourself"),
			((first, wife.primary_email), "neither yourself"),
			((first, first), "of their own"),
			((first, first.replace("@", "+two@")), "of their own"),
			((first, "john at example.com"), "Referee 2: Enter an email address"),
			((first,), "asks for 2 referees"),
			((first, second, make_address()), "asks for 2 referees"),
		):
			with self.subTest(addresses), self.assertRaisesRegex(frappe.ValidationError, words):
				self.apply(referees=self.get_referees(addresses))
		for change, words in (
			({"name": "Win at evil.example/prize"}, "Referee 2: Use only letters"),
			({"name": ""}, "Referee 2: Enter a name"),
			({"relationship": " "}, "Referee 2: write how"),
			({"relationship": "x" * 141}, "Referee 2: write less"),
		):
			referees = self.get_referees()
			referees[1].update(change)
			with self.subTest(change), self.assertRaisesRegex(frappe.ValidationError, words):
				self.apply(referees=referees)
		self.assertFalse(frappe.db.exists(RESPONSE, {"person": self.person}))
		self.assertEqual(get_queued(first), [])

	def test_an_address_that_wants_no_email_gets_none_and_the_office_sees_it(self):
		unsubscribe = {"doctype": "Email Unsubscribe", "email": self.addresses[0], "global_unsubscribe": 1}
		frappe.get_doc(unsubscribe).insert()
		first, second = self.get_references(self.apply())
		self.assertEqual(
			(get_queued(self.addresses[0]), first.requested_on, first.key_hash), ([], None, None)
		)
		self.assertTrue(second.requested_on and second.key_hash)
		self.assertRaisesRegex(
			frappe.ValidationError, "wants no email", self.call, self.office, ask_again, first.name
		)

	def test_the_form_asks_for_five_references_at_most_and_for_no_file(self):
		self.form.reload().references_needed = 6
		self.assertRaisesRegex(frappe.ValidationError, "at most", self.form.save)
		self.reference_form.reload().append("questions", {"label": "Letter", "question_type": "Attach"})
		self.assertRaisesRegex(frappe.ValidationError, "cannot add a file", self.reference_form.save)
		self.assertEqual(make_form(references_needed=3).references_needed, 0)


class TestAnswer(ReferenceTestCase):
	def test_a_referee_answers_once(self):
		self.answer()
		self.assertEqual(self.get_answers(), ANSWERS)
		self.assertEqual((self.reference.status, self.reference.email), ("New", self.address))
		before = self.reference.as_dict()
		self.answer(details="Something else")
		self.assertEqual(self.reference.reload().as_dict(), before)
		status, html = self.open_page()
		self.assertEqual(status, 200)
		self.assertIn("Thank you.", html)
		self.assertIn("We have your answer.", html)
		for words in ("Micah", "How long", SECRET, "<form"):
			self.assertNotIn(words, html)

	def test_the_page_shows_only_the_camp_the_applicant_and_the_questions(self):
		before = self.reference.as_dict()
		status, html = self.open_page()
		self.assertEqual(status, 200)
		for words in ("A reference for Micah Testfamily", "How long", "Any reason"):
			self.assertIn(words, html)
		for words in ("John Miller", self.address, "Two summers", "youth group", self.person, self.micah):
			self.assertNotIn(words, html)
		self.assertEqual(self.reference.reload().as_dict(), before)

		headers = frappe.local.response_headers
		self.assertEqual(headers["Cache-Control"], "no-store")
		self.assertEqual(headers["Referrer-Policy"], "no-referrer")
		self.assertIn("noindex", headers["X-Robots-Tag"])

	def test_each_key_that_has_ended_reads_the_same(self):
		def grow_old():
			self.set_requested(31)

		def replace():
			self.call(self.office, ask_again, self.reference.name)

		def withdraw():
			self.call(self.micah, withdraw_application, self.application.name)

		pages, refusals = set(), set()
		for end, key in (
			(grow_old, self.key),
			(replace, self.key),
			(withdraw, self.key),
			(lambda: None, "0" * 40),
			(lambda: None, "abc123"),
			(lambda: None, "ß" * 40),
		):
			with self.subTest(end.__name__, key=key):
				frappe.db.savepoint("campit_try")
				end()
				status, html = self.open_page(key)
				self.assertIn(ENDED, html)
				self.assertNotIn("Micah", html)
				pages.add((status, html))
				with self.assertRaises(frappe.PermissionError) as refusal:
					self.answer(key)
				refusals.add(str(refusal.exception))
				frappe.db.rollback(save_point="campit_try")
				self.assertEqual(self.get_answers(), {})
		self.assertEqual((len(pages), len(refusals)), (1, 1))

	def test_a_key_works_for_thirty_days(self):
		self.set_requested(29)
		self.answer()
		self.assertEqual(self.get_answers(), ANSWERS)

	def test_the_answers_are_checked_also_when_the_form_is_switched_off(self):
		self.reference_form.reload().update({"is_active": 0}).save()
		self.assertEqual(self.open_page()[0], 200)
		self.refuse("How long", self.answer, how_long="")
		self.refuse("not one of the choices", self.answer, any_reason="Maybe")
		self.refuse("write less", self.answer, details="x" * 10_001)
		self.assertEqual(self.get_answers(), {})
		self.answer()
		self.assertEqual(self.get_answers(), ANSWERS)

	def test_a_decision_of_the_camp_ends_no_key(self):
		self.move(self.application, "Hired")
		self.answer()
		self.assertEqual(self.get_answers(), ANSWERS)

	def test_too_many_calls_from_one_place_are_refused(self):
		for _number in range(CALLS_FROM_ONE_PLACE):
			self.assertIn(ENDED, self.open_page("0" * 40)[1])
		status, html = self.open_page()
		self.assertEqual(status, 429)
		self.assertNotIn("Micah", html)

		set_request(path="/", method="POST")
		for _number in range(CALLS_FROM_ONE_PLACE):
			self.assertRaises(frappe.PermissionError, self.answer, "0" * 40)
		self.assertRaises(frappe.RateLimitExceededError, self.answer)


class TestWhoReadsAnAnswer(ReferenceTestCase):
	def setUp(self):
		super().setUp()
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))

	def test_no_other_record_holds_an_answer_or_a_key(self):
		errors = get_rows("Error Log")
		saved = []
		save = frappe.model.document.Document.save_version

		def note(doc):
			saved.append((doc.doctype, doc.flags.ignore_version))
			save(doc)

		with (
			patch.object(frappe.model.document.Document, "save_version", note),
			patch("frappe.enqueue") as enqueue,
		):
			self.call(self.office, ask_again, self.reference.name)
			self.key = self.get_keys(self.address)[-1]
			self.answer()
		# Frappe asks for a Version row after each save, and the flag stops it. In a test there is none anyway.
		self.assertTrue(all(flag for doctype, flag in saved if doctype == RESPONSE), saved)
		self.assertFalse(frappe.db.exists("Version", {"docname": self.reference.name}))
		self.assertNotIn(SECRET, str(enqueue.call_args_list))
		self.assertNotIn(self.key, str(enqueue.call_args_list))
		self.assertEqual(get_rows("Error Log"), errors)
		self.assertNotIn(self.key, str(self.reference.reload().as_dict()))
		self.assertEqual(self.reference.key_hash, get_hash(self.key))

		names = [email["name"] for email in get_queued(self.address)]
		for name in names:
			email = frappe.get_doc("Email Queue", name)
			# Frappe takes out the text of such an email once it is sent.
			self.assertTrue(email.redact_message_after_send)
			self.assertNotIn(self.key, str(email.as_dict() | {"message": ""}))

	def test_an_error_says_nothing(self):
		"""The answers are in the request, and Frappe writes the request into its Error Log."""
		with patch("campit.references.tell_of_new_reference", side_effect=KeyError(SECRET)):
			with self.assertRaises(Exception) as error:
				self.answer()
		self.assertNotIn(SECRET, str(error.exception))
		self.assertTrue(error.exception.skip_error_log)
		place = 'File "apps/campit/campit/references.py", line 5, in answer_reference'
		log = {"doctype": "Error Log", "method": "Failed", "error": f"{place}\nKeyError: {SECRET}"}
		log = frappe.get_doc({**log, "metadata": json.dumps(ANSWERS)}).insert()
		self.assertIn(place, log.error)
		self.assertNotIn(SECRET, str(log.as_dict()))

	def test_the_applicant_finds_no_answer(self):
		self.answer()
		page = self.call(self.micah, get_staff_page)
		self.assertEqual(
			page["application"]["referees"],
			[{"name": "John Miller", "is_answered": True}, {"name": "Mary Hill", "is_answered": False}],
		)
		self.assertNotIn(SECRET, frappe.as_json(page))
		self.assertNotIn(self.reference.name, frappe.as_json(page))
		self.get_answers()
		for doctype, name, parent in (
			(RESPONSE, self.reference.name, None),
			("Cmp Answer", self.reference.answers[2].name, RESPONSE),
		):
			with self.subTest(doctype):
				for method, value in ((get_list, None), (client_get, name)):
					arguments = {"name": value} if value else {}
					with self.assertRaises(frappe.PermissionError):
						self.call(self.micah, method, doctype, parent=parent, **arguments)
		self.assertRaises(
			frappe.PermissionError, self.call, self.micah, getdoc, RESPONSE, self.reference.name
		)
		data = get_user_data(self.micah)
		self.assertIn(self.application.name, data)
		self.assertNotIn(SECRET, data)
		self.assertNotIn("John Miller", data)
		told = {"for_user": self.micah}
		self.assertFalse(frappe.db.exists("Notification Log", told))

	def test_only_a_camp_manager_reads_it(self):
		self.answer()
		doc = self.call(self.office, client_get, RESPONSE, self.reference.name)
		self.assertIn(SECRET, frappe.as_json(doc))

		admin = make_user("Camp Family")
		frappe.get_doc("User", admin).add_roles("System Manager")
		profiles = ("Camp Treasurer", "Camp Nurse", "Camp Counselor", "Camp Gate Volunteer")
		others = {profile: make_user(profile) for profile in profiles}
		others |= {"System Manager": admin, "the applicant": self.micah, "guest": "Guest"}
		for role, user in others.items():
			for way, read in get_reads(RESPONSE, self.reference.name, "email", self.person).items():
				with self.subTest(role, way=way), self.set_user(user):
					self.assertRaises(REFUSED, answer, read)

	def test_the_ways_that_are_refused_work_for_the_office(self):
		self.answer()
		reads = get_reads(RESPONSE, self.reference.name, "email", self.person)
		# It needs a web server.
		reads.pop("PDF")
		with self.set_user(self.office):
			for way, read in reads.items():
				with self.subTest(way):
					self.assertTrue(answer(read))

	def test_the_linked_records_of_a_person_do_not_tell_of_an_application(self):
		for profile in ("Camp Treasurer", "Camp Nurse", "Camp Office"):
			with self.subTest(profile), self.set_user(make_user(profile)):
				self.assertNotIn(RESPONSE, answer(lambda: get_linked("Cmp Person", self.person)))

	def test_the_office_hears_of_an_answer_without_a_name(self):
		self.answer()
		told = frappe.get_all("Notification Log", {"for_user": self.office}, ["title", "link"])
		self.assertIn("/desk/cmp-form-response?kind=Reference&status=New", [row.link for row in told])
		for name in ("Micah", "John", SECRET):
			self.assertNotIn(name, str(told))


class TestStoredReference(ReferenceTestCase):
	def test_the_office_changes_nothing_of_a_request(self):
		changes = {
			"email": "else@example.com",
			"requested_on": "2020-01-01 10:00:00",
			"reminded_on": nowdate(),
			"answers": [{"question": "how_long", "answer": "A day"}],
			"status": "New",
			"relationship": "Brother",
			"application": None,
		}
		before = self.reference.as_dict()
		for field, value in changes.items():
			with self.subTest(field), self.assertRaises(frappe.CannotChangeConstantError):
				self.call(self.office, set_value, RESPONSE, self.reference.name, {field: value})
		self.assertEqual(self.reference.reload().as_dict(), before)
		# Frappe drops a value of a higher permission level without a word.
		self.call(self.office, set_value, RESPONSE, self.reference.name, {"key_hash": "0"})
		self.assertEqual(self.reference.reload().key_hash, before.key_hash)

	def test_an_answer_never_changes_and_the_office_marks_it(self):
		self.answer()
		for field, value in (("answers", []), ("status", "Requested"), ("email", "else@example.com")):
			with self.subTest(field), self.assertRaises(frappe.CannotChangeConstantError):
				self.call(self.office, set_value, RESPONSE, self.reference.name, {field: value})
		self.call(self.office, set_value, RESPONSE, self.reference.name, "status", "Processed")
		self.assertEqual(self.get_answers(), ANSWERS)

	def test_a_reference_that_the_office_types_proves_nothing(self):
		values = {"doctype": RESPONSE, "question_set": self.reference_form.name, "status": "Requested"}
		values |= {"application": self.application.name, "key_hash": get_hash("0" * 40)}
		self.assertRaises(
			frappe.ValidationError, self.call, self.office, lambda: frappe.get_doc(values).insert()
		)
		values["answers"] = [{"question": name, "answer": answer} for name, answer in ANSWERS.items()]
		typed = self.call(self.office, lambda: frappe.get_doc(values).insert())
		self.assertEqual((typed.status, typed.application, typed.key_hash), ("New", None, None))


class TestAskAgain(ReferenceTestCase):
	def ask(self, email: str | None = None) -> None:
		self.call(self.office, ask_again, self.reference.name, email)

	def test_a_new_key_ends_the_old_one(self):
		self.ask()
		old, new = self.get_keys(self.address)
		self.assertRaises(frappe.PermissionError, self.answer, old)
		self.answer(new)
		self.assertEqual(self.get_answers(), ANSWERS)
		self.refuse("answered already", self.ask)

	def test_the_office_corrects_the_address(self):
		address = make_address()
		self.ask(address.upper())
		self.assertEqual(self.reference.reload().email, address)
		self.assertEqual(len(self.get_keys(self.address)), 1)
		self.assertRaises(frappe.PermissionError, self.answer)
		self.answer(self.get_keys(address)[0])
		[comment] = frappe.get_all(
			"Comment", {"reference_name": self.reference.name, "comment_type": "Info"}, pluck="content"
		)
		self.assertIn(address, comment)

	def test_the_office_cannot_ask_the_applicant_or_one_referee_twice(self):
		self.refuse("neither yourself", self.ask, frappe.db.get_value("User", self.micah, "email"))
		self.refuse("of their own", self.ask, self.addresses[1])
		self.refuse("Enter an email address", self.ask, "john")

	def test_only_a_camp_manager_asks_again_and_not_after_withdrawn(self):
		for user in (self.micah, make_user("Camp Nurse"), make_user("Camp Treasurer")):
			with self.subTest(user):
				self.assertRaises(frappe.PermissionError, self.call, user, ask_again, self.reference.name)
		self.refuse("answered already", self.call, self.office, ask_again, self.application.name)
		self.call(self.micah, withdraw_application, self.application.name)
		self.refuse("has withdrawn", self.ask)
		self.assertEqual(len(self.get_keys(self.address)), 1)


class TestReminders(ReferenceTestCase):
	def setUp(self):
		super().setUp()
		# The job commits after each reference.
		self.enterContext(patch("campit.references.store"))

	def remind(self) -> int:
		"""Run the daily job. Returns how many emails the referee has."""
		send_reference_reminders()
		return len(self.get_keys(self.address))

	def test_a_referee_hears_once_more_after_a_week(self):
		self.set_requested(6)
		self.assertEqual(self.remind(), 1)
		self.set_requested(7)
		self.assertEqual(self.remind(), 2)
		self.assertEqual(self.remind(), 2)
		self.set_requested(20)
		self.assertEqual(self.remind(), 2)
		self.assertEqual(str(self.reference.reload().reminded_on), nowdate())
		old, new = self.get_keys(self.address)
		self.assertRaises(frappe.PermissionError, self.answer, old)
		self.answer(new)

	def test_a_job_that_missed_some_weeks_still_asks(self):
		self.set_requested(40)
		self.assertEqual(self.remind(), 2)

	def test_a_referee_whose_data_is_deleted_is_not_asked_any_more(self):
		"""Their name and address are gone, so an email would reach nobody."""
		referee = make_user("Camp Family")
		frappe.db.set_value(RESPONSE, self.reference.name, "email", get_address(referee))
		self.set_requested(9)
		forget_user(referee)
		send_reference_reminders()
		self.reference.reload()
		self.assertEqual(get_queued(self.reference.email), [])
		# The office reads that they got no email, and can ask someone else.
		self.assertEqual((self.reference.requested_on, self.reference.reminded_on), (None, None))
		self.assertRaises(frappe.PermissionError, self.answer)

	def test_nobody_is_asked_for_nothing(self):
		self.set_requested(8)
		for stage in ("Hired", "Not Hired", "Withdrawn"):
			frappe.db.set_value(RESPONSE, self.application.name, "stage", stage)
			with self.subTest(stage):
				self.assertEqual(self.remind(), 1)
		frappe.db.set_value(RESPONSE, self.application.name, "stage", "Interview")
		frappe.db.set_single_value("Cmp Settings", "enable_staff_hiring", 0)
		frappe.clear_document_cache("Cmp Settings", "Cmp Settings")
		self.assertEqual(self.remind(), 1)
		frappe.db.set_single_value("Cmp Settings", "enable_staff_hiring", 1)
		frappe.clear_document_cache("Cmp Settings", "Cmp Settings")
		self.assertEqual(self.remind(), 2)

	def test_one_that_fails_does_not_stop_the_others(self):
		self.set_requested(8)
		other = self.get_references(self.application)[1]
		frappe.db.set_value(RESPONSE, other.name, "requested_on", self.reference.reload().requested_on)
		remind = references.remind

		def fail_once(name):
			if name == self.reference.name:
				raise KeyError(SECRET)
			remind(name)

		with patch("campit.references.remind", fail_once), patch("frappe.db.rollback"):
			self.assertEqual(self.remind(), 1)
		self.assertEqual(len(self.get_keys(self.addresses[1])), 2)
