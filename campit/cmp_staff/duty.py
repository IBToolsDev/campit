# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may work in the staff app (/camp/staff) at this moment, in which job and in which camp weeks.

Each method of the staff app asks `check_duty` before it reads or writes anything, and a write first takes its locks.
A tab that does not show protects nothing. Nothing here is kept between two requests, so a check that ends, a place
that is cancelled, a new restriction and a role that is taken away all stop the next one.

A counselor needs a confirmed place on the staff and no role. The three other jobs go by a role. A Gate volunteer
needs every check of All Staff. A nurse and a Camp Manager go on without one, because a child must get their medicine
and someone must keep the camp safe, but a background check with the result Not Cleared stops everyone.
"""

from typing import NoReturn

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import add_days, get_fullname, getdate, nowdate
from frappe.utils.user import get_users_with_role

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE
from campit.cmp_camp.household import get_person
from campit.cmp_camp.on_site import CHECK_IN, is_day_session
from campit.cmp_camp.pickup import get_restricted_children
from campit.cmp_camp.staff import get_staff_registrations
from campit.cmp_staff.clearance import (
	CALL_THE_CAMP,
	get_check_states,
	get_cleared,
	get_required_types,
	is_cleared,
)
from campit.cmp_staff.doctype.cmp_background_check_type.cmp_background_check_type import BACKGROUND_CHECK
from campit.roles import GATE_ROLE

COUNSELOR, GATE, NURSE, DIRECTOR = JOBS = ("Counselor", "Gate", "Nurse", "Director")
MANAGER_ROLE, HEALTH_ROLE = "Camp Manager", "Camp Health"
ROLES = {GATE: {GATE_ROLE, MANAGER_ROLE}, NURSE: {HEALTH_ROLE}, DIRECTOR: {MANAGER_ROLE}}
# The office pages show them every child, and a nurse who misses one without a word is the greater danger.
SEE_EVERYONE = {MANAGER_ROLE, HEALTH_ROLE, "Camp Safeguarding"}


def check_duty(*jobs: str) -> list[frappe._dict]:
	"""The camp weeks in which the signed-in user does one of *jobs* now, or a refusal when there are none.

	Each has name, title, session_type, start_date, end_date and has_nights, and for a Counselor the registration,
	selection and cabin of their own place. A camp week of several jobs comes once, as the first of *jobs* gives it.
	"""
	duties = [get_duty(job) for job in jobs]
	weeks = {}
	for week in (week for found, _is_held_back in duties for week in found):
		weeks.setdefault(week.name, week)
	if weeks:
		return list(weeks.values())
	refuse_duty(any(is_held_back for _weeks, is_held_back in duties))


def refuse_duty(is_held_back: bool) -> NoReturn:
	"""The refusal for somebody who does not have the job now, or whom their staff checks keep from it."""
	message = _("This is not open to you right now. Please ask the camp office.")
	frappe.throw(get_checks_message() if is_held_back else message, frappe.PermissionError)


def get_jobs() -> list[str]:
	"""The jobs of the signed-in user that `check_duty` lets them do now, in the order of JOBS."""
	return [job for job in JOBS if get_duty(job)[0]]


def get_duty(job: str) -> tuple[list[frappe._dict], bool]:
	"""The camp weeks in which the signed-in user does *job* now, and whether their staff checks keep them from more."""
	person = get_person(frappe.session.user)
	roles = get_current_roles()
	if job == COUNSELOR:
		weeks = get_own_weeks(person) if person else []
	else:
		weeks = get_running_weeks() if has_job(job, roles) else []

	if not weeks or has_refused_check(person):
		cleared = []
	elif job == COUNSELOR:
		cleared = [week for week in weeks if is_cleared(person, week.selection, week.end_date)]
	elif job == GATE and MANAGER_ROLE not in roles:
		cleared = weeks if is_cleared(person, None, nowdate()) else []
	else:
		cleared = weeks
	return cleared, len(cleared) < len(weeks)


def get_checks_message() -> str:
	"""All that someone reads whom a staff check keeps from work: never which one, and never why."""
	return _("Your staff checks are not complete. Please ask the camp office.")


def get_current_roles() -> set[str]:
	"""The roles of the signed-in user as they are stored. Frappe empties its cache of them before a change is stored,
	so for a moment another request can put the old ones back there.
	"""
	user = frappe.session.user
	if user == "Administrator":
		return set(frappe.get_roles(user))
	HasRole = DocType("Has Role")
	mine = (HasRole.parenttype == "User") & (HasRole.parent == user)
	return set(frappe.qb.from_(HasRole).select(HasRole.role).where(mine).run(pluck=True))


def has_job(job: str, roles: set[str]) -> bool:
	if job == NURSE and not is_health_center_on():
		return False
	return not ROLES[job].isdisjoint(roles)


def is_health_center_on() -> bool:
	return bool(frappe.get_cached_doc("Cmp Settings").enable_health_center)


def require_health_center() -> None:
	"""Refuse a print or a report of the health center while the camp has none."""
	if not is_health_center_on():
		frappe.throw(_("This camp does not use the health center. A camp manager can turn it on."))


def has_refused_check(person: str | None) -> bool:
	"""True after a background check with the result Not Cleared, which keeps *person* from every job."""
	return bool(person) and any(
		row.kind == BACKGROUND_CHECK and row.state == CALL_THE_CAMP
		for row in get_check_states(person, None, nowdate())
	)


def get_own_weeks(person: str) -> list[frappe._dict]:
	"""The camp weeks with a confirmed place of *person* on the staff, from the day before the first day to the last."""
	today = getdate()
	places = get_staff_registrations(
		{
			"attendee": person,
			"event.start_date": ("<=", add_days(today, 1)),
			"event.end_date": (">=", today),
		}
	)
	cabins = frappe.get_all(
		"Cmp Registration",
		filters={"name": ("in", [place.name for place in places])},
		fields=["name", "cabin"],
	)
	cabins = {row.name: row.cabin for row in cabins}
	weeks = {week.name: week for week in get_weeks({"name": ("in", [place.event for place in places])})}
	return [
		weeks[place.event]
		.copy()
		.update(registration=place.name, selection=place.selection, cabin=cabins[place.name])
		for place in places
	]


def get_running_weeks() -> list[frappe._dict]:
	"""The camp weeks from the day before their first day to the last, and those in which someone is still here."""
	today = getdate()
	running = {"start_date": ("<=", add_days(today, 1)), "end_date": (">=", today)}
	names = frappe.get_all("Cmp Session", filters=running, pluck="name")
	names += frappe.get_all(CHECK_IN, filters={"status": ON_SITE}, pluck="event", distinct=True)
	return get_weeks({"name": ("in", names)})


def get_weeks(filters: dict) -> list[frappe._dict]:
	fields = ["name", "title", "session_type", "start_date", "end_date"]
	weeks = frappe.get_all("Cmp Session", filters=filters, fields=fields, order_by="start_date, title, name")
	return [
		week.update(has_nights=not is_day_session(week), registration=None, selection=None, cabin=None)
		for week in weeks
	]


def can_see(person: str) -> bool:
	"""True unless an active pickup restriction keeps the signed-in user from the child *person*."""
	return person not in get_hidden_children()


def get_hidden_children() -> set[str]:
	"""The children whom no screen of a Counselor or of the Gate may show to the signed-in user."""
	return get_own_restricted_children() if SEE_EVERYONE.isdisjoint(get_current_roles()) else set()


def get_own_restricted_children() -> set[str]:
	"""The children whom the signed-in user must not collect. A Camp Manager and a nurse see them all the same."""
	user = frappe.session.user
	return get_restricted_children(get_person(user), get_fullname(user))


def refuse_camper() -> NoReturn:
	"""The refusal for a camper whom the user may not see, in the words for one who does not exist."""
	frappe.throw(_("We can't find this camper."), frappe.PermissionError)


def get_uncleared_staff(sessions: list[str]) -> list[frappe._dict]:
	"""Whose staff checks are not complete, of the staff of the camp weeks *sessions* and of the nurses:
	{person_name, position, event}. For a Camp Manager, and never which check it is.
	"""
	if not sessions:
		return []
	places = get_staff_registrations({"event": ("in", sessions)})
	cleared = get_cleared(places)
	found = [
		frappe._dict(person_name=place.attendee_name, position=place.selection, event=place.event)
		for place in places
		if not cleared[place.name]
	]
	placed = {place.attendee for place in places}
	for user in get_users_with_role(HEALTH_ROLE) if is_health_center_on() else []:
		person = get_person(user)
		if person not in placed and lacks_check(person):
			name = frappe.db.get_value("Cmp Person", person, "full_name") if person else get_fullname(user)
			found.append(frappe._dict(person_name=name, position=_("Nurse"), event=None))
	return found


def lacks_check(person: str | None) -> bool:
	"""True for a nurse or a Camp Manager without every check of All Staff, also when nobody knows who they are."""
	return bool(get_required_types(None)) if not person else not is_cleared(person, None, nowdate())
