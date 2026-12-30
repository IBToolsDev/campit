# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How many campers of a season came back in the next season that has camp weeks, by camp week or by grade.

Someone is back who has a confirmed place at a camp of the same kind, or on the staff (campit/cmp_camp/seasons.py). So
the next season is asked for each kind of camp: after a summer and a retreat in October, nobody could come back to the
summer camp yet. The report counts, and names nobody.
"""

from datetime import date

import frappe
from frappe import _
from frappe.utils import comma_and, getdate

from campit.cmp_camp.derived import get_season
from campit.cmp_camp.report.camp_enrollment.camp_enrollment import GRADES
from campit.cmp_camp.reports import get_camp_grade, get_people, get_registrations
from campit.cmp_camp.seasons import (
	get_back,
	get_chosen_season,
	get_kind,
	get_name,
	get_next_season,
	get_types,
)
from campit.cmp_camp.seats import CONFIRMED

GRADE = "Grade"


def execute(filters: dict | None = None) -> tuple:
	by_grade = (filters or {}).get("by") == GRADE
	columns = get_columns(by_grade)
	season = get_chosen_season(filters)
	if not season:
		return columns, [], _("No camp week is over yet.")

	weeks = frappe.get_list(
		"Cmp Session",
		filters={"start_date": ("between", get_season(season))},
		fields=["name", "title", "start_date", "session_type"],
		order_by="start_date, title",
		limit=0,
	)
	sessions = {week.name: week for week in weeks}
	places = get_registrations(sessions, [], CONFIRMED, is_staff=0)
	if not places:
		return columns, []
	kinds = {get_kind(sessions[place.event].session_type) for place in places}
	following = {kind: later for kind in kinds if (later := get_next_season(season, kind))}
	return columns, get_rows(sessions, places, following, by_grade), get_note(kinds, following)


def get_columns(by_grade: bool) -> list[dict]:
	first = _("Grade") if by_grade else _("Camp Week")
	return [
		{"fieldname": "row", "label": first, "fieldtype": "Data", "width": 180},
		{"fieldname": "came", "label": _("Came"), "fieldtype": "Int", "width": 80},
		{"fieldname": "back", "label": _("Came Back"), "fieldtype": "Int", "width": 110},
		{"fieldname": "rate", "label": _("Rate"), "fieldtype": "Percent", "precision": 0, "width": 80},
	]


def get_note(kinds: set[str], following: dict[str, date]) -> str:
	"""In which seasons the campers of these *kinds* of camps came back, and whether the number can still grow."""
	if not following:
		return _("There is no camp week of the same kind after this season yet.")
	names = dict.fromkeys(get_name(season) for season in sorted(following.values()))
	names = comma_and(list(names), add_quotes=False)
	if kinds - set(following):
		return _(
			"Came back in {0} so far. Where a number is missing, no camp week of that kind came after this season yet."
		).format(names)
	if any(has_open_week(season, kind) for kind, season in following.items()):
		return _("Came back in {0} so far.").format(names)
	return _("Came back in {0}.").format(names)


def has_open_week(season: date, kind: str) -> bool:
	"""True when a camp week of *kind* in *season* is not over."""
	filters = {"start_date": ("between", get_season(season)), "end_date": (">=", getdate())}
	return bool(frappe.db.exists("Cmp Session", {**filters, "session_type": get_types(kind)}))


def get_rows(
	sessions: dict[str, frappe._dict], places: list[frappe._dict], following: dict[str, date], by_grade: bool
) -> list[dict]:
	"""A row for each camp week or grade, and the total. A camper counts once in each. A row has no number of those who
	came back when none of its campers could, and no rate when some could not.
	"""
	people = get_people(places) if by_grade else {}
	campers = {place.attendee for place in places}
	back = {season: get_back(campers, season, confirmed_only=True) for season in set(following.values())}
	came, could, returned = {}, {}, {}
	for place in places:
		session = sessions[place.event]
		row = get_camp_grade(people[place.attendee], session) if by_grade else place.event
		came.setdefault(row, set()).add(place.attendee)
		kind = get_kind(session.session_type)
		if kind in following:
			could.setdefault(row, set()).add(place.attendee)
			if kind in back[following[kind]][place.attendee]:
				returned.setdefault(row, set()).add(place.attendee)

	labels = (
		{**{grade: _(grade) for grade in GRADES}, None: _("Not Known")}
		if by_grade
		else {name: session.title for name, session in sessions.items()}
	)
	rows = [
		count(label, came[row], could.get(row, set()), returned.get(row, set()))
		for row, label in labels.items()
		if row in came
	]
	total = count(_("Total"), campers, set().union(*could.values()), set().union(*returned.values()))
	return [*rows, {**total, "is_total": 1}]


def count(label: str, came: set[str], could: set[str], returned: set[str]) -> dict:
	return {
		"row": label,
		"came": len(came),
		"back": len(returned) if could else None,
		"rate": 100 * len(returned) / len(came) if could == came else None,
	}
