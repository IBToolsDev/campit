# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How many campers of a season came back in the next season that has camp weeks, by camp week or by grade.

Someone is back who has a confirmed place at a camp of the same kind, or on the staff (campit/cmp_camp/seasons.py). The
report counts, and names nobody.
"""

from datetime import date

import frappe
from frappe import _
from frappe.utils import getdate

from campit.cmp_camp.derived import get_season
from campit.cmp_camp.report.camp_enrollment.camp_enrollment import GRADES
from campit.cmp_camp.reports import get_camp_grade, get_people, get_registrations
from campit.cmp_camp.seasons import get_back, get_chosen_season, get_kind, get_name, get_next_season
from campit.cmp_camp.seats import CONFIRMED

GRADE = "Grade"


def execute(filters: dict | None = None) -> tuple:
	by_grade = (filters or {}).get("by") == GRADE
	season = get_chosen_season(filters)
	if not season:
		return get_columns(by_grade), [], _("No camp week is over yet.")

	following = get_next_season(season)
	return get_columns(by_grade), get_rows(season, following, by_grade), get_note(following)


def get_columns(by_grade: bool) -> list[dict]:
	first = _("Grade") if by_grade else _("Camp Week")
	return [
		{"fieldname": "row", "label": first, "fieldtype": "Data", "width": 180},
		{"fieldname": "came", "label": _("Came"), "fieldtype": "Int", "width": 80},
		{"fieldname": "back", "label": _("Came Back"), "fieldtype": "Int", "width": 110},
		{"fieldname": "rate", "label": _("Rate"), "fieldtype": "Percent", "precision": 0, "width": 80},
	]


def get_note(following: date | None) -> str:
	"""In which season they came back, and whether the number can still grow."""
	if not following:
		return _("There is no camp week after this season yet.")
	filters = {"start_date": ("between", get_season(following)), "end_date": (">=", getdate())}
	if frappe.db.exists("Cmp Session", filters):
		return _("Came back in {0} so far.").format(get_name(following))
	return _("Came back in {0}.").format(get_name(following))


def get_rows(season: date, following: date | None, by_grade: bool) -> list[dict]:
	"""A row for each camp week or grade, and the total. A camper counts once in each."""
	sessions = {
		row.name: row
		for row in frappe.get_list(
			"Cmp Session",
			filters={"start_date": ("between", get_season(season))},
			fields=["name", "title", "start_date", "session_type"],
			order_by="start_date, title",
			limit=0,
		)
	}
	places = get_registrations(sessions, [], CONFIRMED, is_staff=0)
	people = get_people(places) if by_grade else {}
	back = get_back((place.attendee for place in places), following, confirmed_only=True)
	came, returned = {}, {}
	for place in places:
		session = sessions[place.event]
		row = get_camp_grade(people[place.attendee], session) if by_grade else place.event
		came.setdefault(row, set()).add(place.attendee)
		if get_kind(session.session_type) in back[place.attendee]:
			returned.setdefault(row, set()).add(place.attendee)
	if not came:
		return []

	labels = (
		{**{grade: _(grade) for grade in GRADES}, None: _("Not Known")}
		if by_grade
		else {name: session.title for name, session in sessions.items()}
	)
	rows = [count(label, came[row], returned.get(row, set())) for row, label in labels.items() if row in came]
	total = count(_("Total"), set().union(*came.values()), set().union(*returned.values()))
	return [*rows, {**total, "is_total": 1}]


def count(label: str, came: set[str], returned: set[str]) -> dict:
	return {"row": label, "came": len(came), "back": len(returned), "rate": 100 * len(returned) / len(came)}
