# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The fields of a Cmp Person that Campit works out: age, grade and life stage.

Each save sets them, and `refresh_people` brings them up to date every day, because birthdays and school years
come without a save.
"""

import calendar
from datetime import date, timedelta

import frappe
from dateutil.relativedelta import relativedelta
from frappe.utils import getdate

ADULT = "Adult"
CHILD = "Child"
KINDERGARTEN = "Kindergarten"
GRADUATED = "Graduated"
FINAL_GRADE = 12
# How old most children are when kindergarten starts.
STARTING_AGE = 5


def get_age(birth_date, on_date=None) -> int | None:
	"""Whole years from *birth_date* to *on_date*, today by default; None when it is unknown."""
	if not birth_date:
		return None
	return max(relativedelta(getdate(on_date), getdate(birth_date)).years, 0)


def get_grade(graduation_year: int | None, on_date=None) -> str | None:
	"""Kindergarten, Grade 1 to Grade 12 or Graduated on *on_date*, today by default; None before kindergarten.

	It moves up on the first day of the month in which the school year starts.
	"""
	if not graduation_year:
		return None
	grade = FINAL_GRADE - (graduation_year - get_school_year_end(getdate(on_date)))
	if grade < 0:
		return None
	if grade > FINAL_GRADE:
		return GRADUATED
	return f"Grade {grade}" if grade else KINDERGARTEN


def get_school_year_end(on_date: date) -> int:
	"""The year in which the school year of *on_date* ends: the same year when it starts in January."""
	start = get_school_year_start(on_date)
	return start.year + 1 if start.month > 1 else start.year


def get_school_year_start(on_date: date) -> date:
	return get_year_start(frappe.get_cached_doc("Cmp Settings").school_year_start_month, on_date)


def get_year_start(month: str, on_date: date) -> date:
	"""The last first day of *month*, such as September, on or before *on_date*."""
	number = list(calendar.month_name).index(month)
	return date(on_date.year if on_date.month >= number else on_date.year - 1, number, 1)


def get_season(on_date) -> tuple[date, date]:
	"""The first and the last day of the camp season of *on_date*."""
	start = get_year_start(frappe.get_cached_doc("Cmp Settings").season_start_month, getdate(on_date))
	return start, start + relativedelta(years=1, days=-1)


def get_renewal_day(start_date) -> date:
	"""The first day on which what a family confirms each season counts for a camp week from *start_date*.

	It is the first day of that season. A camp week early in the season also takes the 90 days before it, or a
	family would have to confirm the same thing twice.
	"""
	return min(get_season(start_date)[0], getdate(start_date) - timedelta(days=90))


def get_grade_choices() -> list[dict]:
	"""The grades that a family chooses from, each with its graduation year and with the first and the last birth
	date that most of its children have, so that the web app can choose the grade for a new child.
	"""
	start = get_school_year_start(getdate())
	last_year = get_school_year_end(getdate()) + FINAL_GRADE
	return [
		{
			"grade": f"Grade {number}" if number else KINDERGARTEN,
			"graduation_year": last_year - number,
			"born_from": start - relativedelta(years=STARTING_AGE + number + 1) + relativedelta(days=1),
			"born_to": start - relativedelta(years=STARTING_AGE + number),
		}
		for number in range(FINAL_GRADE + 1)
	]


def get_life_stage(role: str | None, age: int | None) -> str | None:
	"""Adult or Child from the household *role*, else from *age*; None when neither is known."""
	if role:
		return CHILD if role == CHILD else ADULT
	if age is None:
		return None
	return ADULT if age >= frappe.get_cached_doc("Cmp Settings").adult_age else CHILD


def is_adult(life_stage: str | None, birth_date) -> bool:
	"""Whether someone is an adult today by their age, whatever their part in the household is. Only without a birth date
	the stored *life_stage* decides, and someone of whom nobody knows either counts as a child.
	"""
	return (get_life_stage(None, get_age(birth_date)) or life_stage) == ADULT


def get_derived_values(person, role: str | None) -> dict:
	"""The derived fields of *person*, who has the household *role*. An unknown age is stored as 0."""
	age = get_age(person.birth_date)
	return {
		"age": age or 0,
		"grade": get_grade(person.graduation_year),
		"life_stage": get_life_stage(role, age),
	}


def save_changes(person, values: dict) -> None:
	"""Store those of *values* that differ from the stored *person*, without a new change date."""
	changed = {field: value for field, value in values.items() if (person[field] or None) != (value or None)}
	if changed:
		frappe.db.set_value("Cmp Person", person.name, changed, update_modified=False)


def refresh_people() -> None:
	"""Daily job: bring the derived fields of every person up to date, also after a day without the scheduler."""
	roles = dict(
		frappe.get_all(
			"Cmp Household Member",
			filters={"parenttype": "Cmp Household"},
			fields=["member", "household_role"],
			as_list=True,
		)
	)
	fields = ["name", "birth_date", "graduation_year", "age", "grade", "life_stage"]
	for person in frappe.get_all("Cmp Person", fields=fields):
		save_changes(person, get_derived_values(person, roles.get(person.name)))
