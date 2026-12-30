# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The shell of the staff app at /camp/staff (frontend/src/pages/staff/): which jobs the signed-in user has now, the way
in from the family app, and the photo of a camper.

Each tab has its methods in a file of its own. All of them ask `duty.check_duty` first.
"""

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime

from campit.cmp_camp.eligibility import MIDDAY
from campit.cmp_camp.household import get_person
from campit.cmp_camp.on_site import is_day_session
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.after_camp import count_still_open
from campit.cmp_staff.duty import (
	COUNSELOR,
	DIRECTOR,
	GATE,
	JOBS,
	NURSE,
	get_checks_message,
	get_current_roles,
	get_duty,
	get_hidden_children,
	lacks_check,
	refuse_camper,
)
from campit.photos import send_photo
from campit.roles import FAMILY_ROLE
from campit.sealed import sealed_request

# Whoever has one of these and not the role of a family opens the web app to work.
WORK_ROLES = {"Camp Manager", "Camp Health", "Camp Gate", "Camp Staff"}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_staff_app() -> dict:
	"""What the staff app shows around its tabs, for the signed-in user: {jobs, sessions, message, cabin_label,
	gate_opens_on, still_open}.

	`jobs` are those that they have now, `sessions` is {job: its camp weeks}, and `message` is what they read about their
	own staff checks, or None. A nurse and a Camp Manager work on without a check, and read here that one is missing.
	`still_open` counts what waits for the nurse from a camp week that is over, also when no other week runs.
	"""
	duties = {job: get_duty(job) for job in JOBS}
	sessions = {job: weeks for job, (weeks, _is_held_back) in duties.items() if weeks}
	is_incomplete = any(is_held_back for _weeks, is_held_back in duties.values()) or (
		not sessions.keys().isdisjoint((NURSE, DIRECTOR)) and lacks_check(get_person(frappe.session.user))
	)
	return {
		"jobs": list(sessions),
		"sessions": sessions,
		"message": get_checks_message() if is_incomplete else None,
		"cabin_label": frappe.get_cached_doc("Cmp Settings").cabin_label or _("Cabin"),
		"gate_opens_on": get_gate_tab(sessions.get(GATE, [])),
		"still_open": count_still_open(),
	}


def get_gate_tab(weeks: list[frappe._dict]) -> str:
	"""Where the Gate opens now: "arrive" or "depart".

	A day camp comes before midday and goes after it. A camp week with nights goes on its last day, until midday when the
	next one comes on the same day.
	"""
	now = now_datetime()
	today = getdate(now)
	nights = [week for week in weeks if not is_day_session(week)]
	goes_today = any(week.end_date == today for week in nights)
	if now.time() < MIDDAY:
		return "depart" if goes_today else "arrive"
	if any(week.start_date == today for week in nights):
		return "arrive"
	has_day_camp = any(is_day_session(week) and week.start_date <= today <= week.end_date for week in weeks)
	return "depart" if goes_today or has_day_camp else "arrive"


def get_way_in() -> dict:
	"""For the page of the web app: whether it links to the staff app, whether it starts there, and whether the user has a
	family in it. Someone without one starts where their work is.
	"""
	app = get_staff_app()
	person = get_person(frappe.session.user)
	has_family = bool(person and frappe.db.get_value("Cmp Person", person, "family"))
	has_work = bool(app["jobs"] or app["message"] or app["still_open"])
	roles = get_current_roles()
	only_works = FAMILY_ROLE not in roles and not WORK_ROLES.isdisjoint(roles)
	return {
		"has_family": has_family,
		"has_staff_app": has_work,
		"starts_in_staff_app": not has_family and (has_work or only_works),
	}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_camper_photo(person: str) -> None:
	"""The photo of a camper or a staff member, for whoever sees this person in one of their jobs."""
	if not is_shown(person):
		refuse_camper()
	send_photo(frappe.db.get_value("Cmp Person", person, "photo"))


def is_shown(person: str) -> bool:
	"""True when a screen of one of the user's jobs shows *person*.

	A counselor sees the confirmed campers of their camp week, because whoever writes down the swim levels has no
	cabin. The other jobs see everyone who registered for it.
	"""
	if person in get_hidden_children():
		return False
	if weeks := get_duty(COUNSELOR)[0]:
		camper = {"attendee": person, "event": ("in", get_names(weeks)), "is_staff": 0, "status": CONFIRMED}
		if frappe.db.exists("Cmp Registration", camper):
			return True
	weeks = {name for job in (GATE, NURSE, DIRECTOR) for name in get_names(get_duty(job)[0])}
	return bool(
		weeks and frappe.db.exists("Cmp Registration", {"attendee": person, "event": ("in", list(weeks))})
	)


def get_names(weeks: list[frappe._dict]) -> list[str]:
	return [week.name for week in weeks]


def get_own_campers(week: frappe._dict) -> list[str]:
	"""The registrations of the campers in the counselor's own cabin, for one of the weeks of `check_duty`.

	It leaves out a child from whom a pickup restriction keeps the user. Nobody without a cabin has a camper.
	"""
	if not week.cabin:
		return []
	own = {"event": week.name, "cabin": week.cabin, "is_staff": 0, "status": CONFIRMED}
	campers = frappe.get_all(
		"Cmp Registration", filters=own, fields=["name", "attendee"], order_by="attendee_name, name"
	)
	hidden = get_hidden_children()
	return [camper.name for camper in campers if camper.attendee not in hidden]
