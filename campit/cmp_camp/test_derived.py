# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Age, grade and life stage, as a save and as the daily job work them out."""

from datetime import timedelta
from itertools import pairwise

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_years, getdate, nowdate

from campit.cmp_camp.derived import (
	get_age,
	get_grade,
	get_grade_choices,
	get_renewal_day,
	get_school_year_start,
	get_season,
	refresh_people,
)
from campit.tests.people import make_household, make_person


class TestDerived(IntegrationTestCase):
	def test_age_is_in_whole_years(self):
		self.assertEqual(get_age("2015-06-10", "2026-06-09"), 10)
		self.assertEqual(get_age("2015-06-10", "2026-06-10"), 11)
		self.assertEqual(get_age("2026-06-10", "2026-07-01"), 0)
		self.assertIsNone(get_age(None))

	def test_grade_follows_the_graduation_year(self):
		with self.change_settings("Cmp Settings", school_year_start_month="August"):
			for graduation_year, on_date, grade in (
				(2030, "2026-07-31", "Grade 8"),
				(2030, "2026-08-01", "Grade 9"),
				(2039, "2026-08-01", "Kindergarten"),
				(2040, "2026-08-01", None),
				(2026, "2026-07-31", "Grade 12"),
				(2026, "2026-08-01", "Graduated"),
				(1990, "2026-08-01", "Graduated"),
				(None, "2026-08-01", None),
			):
				with self.subTest(graduation_year=graduation_year, on_date=on_date):
					self.assertEqual(get_grade(graduation_year, on_date), grade)

	def test_grade_follows_the_month_in_which_school_starts(self):
		for month, grade in (("January", "Grade 8"), ("June", "Grade 9"), ("September", "Grade 8")):
			with self.subTest(month), self.change_settings("Cmp Settings", school_year_start_month=month):
				self.assertEqual(get_grade(2030, "2026-06-15"), grade)

	def test_the_season_runs_for_a_year_from_its_month(self):
		with self.change_settings("Cmp Settings", season_start_month="September"):
			first, last = getdate("2026-09-01"), getdate("2027-08-31")
			for day in ("2026-09-01", "2027-06-14", "2027-08-31"):
				self.assertEqual(get_season(day), (first, last))

	def test_what_a_family_confirms_counts_for_one_season(self):
		with self.change_settings("Cmp Settings", season_start_month="September"):
			for start_date, day in (
				("2027-06-14", "2026-09-01"),
				# 90 days before a retreat at the start of the season.
				("2026-09-10", "2026-06-12"),
			):
				with self.subTest(start_date):
					self.assertEqual(get_renewal_day(start_date), getdate(day))

	def test_a_birth_date_leads_to_one_grade(self):
		for month in ("January", "August"):
			with self.subTest(month), self.change_settings("Cmp Settings", school_year_start_month=month):
				choices = get_grade_choices()
				self.assertEqual([row["grade"] for row in choices][:2], ["Kindergarten", "Grade 1"])
				self.assertEqual(len(choices), 13)
				for older, younger in pairwise(reversed(choices)):
					self.assertEqual(older["born_to"] + timedelta(days=1), younger["born_from"])
				for row in choices:
					self.assertEqual(get_grade(row["graduation_year"]), row["grade"])
				# A child of five starts kindergarten.
				start = get_school_year_start(getdate())
				self.assertEqual(get_age(choices[0]["born_to"], start), 5)
				self.assertEqual(get_age(choices[0]["born_from"], start), 5)

	def test_the_daily_job_catches_up(self):
		birthday = make_person("Anna", birth_date=add_years(nowdate(), -10))
		pupil = make_person("Ben", graduation_year=getdate().year - 1)
		child = make_person("Clara", 30)
		make_household("Testfamily", {child.name: "Child"})
		for person, values in (
			(birthday, {"age": 9, "life_stage": None}),
			(pupil, {"grade": "Grade 12"}),
			(child, {"life_stage": "Adult"}),
		):
			frappe.db.set_value("Cmp Person", person.name, values, update_modified=False)
			person.reload()

		refresh_people()

		def get(person, *fields):
			return frappe.db.get_value("Cmp Person", person.name, [*fields, "modified"])

		self.assertEqual(get(birthday, "age", "life_stage"), (10, "Child", birthday.modified))
		self.assertEqual(get(pupil, "grade"), ("Graduated", pupil.modified))
		self.assertEqual(get(child, "life_stage"), ("Child", child.modified))

	def test_a_birthday_counts_on_the_day_itself(self):
		today, tomorrow = add_years(nowdate(), -18), add_years(add_days(nowdate(), 1), -18)
		self.assertEqual(make_person("Anna", birth_date=today).life_stage, "Adult")
		self.assertEqual(make_person("Ben", birth_date=tomorrow).life_stage, "Child")
