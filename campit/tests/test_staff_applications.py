# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Applying to serve at camp: who can, how often, and what the applicant reads afterwards."""

import re

import frappe
from frappe.utils import add_days, add_years, nowdate, set_request

from campit.accounts import get_address
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_camp.email_templates import insert_starter_templates
from campit.cmp_camp.household import get_person
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.family import save_person
from campit.photos import CAMP
from campit.staff_applications import (
	get_application_form,
	get_staff_page,
	has_staff_page,
	send_application,
	withdraw_application,
)
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_photos import get_picture
from campit.tests.test_public_pages import PageTestCase
from campit.tests.test_sample_data import make_email_account
from campit.uploads import save_upload
from campit.www import camp_app

RESPONSE = "Cmp Form Response"
QUESTIONS = [
	{"label": "Experience", "question_type": "Small Text", "is_required": 1},
	{"label": "Weeks", "question_type": "Data"},
]
REFERENCE_QUESTIONS = [
	{"label": "How long", "question_type": "Data", "is_required": 1},
	{"label": "Any reason", "question_type": "Select", "options": "No\nYes", "is_required": 1},
	{"label": "Details", "question_type": "Small Text"},
]
LINK = re.compile(r"/camp/reference/([0-9a-f]{40})")


class ApplicationTestCase(PageTestCase):
	"""Micah is 22 years old, has an account, and the camp asks him for two referees."""

	def setUp(self):
		super().setUp()
		self.enterContext(self.change_settings("Cmp Settings", enable_staff_hiring=1))
		make_email_account()
		insert_starter_templates()
		for what in ("applications_wait", "references_wait"):
			frappe.cache.delete(frappe.cache.make_key(f"campit_{what}:office"))
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		self.form = make_form(QUESTIONS, title="Serve", kind="Application", references_needed=2)
		self.reference_form = make_form(REFERENCE_QUESTIONS, title="Reference", kind="Reference")
		self.office = make_user("Camp Office")
		self.micah = self.make_applicant()
		self.person = get_person(self.micah)
		self.addresses = (make_address(), make_address())

	def make_applicant(self, first_name: str = "Micah", age: int | None = 22, role: str = "Adult") -> str:
		user = make_user("Camp Family")
		person = make_person(first_name, age, user=user, primary_email=get_address(user))
		make_household("Testfamily", {person.name: role})
		return user

	def call(self, user: str, method, *args, **kwargs):
		with self.set_user(user):
			return method(*args, **kwargs)

	def get_referees(self, addresses: tuple | None = None) -> list[dict]:
		names = ("John Miller", "Mary Hill", "Peter Stone")
		return [
			{"name": name, "email": address, "relationship": "He led our youth group"}
			for name, address in zip(names, addresses or self.addresses, strict=False)
		]

	def apply(self, user: str | None = None, referees: list | None = None, key: str | None = None, **answers):
		"""The application of *user*, as it is stored."""
		answers = {"experience": "Two summers", **answers}
		referees = self.get_referees() if referees is None else referees
		key = key or frappe.generate_hash(length=20)
		name = self.call(user or self.micah, send_application, answers, referees, key)
		return frappe.get_doc(RESPONSE, name)

	def move(self, application, stage: str) -> None:
		"""What a Camp Manager does on the page of *application*."""
		doc = frappe.get_doc(RESPONSE, application.name)
		doc.stage = stage
		self.call(self.office, doc.save)
		application.reload()

	def backdate(self, application, days: int) -> None:
		values = {"creation": add_days(application.creation, -days)}
		frappe.db.set_value(RESPONSE, application.name, values, update_modified=False)

	def get_references(self, application) -> list:
		names = frappe.get_all(
			RESPONSE, {"application": application.name}, pluck="name", order_by="creation, name"
		)
		return [frappe.get_doc(RESPONSE, name) for name in names]

	def get_keys(self, address: str) -> list[str]:
		"""The keys in the emails to a referee, the oldest first."""
		return [LINK.search(email["html"])[1] for email in get_queued(address)]


class TestApplying(ApplicationTestCase):
	def test_an_application_is_kept_with_its_proof(self):
		application = self.apply(weeks="All summer")
		self.assertEqual(
			(application.kind, application.status, application.stage, application.full_name),
			("Application", "New", "Applied", "Micah Testfamily"),
		)
		self.assertEqual((application.person, application.subject), (self.person, None))
		self.assertEqual(application.email, get_address(self.micah))
		answers = {row.question: row.answer for row in application.answers}
		self.assertEqual(answers, {"experience": "Two summers", "weeks": "All summer"})
		told = frappe.get_all("Notification Log", {"for_user": self.office}, ["subject", "title", "link"])
		self.assertEqual([row.link for row in told], ["/desk/cmp-form-response?kind=Application&status=New"])
		self.assertNotIn("Micah", str(told))

	def test_the_camp_takes_none_without_the_switch_and_the_forms(self):
		reference = {"is_active": 0}
		for doctype, name, values in (
			("Cmp Settings", "Cmp Settings", {"enable_staff_hiring": 0}),
			("Cmp Question Set", self.form.name, {"is_active": 0}),
			("Cmp Question Set", self.reference_form.name, reference),
		):
			with self.subTest(values, name=name):
				frappe.db.savepoint("campit_try")
				doc = frappe.get_doc(doctype, name)
				doc.update(values).save()
				asked = self.call(self.micah, get_application_form)
				self.assertEqual((asked["form"], asked["can_apply"]), (None, False))
				self.assertEqual(asked["why_not"], "The camp takes no applications right now.")
				self.assertRaisesRegex(frappe.ValidationError, "takes no applications", self.apply)
				status, html = self.open_as_guest("camp/apply")
				self.assertEqual(status, 200)
				self.assertIn("The camp takes no applications right now.", html)
				self.assertNotIn("/camp/serve/apply", html)
				frappe.db.rollback(save_point="campit_try")
				frappe.clear_document_cache(doctype, name)

		# A camp that asks for no reference needs no form for one.
		self.form.reload().update({"references_needed": 0}).save()
		self.reference_form.reload().update(reference).save()
		self.assertTrue(self.call(self.micah, get_application_form)["can_apply"])
		self.assertEqual(self.apply(referees=[]).stage, "Applied")

	def test_the_oldest_form_in_use_counts(self):
		make_form(QUESTIONS, title="Serve in Winter", kind="Application")
		self.assertEqual(self.call(self.micah, get_application_form)["form"]["name"], self.form.name)

	def test_a_guest_reads_about_it_and_goes_through_the_sign_in(self):
		self.form.reload().update({"description": "Come <b>and</b> serve."}).save()
		status, html = self.open_as_guest("camp/apply")
		self.assertEqual(status, 200)
		self.assertIn("Serve</h1>", html)
		self.assertNotIn("<b>and", html)
		self.assertIn('href="/camp/serve/apply"', html)
		self.assertNotIn("Experience", html)
		with self.set_user("Guest"), self.assertRaises(frappe.Redirect):
			set_request(path="/camp/serve/apply")
			camp_app.get_context(frappe._dict())
		self.assertEqual(frappe.local.flags.redirect_location, "/camp/sign-in?redirect-to=/camp/serve/apply")

	def test_a_new_account_adds_the_birth_date_first(self):
		anna = self.make_applicant("Anna", age=None)
		asked = self.call(anna, get_application_form)
		self.assertTrue(asked["needs_birth_date"] and asked["can_apply"])
		self.assertRaisesRegex(frappe.ValidationError, "birth date", self.apply, anna)
		with self.assertRaisesRegex(frappe.ValidationError, "is a child"):
			self.call(anna, save_person, asked["person"], birth_date=add_years(nowdate(), -15))
		self.call(anna, save_person, asked["person"], birth_date=add_years(nowdate(), -30))
		self.assertFalse(self.call(anna, get_application_form)["needs_birth_date"])
		self.assertEqual(self.apply(anna).stage, "Applied")

	def test_nobody_under_the_adult_age_applies(self):
		"""Whatever the household calls them. A child of 20 who lives with the parents can."""
		for role in ("Child", "Adult"):
			young = self.make_applicant("Ben", age=17, role=role)
			with self.subTest(role):
				asked = self.call(young, get_application_form)
				self.assertEqual((asked["can_apply"], asked["why_not"]), (False, "Please call the camp."))
				self.assertRaisesRegex(frappe.ValidationError, "Please call the camp", self.apply, young)
		self.assertEqual(self.apply(self.make_applicant("Tim", age=20, role="Child")).stage, "Applied")

	def test_a_file_belongs_to_the_camp_once_it_is_sent(self):
		"""The applicant opens it no more, but can send it again with another application."""
		self.form.reload().append("questions", {"label": "Card", "question_type": "Attach"})
		self.form.save()
		with self.set_user(self.micah):
			address = save_upload(get_picture(), "card.jpg").file_url
		for _time in range(2):
			application = self.apply(
				card=address, referees=self.get_referees((make_address(), make_address()))
			)
			[file] = frappe.get_all("File", {"attached_to_name": application.name}, pluck="name")
			file = frappe.get_doc("File", file)
			self.assertEqual((file.owner, file.file_url), (CAMP, address))
			for user, may_open in ((self.micah, False), (self.office, True)):
				with self.set_user(user):
					self.assertEqual(file.is_downloadable(), may_open)
			self.call(self.micah, withdraw_application, application.name)
		stranger = self.make_applicant("Peter")
		self.assertRaises(frappe.ValidationError, self.apply, stranger, card=address)

	def test_someone_without_a_person_is_told_to_call(self):
		stranger = make_user("Camp Family")
		for method in (get_application_form, get_staff_page):
			self.assertRaises(frappe.PermissionError, self.call, stranger, method)
		self.assertRaises(frappe.PermissionError, self.apply, stranger)

	def test_the_answers_are_checked(self):
		for answers in ({"experience": ""}, {"other": "Yes"}):
			with self.subTest(answers), self.assertRaises(frappe.ValidationError):
				self.apply(**answers)
		self.assertFalse(frappe.db.exists(RESPONSE, {"person": self.person}))
		self.assertRaises(frappe.ValidationError, self.apply, key="short")

	def test_a_name_that_no_email_can_hold_is_refused_before_anything_is_stored(self):
		frappe.get_doc("Cmp Person", self.person).update({"last_name": "at evil.example/win"}).save()
		self.assertRaisesRegex(frappe.ValidationError, "Your own name", self.apply)
		self.assertFalse(frappe.db.exists(RESPONSE, {"person": self.person}))

	def test_the_birth_date_stays_what_it_was_when_the_camp_got_the_application(self):
		self.call(self.micah, save_person, self.person, birth_date=add_years(nowdate(), -23))
		self.apply()
		self.assertRaisesRegex(
			frappe.ValidationError,
			"please call the camp",
			self.call,
			self.micah,
			save_person,
			self.person,
			birth_date=add_years(nowdate(), -24),
		)


class TestHowOften(ApplicationTestCase):
	def withdraw(self, application, user: str | None = None) -> None:
		self.call(user or self.micah, withdraw_application, application.name)
		application.reload()

	def test_a_second_tap_finds_the_first(self):
		key = frappe.generate_hash(length=20)
		first, second = self.apply(key=key), self.apply(key=key)
		self.assertEqual(first.name, second.name)
		self.assertEqual(len(get_queued(self.addresses[0])), 1)

	def test_there_is_one_application_in_a_season(self):
		first = self.apply()
		self.assertRaisesRegex(frappe.ValidationError, "already", self.apply)
		self.backdate(first, 366)
		self.assertNotEqual(self.apply().name, first.name)

	def test_the_fourth_in_a_season_is_refused(self):
		"""Each one writes to people whom only the applicant names."""
		for _number in range(3):
			self.withdraw(self.apply())
		self.assertRaisesRegex(frappe.ValidationError, "several times", self.apply)
		self.assertEqual(len(get_queued(self.addresses[0])), 3)
		self.assertFalse(self.call(self.micah, get_staff_page)["can_apply"])

	def test_the_applicant_takes_it_back_while_the_camp_has_not_decided(self):
		for stage in ("Applied", "Interview", "Offered"):
			user = self.make_applicant("Tim")
			application = self.apply(user)
			if stage != "Applied":
				self.move(application, stage)
			with self.subTest(stage):
				self.withdraw(application, user)
				self.assertEqual(application.stage, "Withdrawn")
				# A second tap.
				self.withdraw(application, user)

	def test_someone_not_hired_cannot_apply_again(self):
		application = self.apply()
		for stage in ("Hired", "Not Hired"):
			self.move(application, stage)
			with self.subTest(stage):
				self.assertRaisesRegex(frappe.ValidationError, "has decided", self.withdraw, application)
				self.assertRaisesRegex(frappe.ValidationError, "already", self.apply)
				self.assertEqual(application.reload().stage, stage)

	def test_nobody_takes_back_the_application_of_someone_else(self):
		"""One that does not exist gets the same words."""
		application = self.apply()
		other = self.make_applicant("Tim")
		messages = []
		for name in (application.name, "CFRM-99999"):
			with self.assertRaises(frappe.PermissionError) as refusal:
				self.call(other, withdraw_application, name)
			messages.append(str(refusal.exception))
		self.assertEqual(len(set(messages)), 1)
		self.assertEqual(application.reload().stage, "Applied")


class TestStaffPage(ApplicationTestCase):
	def test_the_applicant_reads_the_stage_in_plain_words(self):
		self.assertIsNone(self.call(self.micah, get_staff_page)["application"])
		self.assertTrue(self.call(self.micah, get_staff_page)["can_apply"])
		application = self.apply()
		for stage, words, can_withdraw in (
			("Applied", "We have your application", True),
			("Interview", "We would like to talk with you", True),
			("Offered", "We offer you a place. Please call the camp to accept it.", True),
			("Hired", "You are on the staff", False),
			(
				"Not Hired",
				"This application is closed. If you have a question, please call the camp.",
				False,
			),
		):
			if stage != application.stage:
				self.move(application, stage)
			page = self.call(self.micah, get_staff_page)
			with self.subTest(stage):
				self.assertEqual(page["application"]["text"], words)
				self.assertEqual(page["application"]["can_withdraw"], can_withdraw)
				self.assertEqual((page["weeks"], page["items"]), ([], []))
				self.assertFalse(page["can_apply"])

	def get_shown(self) -> tuple[bool, bool]:
		"""Whether the web app shows Micah the tab Staff, and the way to an application."""
		set_request(path="/camp")
		context = frappe._dict()
		self.call(self.micah, camp_app.get_context, context)
		boot = context.boot["campit"]
		return boot["has_staff_page"], boot["takes_applications"]

	def test_the_tab_shows_while_there_is_something_to_see(self):
		self.assertFalse(has_staff_page(self.office))
		self.assertEqual(self.get_shown(), (False, True))
		application = self.apply()
		self.assertEqual(self.get_shown(), (True, True))
		# Also when the camp takes no more applications.
		self.enterContext(self.change_settings("Cmp Settings", enable_staff_hiring=0))
		self.assertEqual(self.get_shown(), (True, False))
		self.call(self.micah, withdraw_application, application.name)
		self.assertEqual(self.get_shown(), (False, False))

	def test_the_tab_shows_to_staff_of_a_camp_week_without_an_application(self):
		session = make_open_session(
			session_type="Family Camp",
			selections=[{"selection": "Adult"}, {"selection": "Cook", "is_staff": 1}],
		)
		person = frappe.get_doc("Cmp Person", self.person)
		make_registration(session, person, selection="Cook", override_reason="We know him.")
		self.assertTrue(has_staff_page(self.micah))
		past = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -3)}
		frappe.db.set_value("Cmp Session", session.name, past)
		self.assertFalse(has_staff_page(self.micah))


class TestSettings(ApplicationTestCase):
	def test_a_save_with_the_switch_on_names_the_form_that_is_not_in_use(self):
		settings = frappe.get_doc("Cmp Settings")
		self.reference_form.reload().update({"is_active": 0}).save()
		for switch, is_named in ((1, True), (0, False)):
			frappe.clear_messages()
			settings.enable_staff_hiring = switch
			settings.save()
			said = str(frappe.get_message_log())
			with self.subTest(switch):
				self.assertEqual(self.reference_form.name in said, is_named)
				self.assertNotIn(self.form.name, said)
		frappe.db.delete("Cmp Question Set", {"kind": "Reference"})
		settings.enable_staff_hiring = 1
		settings.save()
		self.assertIn("a new form of the kind Reference", str(frappe.get_message_log()))
