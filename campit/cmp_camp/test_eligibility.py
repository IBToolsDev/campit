# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may register: ages, grades, gender, adults, double booking and the time in which registration is open."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, getdate, now_datetime, nowdate

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.eligibility import (
	can_fit,
	get_camper,
	get_fitting_selections,
	get_refusal,
	is_open_for_sign_up,
)
from campit.tests.people import make_household, make_person

STAFF_TOO = [{"selection": "Camper"}, {"selection": "Counselor", "is_staff": 1}]


class TestEligibility(IntegrationTestCase):
	def assert_refused(self, person, session, words: str):
		self.assertIn(words, get_refusal(person.name, session.name) or "")

	def test_grade_goes_by_the_school_year_after_the_summer(self):
		"""In spring Anna is in Grade 5, and in autumn in Grade 6."""
		year = getdate().year + 1
		anna = make_person("Anna", graduation_year=year + 7)
		with self.change_settings("Cmp Settings", school_year_start_month="August"):
			for start_date, grade in (
				(f"{year}-02-12", "Grade 5"),
				(f"{year}-07-05", "Grade 6"),
				(f"{year}-10-08", "Grade 6"),
			):
				for limit in ("Grade 5", "Grade 6"):
					session = make_open_session(
						start_date=start_date,
						end_date=add_days(start_date, 2),
						min_grade=limit,
						max_grade=limit,
					)
					with self.subTest(start_date=start_date, limit=limit):
						refusal = get_refusal(anna.name, session.name)
						self.assertEqual(refusal is None, limit == grade, refusal)
						if refusal:
							self.assertIn(f"will be in {grade}", refusal)

	def test_one_grade_limit_leaves_the_other_side_open(self):
		start_date = f"{getdate().year + 1}-10-08"
		end_of_school = getdate(start_date).year + 1
		people = {
			grade: make_person("Anna", graduation_year=end_of_school + 12 - grade)
			for grade in (-1, 0, 6, 12, 13)
		}
		dates = {"start_date": start_date, "end_date": start_date}
		upper = make_open_session(min_grade="Grade 6", **dates)
		lower = make_open_session(max_grade="Grade 6", **dates)
		for session, fits in ((upper, (6, 12)), (lower, (0, 6))):
			for grade, person in people.items():
				with self.subTest(limits=(session.min_grade, session.max_grade), grade=grade):
					self.assertEqual(get_refusal(person.name, session.name) is None, grade in fits)

		self.assert_refused(people[13], upper, "finished school")
		self.assert_refused(people[-1], lower, "not be in school yet")

	def test_an_unknown_grade_or_birth_date_is_asked_for(self):
		anna = make_person("Anna")
		self.assert_refused(
			anna, make_open_session(min_grade="Grade 3"), "Add the school grade of Anna first"
		)
		self.assert_refused(anna, make_open_session(min_age=8), "Add the birth date of Anna first")

	def test_what_the_camp_does_not_know_keeps_nobody_from_an_invitation(self):
		"""`can_fit`, for last season's campers. All else is as in `get_misfit`."""
		start_date = f"{getdate().year + 1}-07-05"
		dates = {"start_date": start_date, "end_date": start_date}
		by_age = make_open_session(min_age=8, max_age=12, **dates)
		by_grade = make_open_session(max_grade="Grade 6", **dates)
		girls = make_open_session(gender="Female", max_age=12, **dates)
		week = make_open_session(session_type="Resident Week", **dates)
		first_grade, ninth_grade = getdate().year + 1 + 12, getdate().year + 1 + 4
		for values, expected in (
			({}, (True, True, True, True)),
			({"age": 10, "graduation_year": first_grade}, (True, True, True, True)),
			({"age": 16, "graduation_year": ninth_grade}, (False, False, False, True)),
			({"gender": "Male"}, (True, True, False, True)),
			# The grade is known, and the birth date is not.
			({"graduation_year": ninth_grade}, (True, False, True, True)),
			({"age": 40}, (False, False, False, False)),
		):
			camper = get_camper(make_person("Anna", **values).name)
			with self.subTest(values):
				fits = tuple(can_fit(camper, session) for session in (by_age, by_grade, girls, week))
				self.assertEqual(fits, expected)

	def test_age_counts_on_the_first_day(self):
		start_date = add_days(nowdate(), 30)
		session = make_open_session(min_age=8, max_age=12)
		for years, days, fits in ((8, 0, True), (8, 1, False), (13, 0, False), (13, 1, True)):
			born = add_to_date(getdate(start_date), years=-years, days=days)
			with self.subTest(years=years, days=days):
				refusal = get_refusal(make_person("Anna", birth_date=born).name, session.name)
				self.assertEqual(refusal is None, fits, refusal)

	def test_a_week_for_girls_takes_no_boys_and_leaves_an_unknown_gender_to_the_office(self):
		girls = make_open_session(gender="Female")
		self.assert_refused(make_person("Ben", 10, gender="Male"), girls, "for girls and women")
		self.assertIsNone(get_refusal(make_person("Anna", 10, gender="Female").name, girls.name))
		self.assertIsNone(get_refusal(make_person("Sam", 10).name, girls.name))
		self.assert_refused(
			make_person("Anna", 10, gender="Female"), make_open_session(gender="Male"), "for boys and men"
		)

	def test_only_children_camp_in_a_week_for_children_and_nobody_chooses_to_serve(self):
		child, adult = make_person("Anna", 10), make_person("Ruth", 40, gender="Female")
		week = make_open_session(session_type="Resident Week", gender="Male", selections=STAFF_TOO)
		self.assertEqual(get_fitting_selections(child.name, week.name), ["Camper"])
		self.assertEqual(get_fitting_selections(adult.name, week.name), [])

		week = make_open_session(session_type="Resident Week")
		self.assert_refused(adult, week, "Ruth is an adult")
		self.assertIsNone(get_refusal(adult.name, make_open_session(session_type="Family Camp").name))
		adults_only = make_open_session(session_type="Resident Week", min_age=18)
		self.assertIsNone(get_refusal(adult.name, adults_only.name))
		self.assert_refused(child, adults_only, "18 and older")

	def test_a_camp_week_with_only_staff_selections_takes_campers_without_one(self):
		week = make_open_session(selections=STAFF_TOO[1:], max_age=12)
		self.assertIsNone(get_refusal(make_person("Anna", 10).name, week.name))
		self.assert_refused(make_person("Ben", 15), week, "12 and younger")

	def test_a_camp_week_without_selections_takes_whoever_fits(self):
		session = make_open_session(selections=[], max_age=12)
		self.assertIsNone(get_refusal(make_person("Anna", 10).name, session.name))
		self.assert_refused(make_person("Ben", 15), session, "12 and younger")

	def test_open_for_sign_up(self):
		now = now_datetime()
		for is_open, values in (
			(True, {}),
			(False, {"publish": 0}),
			(False, {"allow_sign_ups": 0}),
			(False, {"sign_ups_open_on": add_to_date(now, hours=1)}),
			(True, {"sign_ups_open_on": add_to_date(now, hours=-1)}),
			(False, {"sign_ups_close_on": add_to_date(now, hours=-1)}),
			(True, {"sign_ups_close_on": add_to_date(now, hours=1)}),
			# A camp week that runs takes late arrivals only until a Registration Closes that the camp typed.
			(False, {"start_date": add_days(nowdate(), -3), "end_date": nowdate()}),
			(
				True,
				{
					"start_date": add_days(nowdate(), -3),
					"end_date": nowdate(),
					"sign_ups_close_on": add_to_date(now, hours=1),
				},
			),
			(False, {"start_date": add_days(nowdate(), -3), "end_date": add_days(nowdate(), -1)}),
		):
			with self.subTest(values=values):
				self.assertIs(is_open_for_sign_up(make_open_session(**values).name), is_open)


class TestDoubleBooking(RegistrationTestCase):
	def make_session_on(self, first: int, last: int, **times):
		return make_open_session(
			start_date=add_days(nowdate(), first), end_date=add_days(nowdate(), last), **times
		)

	def test_overlapping_days_are_refused_and_the_other_week_is_not_named(self):
		anna, ben = make_person("Anna", 10), make_person("Ben", 8)
		first = self.make_session_on(30, 35)
		make_registration(first, anna)
		for refused, session in (
			(True, first),
			(True, self.make_session_on(30, 35)),
			(True, self.make_session_on(28, 31)),
			(True, self.make_session_on(32, 33)),
			(True, self.make_session_on(33, 33)),
			(False, self.make_session_on(35, 40)),
			(False, self.make_session_on(36, 41)),
			(False, self.make_session_on(25, 30)),
		):
			with self.subTest(start=session.start_date, end=session.end_date):
				refusal = get_refusal(anna.name, session.name)
				self.assertEqual(bool(refusal), refused, refusal)
				if refused:
					self.assertIn("Anna is registered for", refusal)
					self.assertNotIn(first.title, refusal)
					self.assertRaises(frappe.ValidationError, make_registration, session, anna)
				self.assertIsNone(get_refusal(ben.name, session.name))

	def test_two_parts_of_one_day_fit_when_their_times_do(self):
		anna = make_person("Anna", 10)
		morning = self.make_session_on(30, 30, start_time="09:00:00", end_time="12:00:00")
		make_registration(morning, anna)
		afternoon = self.make_session_on(30, 30, start_time="13:00:00", end_time="17:00:00")
		lunch = self.make_session_on(30, 30, start_time="11:30:00", end_time="13:00:00")

		self.assertIsNone(get_refusal(anna.name, afternoon.name))
		self.assertTrue(get_refusal(anna.name, lunch.name))

	def test_only_a_cancelled_registration_frees_the_days(self):
		anna = make_person("Anna", 10)
		full = make_open_session(capacity=1)
		make_registration(full, make_person("Ben", 10))
		waiting = make_registration(full, anna)
		self.assertEqual(waiting.status, "Waitlisted")
		self.assertTrue(get_refusal(anna.name, full.name))

		waiting.cancel("We are away")
		self.assertIsNone(get_refusal(anna.name, full.name))
		self.assertEqual(make_registration(full, anna).status, "Waitlisted")
		self.assertRaises(frappe.ValidationError, waiting.reinstate)

	def test_a_child_of_two_households_is_booked_once(self):
		anna = make_person("Anna", 10)
		mother, father = make_person("Ruth", 40), make_person("Peter", 41)
		homes = [
			make_household(name, {adult.name: "Adult", anna.name: "Child"}, primary_contact=adult.name)
			for name, adult in (("Testfamily", mother), ("Otherfamily", father))
		]
		session = make_open_session()
		make_registration(session, anna, household=homes[0].name, person=mother.name)

		with self.assertRaises(frappe.ValidationError) as refusal:
			make_registration(session, anna, household=homes[1].name, person=father.name)
		self.assertEqual(str(refusal.exception), "Anna is registered for this camp week already.")
