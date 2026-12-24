# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may register for a camp week. Each refusal is a sentence that the family can read, as plain text.

Age and grade count on the first day. A camper is in the grade of three months later, so a summer camp goes by
the grade that starts after the summer, and a winter camp by the grade of that winter.

An adult is a camper only where the camp says so: in a family camp, a weekend or a retreat, or where the ages of
the camp week allow it.

Nobody registers for a staff selection. The office places the staff (campit/cmp_camp/staff.py), and none of these
rules holds there but `get_staff_refusal`.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import datetime, time

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_months, cint, get_datetime, get_time, getdate, now_datetime

from campit.cmp_camp.derived import ADULT, get_age, get_grade
from campit.cmp_camp.seats import CANCELLED, get_claims, is_full, is_staff_selection

SUMMER_MONTHS = 3
# Session types for children, unless the camp week sets its own ages.
CHILDREN_ONLY = ("Resident Week", "Day Camp Week", "Day")
MIDDAY = time(12)
CAMPER_FIELDS = ("first_name", "gender", "birth_date", "graduation_year", "life_stage")


def is_open_for_sign_up(session: str | Document) -> bool:
	"""True while families can register for *session* themselves.

	With no Registration Closes, that ends when the camp week starts.
	"""
	session = get_session(session)
	now = now_datetime()
	close_on = session.sign_ups_close_on
	closes = get_datetime(close_on) if close_on else get_times(session)[0]
	return bool(
		session.publish
		and session.allow_sign_ups
		and getdate(session.end_date) >= getdate(now)
		and (not session.sign_ups_open_on or get_datetime(session.sign_ups_open_on) <= now)
		and now < closes
	)


def get_refusal(person: str, session: str | Document) -> str | None:
	"""Why *person* cannot register for *session*, or None. Whether registration is open is another question."""
	session = get_session(session)
	refusal = get_double_booking(person, session)
	if refusal or get_fitting_selections(person, session):
		return refusal
	return get_misfit(get_camper(person), session, None)


def get_offered(session: Document, is_staff: bool = False) -> list[str]:
	"""The selections of *session* for its campers, or for its staff. A camp week can have none of them."""
	return [row.selection for row in session.selections if bool(row.is_staff) == bool(is_staff)]


def get_fitting_selections(person: str, session: str | Document) -> list[str]:
	"""The selections of *session* that *person* may choose as a camper."""
	session, camper = get_session(session), get_camper(person)
	return [selection for selection in get_offered(session) if not get_misfit(camper, session, selection)]


def get_camper(person: str) -> frappe._dict:
	"""What the rules ask about *person*."""
	return frappe.db.get_value("Cmp Person", person, CAMPER_FIELDS, as_dict=True)


def can_fit(camper: frappe._dict, session: Document) -> bool:
	"""Whether *camper* may fit *session*, as far as the camp knows them. A birth date or a grade that `get_misfit` would
	ask for first keeps nobody away.
	"""
	is_age_missing = not camper.birth_date and (cint(session.min_age) or cint(session.max_age))
	return not (
		get_gender_misfit(camper, session)
		or (not is_age_missing and get_age_misfit(camper, session))
		or (camper.graduation_year and get_grade_misfit(camper, session))
	)


def get_misfit(camper: frappe._dict, session: Document, selection: str | None) -> str | None:
	"""Why *camper* does not fit *selection* of *session*, or None. The limits of campers do not hold for staff."""
	if is_staff_selection(session, selection):
		return None
	return (
		get_gender_misfit(camper, session)
		or get_age_misfit(camper, session)
		or get_grade_misfit(camper, session)
	)


def get_gender_misfit(camper: frappe._dict, session: Document) -> str | None:
	"""An Unverified gender is no misfit: the office finds out and approves."""
	if session.gender == "Female" and camper.gender == "Male":
		return _("This camp week is for girls and women, so {0} cannot come.").format(camper.first_name)
	if session.gender == "Male" and camper.gender == "Female":
		return _("This camp week is for boys and men, so {0} cannot come.").format(camper.first_name)
	return None


def get_age_misfit(camper: frappe._dict, session: Document) -> str | None:
	low, high = cint(session.min_age), cint(session.max_age)
	if not (low or high):
		has_grades = session.min_grade or session.max_grade
		if camper.life_stage == ADULT and (has_grades or session.session_type in CHILDREN_ONLY):
			return _("{0} is an adult, and this camp week is for children.").format(camper.first_name)
		return None

	if low and high:
		ages = _("{0} to {1}").format(low, high)
	else:
		ages = _("{0} and older").format(low) if low else _("{0} and younger").format(high)
	age = get_age(camper.birth_date, session.start_date)
	if age is None:
		return _("Add the birth date of {0} first. This camp week is for ages {1}.").format(
			camper.first_name, ages
		)
	if age < low or (high and age > high):
		return _("{0} will be {1} years old on the first day, and this camp week is for ages {2}.").format(
			camper.first_name, age, ages
		)
	return None


def get_grade_misfit(camper: frappe._dict, session: Document) -> str | None:
	low, high = session.min_grade, session.max_grade
	if not (low or high):
		return None

	if low and high:
		grades = _("{0} to {1}").format(_(low), _(high))
	else:
		grades = _("{0} and up").format(_(low)) if low else _("{0} and below").format(_(high))
	if not camper.graduation_year:
		return _("Add the school grade of {0} first. This camp week is for {1}.").format(
			camper.first_name, grades
		)

	order = frappe.get_meta("Cmp Session").get_field("min_grade").options.split("\n")
	grade = get_grade(camper.graduation_year, add_months(session.start_date, SUMMER_MONTHS))
	if not grade:
		return _("{0} will not be in school yet, and this camp week is for {1}.").format(
			camper.first_name, grades
		)
	if grade not in order:
		return _("{0} will have finished school, and this camp week is for {1}.").format(
			camper.first_name, grades
		)
	if order.index(grade) < order.index(low or order[1]) or order.index(grade) > order.index(
		high or order[-1]
	):
		return _("{0} will be in {1}, and this camp week is for {2}.").format(
			camper.first_name, _(grade), grades
		)
	return None


def get_staff_refusal(
	person: str,
	session: Document,
	position: str | None,
	taken: Counter,
	exclude: str | None = None,
	for_update: bool = False,
) -> str | None:
	"""Why *person* cannot serve as *position* in *session*, of which the others take *taken*, or None.

	The sentence names the camp week, because the office asks for several at once. Another camp week on the same
	days is no reason: a cook can serve two of them.
	"""
	if not is_staff_selection(session, position):
		return _("{0} has no position {1}.").format(session.title, position)
	if getdate(session.end_date) < getdate():
		return _("{0} is over.").format(session.title)
	if session.name in get_events(person, exclude, for_update):
		full_name = frappe.db.get_value("Cmp Person", person, "full_name")
		return _("{0} is registered for {1} already.").format(full_name, session.title)
	if is_full(session, get_claims(session, position, None), taken):
		return _("{0} has no free place for {1}.").format(session.title, position)
	return None


def get_double_booking(
	person: str,
	session: Document,
	exclude: str | None = None,
	for_update: bool = False,
	for_family: bool = False,
) -> str | None:
	"""Why *person* cannot be at *session* too: another registration that is not cancelled, for the same days.

	It names no other camp week and no other household, because a child can be in two. *for_family* says no more of
	a place on the staff than that the camp knows why: the parents of a grown child do not see it. *for_update* is
	for a check under `seats.lock_sessions`.
	"""
	events = get_events(person, exclude, for_update)
	if not events:
		return None
	overlaps = [other.name for other in get_overlaps(session, events)]
	if not overlaps:
		return None

	first_name = frappe.db.get_value("Cmp Person", person, "first_name")
	if for_family and any(events[event] for event in overlaps):
		return _("{0} cannot be registered for these days. Please call the camp.").format(first_name)
	if session.name in overlaps:
		return _("{0} is registered for this camp week already.").format(first_name)
	return _("{0} is registered for another camp week on these days already.").format(first_name)


def get_events(person: str, exclude: str | None = None, for_update: bool = False) -> dict[str, bool]:
	"""{camp week: whether they are on its staff} of the registrations of *person* that are not cancelled."""
	rows = frappe.db.get_values(
		"Cmp Registration",
		{"attendee": person, "status": ("!=", CANCELLED), "name": ("!=", exclude or "")},
		["event", "is_staff"],
		order_by="name asc",
		for_update=for_update,
	)
	return {event: bool(is_staff) for event, is_staff in rows}


def get_overlaps(session: Document, events: Iterable[str]) -> list[frappe._dict]:
	"""Those of the camp weeks *events* that are on the days of *session*, with their titles. *session* can be one."""
	fields = ["name", "title", "start_date", "start_time", "end_date", "end_time"]
	others = frappe.get_all("Cmp Session", filters={"name": ("in", list(events))}, fields=fields)
	return [other for other in others if other.name == session.name or is_same_time(session, other)]


def is_same_time(session: Document | frappe._dict, other: Document | frappe._dict) -> bool:
	"""Whether nobody can be at both camp weeks."""
	(start, end), (other_start, other_end) = get_times(session), get_times(other)
	return start < other_end and other_start < end


def get_times(session: Document | frappe._dict) -> tuple[datetime, datetime]:
	"""When *session* starts and ends.

	With no times set, a camp of one day lasts the whole day, and a longer one starts and ends at midday. So a
	camper can go home from one week and start the next on the same day.
	"""
	start, end = getdate(session.start_date), getdate(session.end_date or session.start_date)
	is_one_day = start == end
	return (
		datetime.combine(start, get_time(session.start_time or (time.min if is_one_day else MIDDAY))),
		datetime.combine(end, get_time(session.end_time or (time.max if is_one_day else MIDDAY))),
	)


def get_session(session: str | Document) -> Document:
	return frappe.get_cached_doc("Cmp Session", session) if isinstance(session, str) else session
