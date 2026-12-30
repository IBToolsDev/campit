# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The seasons that flow_tests/test_copy_season.py copies. They begin half a year from today, so that no camp week is
near the first day of one."""

import calendar

import frappe
from frappe.utils import add_days, getdate

from campit.cmp_camp.derived import get_season
from campit.tests.flow_camp import delete_where
from campit.tests.flow_users import check_site
from campit.tests.money import change_settings

TITLE = "Flow Copy"


def make() -> dict[str, str]:
	"""Make four camp weeks of almost a year ago, from a Sunday on and a week apart. Returns {title: name}."""
	remove()
	start = add_days(getdate(), -343)
	start = add_days(start, 6 - start.weekday())
	names = ("Junior Camp", "Senior Camp", "Day Camp", "Family Camp")
	return make_weeks({name: add_days(start, 7 * number) for number, name in enumerate(names)})


def make_with_a_past_day() -> dict[str, str]:
	"""Two camp weeks. A year after the first one is a week ago, and after the second one it is still to come."""
	remove()
	today = getdate()
	return make_weeks({"Winter Camp": add_days(today, -371), "Summer Camp": add_days(today, -350)})


def make_with_a_copy_in_the_same_season() -> dict[str, str]:
	"""Fall Camp on the first day of last season, its copy near the last day of it, and Summer Camp of this season."""
	remove()
	today = getdate()
	weeks = make_weeks({"Summer Camp": add_days(today, -10)})
	last_day = add_days(get_season(today)[0], -1)
	first, copy = make_weeks(
		{"Fall Camp": get_season(last_day)[0], "Fall Camp Again": add_days(last_day, -1)}
	).items()
	frappe.db.set_value("Cmp Session", copy[1], "copied_from", first[1])
	return weeks | dict([first, copy])


def make_weeks(days: dict[str, object]) -> dict[str, str]:
	change_settings(season_start_month=calendar.month_name[(getdate().month + 5) % 12 + 1])
	weeks = {}
	for name, day in days.items():
		title = f"{TITLE} {name} {day.year}"
		session = {"title": title, "start_date": day, "end_date": add_days(day, 5), "capacity": 40}
		session["session_type"] = "Family Camp" if name == "Family Camp" else "Resident Week"
		weeks[title] = frappe.get_doc({"doctype": "Cmp Session", **session}).insert().name
	return weeks


def remove() -> None:
	check_site()
	change_settings(season_start_month="September")
	delete_where("Cmp Session", {"title": ("like", f"{TITLE}%")})
