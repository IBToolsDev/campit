# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Copy Season: the camp weeks of a season once more, a year later. And which camp weeks a copy comes from.

All camp weeks of a season move by one number of days, so none of them comes to lie on the days of another one. It is
always whole weeks, 52 or 53 for a year, and those that bring them together nearest to the dates that they had first.
A copy each year would otherwise move the camp forward by a day or two every time. The office can type another first day.
"""

import re
from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta
from itertools import count, pairwise

import frappe
from dateutil.relativedelta import relativedelta
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, format_date, get_datetime, getdate

from campit.cmp_camp.derived import get_season
from campit.cmp_camp.seasons import CAMP, get_coming_season, get_nearest_start, get_types
from campit.cmp_camp.seats import lock_sessions, retry_when_busy

YEAR = 365.25
SHORT_YEAR, LONG_YEAR = 52 * 7, 53 * 7
DAY_TYPES = {"Date": getdate, "Datetime": get_datetime}


@frappe.whitelist(methods=["GET"])
def get_season_to_copy(season: str | None = None, first_day: str | None = None) -> dict:
	"""What Copy Season offers: {season, first_day, sessions: [{session, title, new_title, start_date, end_date, is_past,
	copy}], left_out}. For `left_out` see `get_left_out`.

	*first_day* is the new first day of the first camp week, and without one Campit proposes it. The dates are the new
	ones, and `is_past` says that the first of them is over. A camp week that has a copy already comes with the title and
	the dates of the copy.
	"""
	frappe.has_permission("Cmp Session", "create", throw=True)
	season = get_season(season)[0] if season else get_proposed_season()
	weeks, _copies = get_weeks(season)
	if not weeks:
		return {"season": season, "first_day": None, "sessions": [], "left_out": []}
	copies = get_copies(week.name for week in weeks)
	days = count_days(weeks, first_day) if first_day else propose_days(weeks, copies)
	return {
		"season": season,
		"first_day": weeks[0].start_date + timedelta(days=days),
		"sessions": [describe(week, days, copies.get(week.name)) for week in weeks],
		"left_out": get_left_out(season),
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def copy_season(season: str, sessions: str | list[str], first_day: str) -> list[str]:
	"""Copy the camp weeks *sessions* of *season*, all or none. Returns the copies, also those that were there already.

	The first camp week of the season, chosen or not, comes to *first_day*, and the others move with it.
	"""
	chosen = set(frappe.parse_json(sessions))
	originals = lock_sessions(chosen)
	frappe.has_permission("Cmp Session", "create", throw=True)
	weeks, _copies = get_weeks(season)
	if not chosen or chosen - {week.name for week in weeks}:
		frappe.throw(_("Choose camp weeks of this season."))
	days = count_days(weeks, first_day)
	# A second tap waited for the lock, and finds what the first one made.
	copies = get_copies(chosen, for_update=True)
	return [
		copies[week.name].name if week.name in copies else make_copy(originals[week.name], days)
		for week in weeks
		if week.name in chosen
	]


def get_proposed_season() -> date:
	"""The newest season before the coming one, or the coming one itself in the first year of a camp.

	A later season has the copies. So a second look shows what is copied already, and not the copies once more. But a
	season whose summer camp nobody has copied goes first while its next summer is still to come. Otherwise a winter camp
	that began since would stand there alone.
	"""
	coming = get_coming_season()
	if season := get_uncopied_season(coming):
		return season
	start = get_nearest_start(("<", coming), "start_date desc")
	return get_season(start)[0] if start else coming


def get_uncopied_season(coming: date) -> date | None:
	"""The first season before *coming* in which a camp week of the kind Camp began less than a year ago, and none of them
	has a copy. With a copy, the office has decided about the others too.
	"""
	is_camp = ["session_type", *get_types(CAMP)]
	days = (getdate() - timedelta(days=SHORT_YEAR - 1), min(coming, getdate()) - timedelta(days=1))
	filters = [["start_date", "between", days], is_camp]
	starts = frappe.get_all("Cmp Session", filters=filters, pluck="start_date", order_by="start_date asc")
	for season in dict.fromkeys(get_season(start) for start in starts):
		weeks = frappe.get_all("Cmp Session", [["start_date", "between", season], is_camp], pluck="name")
		if not get_copies(weeks):
			return season[0]
	return None


def get_weeks(season: date | str) -> tuple[list[frappe._dict], list[frappe._dict]]:
	"""The camp weeks of *season*, the first one first, and apart from them those that are a copy of another one of them:
	a year after 1 September 2026 comes 31 August 2027, which can be the same season.
	"""
	weeks = frappe.get_list(
		"Cmp Session",
		filters={"start_date": ("between", get_season(season))},
		fields=["name", "title", "start_date", "end_date", "copied_from"],
		order_by="start_date asc, title asc, name asc",
		limit=0,
	)
	names = {week.name for week in weeks}
	copies = [week for week in weeks if week.copied_from in names]
	return [week for week in weeks if week.copied_from not in names], copies


def get_left_out(season: date) -> list[dict]:
	"""[{session, title, start_date, end_date}] of the camp weeks that no season offers, because they are a copy from their
	own one: those of *season* and of the one before it that have begun, until they have a copy. The dialog names them, or
	such a camp week would end without a word.
	"""
	weeks = [week for day in (season - timedelta(days=1), season) for week in get_weeks(day)[1]]
	copies = get_copies(week.name for week in weeks)
	return [
		{"session": week.name, **{field: week[field] for field in ("title", "start_date", "end_date")}}
		for week in weeks
		if week.start_date <= getdate() and week.name not in copies
	]


def get_copies(sessions: Iterable[str], for_update: bool = False) -> dict[str, frappe._dict]:
	"""{camp week: the copy that Copy Season made of it} for those of *sessions* that have one."""
	copies = frappe.db.get_values(
		"Cmp Session",
		{"copied_from": ("in", list(sessions))},
		["name", "title", "start_date", "end_date", "copied_from"],
		order_by="name desc",
		for_update=for_update,
		as_dict=True,
	)
	return {copy.copied_from: copy for copy in copies}


def get_origins(session: str) -> list[str]:
	"""The camp week *session*, the one that it was copied from, and so on back to the first one."""
	origins = []
	# Only code writes the field, but a circle in it would never end.
	while session and session not in origins:
		origins.append(session)
		session = frappe.get_cached_value("Cmp Session", session, "copied_from")
	return origins


def describe(week: frappe._dict, days: int, copy: frappe._dict | None) -> dict:
	start_date = copy.start_date if copy else week.start_date + timedelta(days=days)
	return {
		"session": week.name,
		"title": week.title,
		"new_title": copy.title if copy else get_new_title(week, days),
		"start_date": start_date,
		"end_date": copy.end_date if copy else week.end_date + timedelta(days=days),
		"is_past": start_date < getdate(),
		"copy": copy.name if copy else None,
	}


def count_days(weeks: list[frappe._dict], first_day: str) -> int:
	"""How many days bring the first of *weeks* to *first_day*."""
	start = weeks[0].start_date
	days = (getdate(first_day) - start).days
	if days <= 0:
		frappe.throw(_("Choose a first day after {0}, the one of this season.").format(format_date(start)))
	return days


def propose_days(weeks: list[frappe._dict], copies: dict[str, frappe._dict]) -> int:
	"""How many days all of *weeks* move: as many as most of those that are copied already, or else by whole years until
	the last camp week is still to come. A retreat in October can be over by then, and the summer camp after it is not.
	"""
	if copies:
		moved = Counter(
			(copies[week.name].start_date - week.start_date).days for week in weeks if week.name in copies
		)
		# The office can have moved one of two copies by a day.
		return max(moved, key=lambda days: (moved[days], days % 7 == 0))

	first_dates = [get_first_date(week.name) for week in weeks]
	for years in count(1):
		days = get_nearest_days(weeks, first_dates, years)
		if weeks[-1].start_date + timedelta(days=days) > getdate():
			return days


def get_nearest_days(weeks: list[frappe._dict], first_dates: list[tuple[date, int]], years: int) -> int:
	"""Of the whole weeks that are 52 or 53 for each of *years*, those that bring *weeks* together nearest to their
	*first_dates*, as a number of days.
	"""
	due = [first + relativedelta(years=age + years) for first, age in first_dates]

	def get_distance(days: int) -> int:
		return sum(
			abs((week.start_date + timedelta(days=days) - day).days)
			for week, day in zip(weeks, due, strict=True)
		)

	return min(range(SHORT_YEAR * years, LONG_YEAR * years + 1, 7), key=get_distance)


def get_first_date(session: str) -> tuple[date, int]:
	"""The first day of the oldest camp week of which *session* is a copy, and how many years ago that is.

	It goes back only over copies of 52 or 53 weeks for each year. One that the office moved in another way starts anew.
	"""
	starts = [frappe.get_cached_value("Cmp Session", name, "start_date") for name in get_origins(session)]
	first, age = starts[0], 0
	for start, before in pairwise(starts):
		days = (start - before).days
		years = round(days / YEAR)
		if years < 1 or days % 7 or not SHORT_YEAR * years <= days <= LONG_YEAR * years:
			break
		first, age = before, age + years
	return first, age


def get_new_title(week: frappe._dict | Document, days: int) -> str:
	"""The title of *week* with its year moved on, or both years of "New Year Camp 2026/2027".

	The year of the new date would be wrong: a camp week from 1 January 2027 moves to 31 December 2027.
	"""
	old = {str(getdate(day).year) for day in (week.start_date, week.end_date)}
	years = round(days / YEAR)
	return re.sub(
		r"(?<!\d)\d{4}(?!\d)",
		lambda found: str(int(found[0]) + years) if found[0] in old else found[0],
		week.title,
	)


def make_copy(week: Document, days: int) -> str:
	"""A copy of *week* like the one of Duplicate, *days* later and without the lines of Fill Rotation, which go by the
	cabins of that year. Returns its name.
	"""
	copy = frappe.copy_doc(week, ignore_no_copy=False)
	copy.update({"copied_from": week.name, "title": get_new_title(week, days)})
	for row in [row for row in copy.schedule if row.is_rotation]:
		copy.remove(row)
	move(copy, days)
	try:
		copy.insert()
	except frappe.ValidationError:
		reason = frappe.get_message_log()[-1].message
		frappe.clear_messages()
		frappe.throw(
			_("{0}: {1}").format(frappe.bold(escape_html(week.title)), reason), title=_("Nothing Was Copied")
		)
	# Such as lines of the schedule that are on no day of the camp week. The first one said it too.
	frappe.clear_messages()
	return copy.name


def move(week: Document, days: int) -> None:
	"""Move every day in *week* and in its tables by *days*. The time of the day stays."""
	for row in (week, *week.get_all_children()):
		for field in row.meta.fields:
			if field.fieldtype in DAY_TYPES and (value := row.get(field.fieldname)):
				row.set(field.fieldname, DAY_TYPES[field.fieldtype](value) + timedelta(days=days))
