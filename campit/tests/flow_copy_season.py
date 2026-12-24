# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The season that flow_tests/test_copy_season.py copies: four camp weeks of last summer, a week apart."""

import frappe
from dateutil.relativedelta import relativedelta
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.derived import get_season
from campit.tests.flow_camp import delete_where
from campit.tests.flow_users import check_site

TITLE = "Flow Copy"


def make() -> dict[str, str]:
	"""Make the camp weeks anew. Returns {title: name}."""
	remove()
	season = get_season(getdate() - relativedelta(years=1))[0]
	# Ten months into the season, always from a Sunday.
	start = season + relativedelta(months=10)
	start = add_days(start, 6 - start.weekday())
	weeks = {}
	for number, name in enumerate(("Junior Camp", "Senior Camp", "Day Camp", "Family Camp")):
		day = add_days(start, 7 * number)
		title = f"{TITLE} {name} {day.year}"
		session = {"title": title, "start_date": day, "end_date": add_days(day, 5), "capacity": 40}
		session["session_type"] = "Family Camp" if name == "Family Camp" else "Resident Week"
		weeks[title] = frappe.get_doc({"doctype": "Cmp Session", **session}).insert().name
	return weeks


def remove() -> None:
	check_site()
	delete_where("Cmp Session", {"title": ("like", f"{TITLE}%")})
