# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Which forms a registration needs, and when they are done."""

import frappe
from frappe.utils import add_days, add_years, getdate, nowdate

from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.required_forms import (
	add_response,
	get_form_state,
	get_listed,
	get_needed_forms,
	mark_for_correction,
	receive_on_paper,
)
from campit.cmp_camp.test_questions import make_form
from campit.tests.people import make_user
from campit.tests.test_home import HomeTestCase


class FormTestCase(HomeTestCase):
	"""No other form on the site is in use, and Ben needs a waiver for Junior Week."""

	def setUp(self):
		super().setUp()
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		frappe.db.set_single_value("Cmp Settings", "season_start_month", "September")
		self.waiver = make_waiver(title="Release Waiver")

	def get_titles(self, registration) -> list[str]:
		return [form.title for form in get_needed_forms(registration)]

	def get_state(self, registration=None, form=None) -> str:
		return get_form_state(form or self.waiver, registration or self.registration).state

	def register_for(self, start: str, person: str | None = None, **values):
		"""A registration of Ben for a camp week from *start*."""
		session = make_open_session(start_date=start, end_date=add_days(start, 5), **values)
		return self.register(person or self.ben, session)


class TestNeededForms(FormTestCase):
	def test_a_form_that_does_not_fit_is_not_needed(self):
		other = make_open_session(start_date=add_days(nowdate(), 90), end_date=None)
		make_form(title="Travel", needed_for="Every Camper", session_type="Retreat")
		make_form(title="Junior Week Only", needed_for="Every Camper", event=self.session.name)
		make_form(title="For Weekends", needed_for="Every Camper", session_type="Weekend")
		make_form(title="For Another Week", needed_for="Every Camper", event=other.name)
		make_form(title="For Staff", needed_for="Every Staff Member")
		make_form(title="Shirts")
		make_form(title="Old", needed_for="Every Camper", is_active=0)
		self.assertEqual(self.get_titles(self.registration), ["Junior Week Only", "Release Waiver", "Travel"])

	def test_only_a_confirmed_registration_needs_a_form_and_only_until_camp_is_over(self):
		self.assertEqual(self.get_titles(self.registration), ["Release Waiver"])
		for status in ("Pending", "Waitlisted", "Cancelled"):
			with self.subTest(status):
				self.registration.status = status
				self.assertEqual(self.get_titles(self.registration), [])
		self.registration.status = "Confirmed"
		self.session.reload().update(
			{"start_date": add_days(nowdate(), -6), "end_date": add_days(nowdate(), -1)}
		)
		self.session.save()
		self.assertEqual(self.get_titles(self.registration), [])

	def test_staff_need_the_forms_of_staff_and_an_adult_camper_those_of_campers(self):
		make_form(title="Code of Conduct", needed_for="Every Staff Member")
		session = make_open_session(
			session_type="Family Camp",
			selections=[{"selection": "Adult"}, {"selection": "Cook", "is_staff": 1}],
			start_date=add_days(nowdate(), 90),
			end_date=None,
		)
		cook = self.register(self.paul, session, selection="Cook", override_reason="We know him.")
		self.assertEqual(self.get_titles(cook), ["Code of Conduct"])
		self.assertEqual(self.get_titles(self.register(self.anna, session)), ["Release Waiver"])


class TestState(FormTestCase):
	def test_an_annual_waiver_counts_for_the_season_of_the_camp_week(self):
		"""It is signed long before: the day of the signature decides nothing."""
		june, october = self.register_for("2040-06-05"), self.register_for("2040-10-02")
		august = self.register_for("2039-08-16")
		response = frappe.get_doc("Cmp Form Response", add_response(self.waiver, june))
		self.assertEqual(str(response.valid_until), "2040-08-31")
		self.assertEqual(self.get_state(june), "Done")
		self.assertEqual(self.get_state(august), "Done")
		self.assertEqual(self.get_state(october), "Expired")

		add_response(self.waiver, october)
		self.assertEqual(self.get_state(june), "Done")
		# The newest response decides, also when an older one lasts longer.
		add_response(self.waiver, august)
		self.assertEqual(self.get_state(june), "Expired")

	def test_a_form_for_each_camp_week_counts_only_there(self):
		form = make_waiver(valid_for="Per Session")
		later = self.register_for(add_days(nowdate(), 90))
		add_response(form, self.registration)
		self.assertEqual(self.get_state(form=form), "Done")
		self.assertEqual(self.get_state(later, form), "Missing")

	def test_a_form_that_is_signed_once_lasts(self):
		form = make_waiver(valid_for="Once")
		add_response(form, self.registration)
		self.assertEqual(self.get_state(self.register_for("2040-06-04"), form), "Done")

	def test_a_form_that_becomes_annual_counts_for_the_season_of_its_camp_week(self):
		form = make_waiver(valid_for="Once")
		june, october = self.register_for("2040-06-05"), self.register_for("2040-10-02")
		response = add_response(form, june)
		self.assertEqual(self.get_state(october, form), "Done")
		form.reload().update({"valid_for": "Annual"}).save()
		self.assertEqual(self.get_state(june, form), "Done")
		state = get_form_state(form, october)
		self.assertEqual((state.state, str(state.valid_until)), ("Expired", "2040-08-31"))
		self.assertIsNone(frappe.db.get_value("Cmp Form Response", response, "valid_until"))

	def test_a_response_of_the_office_counts_only_when_it_came_on_paper(self):
		values = {"doctype": "Cmp Form Response", "question_set": self.waiver.name, "subject": self.ben}
		frappe.get_doc(
			{**values, "registration": self.registration.name, "event": self.session.name}
		).insert()
		self.assertEqual(self.get_state(), "Missing")

		office = make_user("Camp Office")
		name = self.call(office, receive_on_paper, self.waiver.name, self.registration.name, nowdate())
		self.assertEqual(self.get_state(), "Done")
		paper = frappe.get_doc("Cmp Form Response", name)
		self.assertEqual(
			(paper.received_on_paper, paper.received_by, paper.signer_name, paper.person, paper.full_name),
			(1, office, None, None, "Ben Testfamily"),
		)

	def test_paper_is_refused_where_nothing_is_missing(self):
		staff_form = make_form(title="Code of Conduct", needed_for="Every Staff Member")
		arguments = (self.waiver.name, self.registration.name)
		for form, day, words in (
			(staff_form.name, nowdate(), "does not need"),
			(self.waiver.name, add_days(nowdate(), 1), "in the future"),
		):
			with self.subTest(words), self.assertRaisesRegex(frappe.ValidationError, words):
				receive_on_paper(form, self.registration.name, day)
		receive_on_paper(*arguments, nowdate())
		with self.assertRaisesRegex(frappe.ValidationError, "done this form already"):
			receive_on_paper(*arguments, nowdate())

	def test_a_paper_of_an_earlier_year_is_refused(self):
		"""Someone picks the wrong year. One from August may count for a camp week in June."""
		old, once = "2019-05-01", make_waiver(valid_for="Once")
		year_before = add_years(getdate(self.session.start_date), -1)
		for day in (old, str(add_days(year_before, -1))):
			with self.subTest(day), self.assertRaisesRegex(frappe.ValidationError, "more than a year before"):
				receive_on_paper(self.waiver.name, self.registration.name, day)
		name = receive_on_paper(self.waiver.name, self.registration.name, str(year_before))
		paper = frappe.get_doc("Cmp Form Response", name)
		for day, words in ((old, "more than a year"), (add_days(nowdate(), 1), "in the future")):
			with self.subTest(day), self.assertRaisesRegex(frappe.ValidationError, words):
				paper.reload().update({"received_on": day}).save()
		receive_on_paper(once.name, self.registration.name, old)
		self.assertEqual(self.get_state(form=once), "Done")
		receive_on_paper(self.waiver.name, self.register_for("2040-06-05").name, nowdate())

	def test_a_scan_is_a_private_file_that_the_office_uploaded(self):
		"""An address that somebody types could be that of a file about another child."""
		office = make_user("Camp Office")
		file = {"doctype": "File", "file_name": "scan.txt", "content": "Ann", "is_private": 1}
		file = frappe.get_doc(file).insert()
		self.assertRaisesRegex(
			frappe.ValidationError,
			"add the scan again",
			self.call,
			office,
			receive_on_paper,
			self.waiver.name,
			self.registration.name,
			nowdate(),
			file.file_url,
		)
		self.assertEqual(self.get_state(), "Missing")

	def test_a_paper_form_with_questions_has_no_answers(self):
		form = make_form([{"label": "Shirt", "is_required": 1}], needed_for="Every Camper")
		receive_on_paper(form.name, self.registration.name, nowdate())
		self.assertEqual(self.get_state(form=form), "Done")

	def test_the_office_asks_for_a_correction_of_the_newest_response(self):
		first = add_response(self.waiver, self.registration)
		mark_for_correction(first, "Please type your full name.")
		state = get_form_state(self.waiver, self.registration)
		self.assertEqual((state.state, state.note), ("Needs Correction", "Please type your full name."))

		second = add_response(self.waiver, self.registration)
		self.assertEqual(self.get_state(), "Done")
		with self.assertRaisesRegex(frappe.ValidationError, "a newer one"):
			mark_for_correction(first, "Again.")
		self.assertRaises(frappe.ValidationError, mark_for_correction, second, " ")

	def test_only_the_office_takes_paper_and_asks_for_corrections(self):
		response = add_response(self.waiver, self.registration)
		for user in (self.parent, make_user("Camp Nurse"), make_user("Camp Treasurer")):
			with self.subTest(user):
				self.assertRaises(
					frappe.PermissionError,
					self.call,
					user,
					receive_on_paper,
					self.waiver.name,
					self.registration.name,
					nowdate(),
				)
				self.assertRaises(
					frappe.PermissionError, self.call, user, mark_for_correction, response, "No."
				)


class TestList(FormTestCase):
	def get_listed(self, form, *registrations) -> list[tuple[str, str]]:
		return [(row.name, state.state) for row, state in get_listed(form, list(registrations))]

	def test_a_form_stands_once_for_a_person_with_the_last_camp_week_that_misses_it(self):
		first, last = self.registration, self.register_for(add_days(nowdate(), 400))
		self.assertEqual(self.get_listed(self.waiver, first, last), [(last.name, "Missing")])
		add_response(self.waiver, first)
		self.assertEqual(self.get_listed(self.waiver, first, last), [(last.name, "Expired")])
		add_response(self.waiver, last)
		self.assertEqual(self.get_listed(self.waiver, first, last), [(last.name, "Done")])

	def test_a_form_for_each_camp_week_stands_there_for_each(self):
		form = make_waiver(valid_for="Per Session")
		first, last = self.registration, self.register_for(add_days(nowdate(), 90))
		add_response(form, first)
		self.assertEqual(self.get_listed(form, first, last), [(first.name, "Done"), (last.name, "Missing")])
