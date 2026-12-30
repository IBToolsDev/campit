# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The seasons of the camp: which one comes, which one was last, who was at camp, and who is back.

`derived.get_season` alone says what a season is. A season is known here by its first day, and a camp week belongs
to the season of its own first day, published or not.

Only `get_seasons` checks its reader. A function that takes a season also takes None, which another one here can return,
and then finds nothing: to `derived.get_season`, no day means today.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta

import frappe
from dateutil.relativedelta import relativedelta
from frappe import _
from frappe.utils import add_days, format_date, getdate

from campit.cmp_camp.derived import get_season
from campit.cmp_camp.seats import CANCELLED, CONFIRMED, DECLINED

CAMP, RETREAT, FAMILY_CAMP = "Camp", "Retreat", "Family Camp"
# Someone is back only for a camp of the same kind, or a place at the retreat in October would hide a child from the
# invitation to the summer camp.
KINDS = {
	"Resident Week": CAMP,
	"Day Camp Week": CAMP,
	"Day": CAMP,
	"Weekend": RETREAT,
	"Retreat": RETREAT,
	"Family Camp": FAMILY_CAMP,
}


def get_kind(session_type: str) -> str:
	"""The kind of camp of *session_type*. A type that the camp added itself is a camp."""
	return KINDS.get(session_type, CAMP)


def get_types(kind: str) -> tuple[str, list[str]]:
	"""The filter on `session_type` for the camp weeks of *kind*."""
	if kind == CAMP:
		return "not in", [session_type for session_type, other in KINDS.items() if other != CAMP]
	return "in", [session_type for session_type, other in KINDS.items() if other == kind]


def get_coming_season() -> date:
	"""The season of the next camp week that has not begun. Without one, it is the season after the last week of the kind
	Camp, or the one of today when that is later. A camp week has begun on its first day.

	A retreat in October does not end its season: the summer camp of that season is still to be made. Only where there
	has never been a week of the kind Camp does the last one of any kind count. And a retreat in October does not hold
	its season back when it comes after the summer camp and the camp has its next one already.
	"""
	today = getdate()
	camp = get_types(CAMP)
	if upcoming := get_nearest_start((">", today), "start_date asc"):
		days = get_season(upcoming)
		if get_nearest_start(("between", (days[0], today)), "start_date asc", session_type=camp):
			# None, when no camp is still to come in any season.
			upcoming = get_nearest_start((">", today), "start_date asc", session_type=camp) or upcoming
		return get_season(upcoming)[0]

	current = get_season(today)[0]
	latest = get_nearest_start(("<=", today), "start_date desc", session_type=camp) or get_nearest_start(
		("<=", today), "start_date desc"
	)
	return max(get_season(latest)[1] + timedelta(days=1), current) if latest else current


def get_last_season(coming: date | None = None) -> date | None:
	"""The newest season before *coming*, or else before the coming one, in which a camper had a Confirmed place."""
	first_day = get_season(coming)[0] if coming else get_coming_season()
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"status": CONFIRMED, "is_staff": 0, "event.start_date": ("<", first_day)},
		fields=["event.start_date as start_date"],
		order_by="event.start_date desc",
		limit=1,
	)
	return get_season(rows[0].start_date)[0] if rows else None


def get_next_season(season: date | None, kind: str) -> date | None:
	"""The first season after *season* that has a camp week of *kind*."""
	if not season:
		return None
	start = get_nearest_start((">", get_season(season)[1]), "start_date asc", session_type=get_types(kind))
	return get_season(start)[0] if start else None


def get_closing_season() -> date | None:
	"""The newest season with a camp week that is over."""
	today = getdate()
	start = get_nearest_start(("<", today), "start_date desc", end_date=("<", today))
	return get_season(start)[0] if start else None


def get_finished_season() -> date | None:
	"""The newest season whose camp weeks are all over. After a retreat in October it is still the one of the summer before
	it, when the camp has its next summer already.
	"""
	last_days = {}
	for week in frappe.get_all("Cmp Session", fields=["start_date", "end_date"]):
		season = get_season(week.start_date)[0]
		last_days[season] = max(week.end_date, last_days.get(season, week.end_date))
	return max((season for season, last_day in last_days.items() if last_day < getdate()), default=None)


def is_camp_running() -> bool:
	"""True from the day before a camp week, on which the first people can arrive, to its last day."""
	today = getdate()
	return bool(get_nearest_start(("<=", add_days(today, 1)), "start_date desc", end_date=(">=", today)))


def get_chosen_season(filters: dict | None) -> date | None:
	"""The season in the filters of a report, or else the newest one with a camp week that is over."""
	season = (filters or {}).get("season")
	return get_season(getdate(season))[0] if season else get_closing_season()


def get_day_inside(season: date) -> date:
	"""A day by which a record remembers *season*: the first day of its last week of the kind Camp, or of its last one, or
	else its middle. The first day of the season would mean another one as soon as the camp changes Season Starts In.
	"""
	first_day, last_day = get_season(season)
	inside = ("between", (first_day, last_day))
	return (
		get_nearest_start(inside, "start_date desc", session_type=get_types(CAMP))
		or get_nearest_start(inside, "start_date desc")
		or first_day + relativedelta(months=6)
	)


def has_week_to_come(season: date) -> bool:
	"""True while a camp week of *season* has not begun."""
	return bool(
		get_nearest_start(("between", (add_days(getdate(), 1), get_season(season)[1])), "start_date asc")
	)


def get_nearest_start(days: tuple, order_by: str, **filters: tuple) -> date | None:
	"""The day on which a camp week begins, of those that the filter *days* finds the first one in this order."""
	filters["start_date"] = days
	return frappe.db.get_value("Cmp Session", filters, "start_date", order_by=order_by)


def get_name(season: date | None) -> str | None:
	"""The years in which the camp weeks of *season* begin: "2027" or "2026/2027". None without a camp week."""
	return name_years(get_starts(season)) if season else None


def get_starts(season: date) -> list[date]:
	"""The first day of each camp week of *season*."""
	filters = {"start_date": ("between", get_season(season))}
	return frappe.get_all("Cmp Session", filters=filters, pluck="start_date")


def name_years(days: list[date]) -> str | None:
	return "/".join(str(year) for year in sorted({day.year for day in days})) or None


@frappe.whitelist(methods=["GET"])
def get_seasons() -> list[dict]:
	"""{season, name, has_past_week, has_week_to_come} of each season with a camp week, the newest first. A camp week is
	past when its last day is, and to come until its first day.

	A retreat in October 2026 is in another season than the summer of 2026, and both have the name 2026 until the camp
	has a camp week in 2027. Such a pair gets its first month too.
	"""
	frappe.only_for("Camp Manager")
	seasons = {}
	fields = ["start_date", "end_date"]
	for week in frappe.get_list("Cmp Session", fields=fields, order_by="start_date desc", limit=0):
		seasons.setdefault(get_season(week.start_date)[0], []).append(week)
	names = {season: name_years([week.start_date for week in weeks]) for season, weeks in seasons.items()}
	count = Counter(names.values())
	today = getdate()
	rows = []
	for season, weeks in seasons.items():
		name = names[season]
		if count[name] > 1:
			name = _("{0} ({1})").format(name, format_date(weeks[-1].start_date, "MMMM"))
		rows.append(
			{
				"season": season,
				"name": name,
				"has_past_week": any(week.end_date < today for week in weeks),
				"has_week_to_come": weeks[0].start_date > today,
			}
		)
	return rows


def get_campers(season: date | None) -> list[frappe._dict]:
	"""Each Confirmed place of a camper in *season*, the first camp week first. Someone in two camp weeks has two."""
	if not season:
		return []
	return frappe.get_all(
		"Cmp Registration",
		filters={"status": CONFIRMED, "is_staff": 0, "event.start_date": ("between", get_season(season))},
		# `recipients.get_subject` needs is_staff.
		fields=[
			"name as registration",
			"attendee",
			"household",
			"is_staff",
			"event",
			"event.session_type as session_type",
		],
		order_by="event.start_date, attendee_name, name",
	)


def get_back(people: Iterable[str], season: date | None, confirmed_only: bool = False) -> dict[str, set[str]]:
	"""{person: the kinds of camps for which they are back in *season*} for each of *people*, an empty set for none.

	A camper is back when `get_kind(session_type) in back[attendee]`. Each registration counts that is not Cancelled, and
	one that the camp declined, so that nobody is invited whom the camp has just refused. With *confirmed_only* it is
	each Confirmed one. A place on the staff counts for every kind.
	"""
	back = {person: set() for person in people}
	if not (back and season):
		return back
	filters = {"attendee": ("in", list(back)), "event.start_date": ("between", get_season(season))}
	if confirmed_only:
		filters["status"] = CONFIRMED
	fields = ["attendee", "is_staff", "status", "cancel_reason", "event.session_type as session_type"]
	for row in frappe.get_all("Cmp Registration", filters=filters, fields=fields):
		if row.status == CANCELLED and (row.is_staff or row.cancel_reason != DECLINED):
			continue
		back[row.attendee].update(KINDS.values() if row.is_staff else [get_kind(row.session_type)])
	return back
