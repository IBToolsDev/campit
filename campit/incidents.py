# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The screen Report of the staff app (/camp/staff/report), which everyone on duty has, in every job.

It takes a report and never gives one back: not to a counselor or a gate volunteer, and not to whoever sent it.
"""

from datetime import datetime

import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime

from campit.cmp_camp.alarms import tell_managers
from campit.cmp_camp.doctype.cmp_incident.cmp_incident import INCIDENT
from campit.cmp_staff.duty import JOBS, check_duty, refuse_camper
from campit.office_notices import tell_of_new_incident
from campit.orders import insert_once, retry_when_busy
from campit.sealed import sealed_request
from campit.staff_app import get_own_campers

URGENT = "Urgent"
FIELDS = ("incident_type", "severity", "area", "narrative", "action_taken")
ROLES = ("Involved", "Witness")


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def report_incident(values: str | dict, people: str | list, send_key: str) -> None:
	"""Store what someone on duty reports. *values* has incident_type, severity, occurred_on, area, narrative,
	action_taken, is_confidential and event, the camp week. *people* are {registration, role} for a camper of the
	reporter's own cabin, or {person_name, role} for everybody else.
	"""
	weeks = check_duty(*JOBS)
	values = frappe._dict(frappe.parse_json(values) or {})
	rows, event = read_people(frappe.parse_json(people) or [], weeks)
	names = [week.name for week in weeks]
	if values.event in names:
		event = values.event
	elif not event and len(names) == 1:
		[event] = names
	save_report(
		send_key,
		**{field: values.get(field) for field in FIELDS},
		occurred_on=read_time(values.occurred_on),
		is_confidential=int(bool(values.is_confidential)),
		event=event,
		persons=rows,
	)


def read_people(people: list[dict], weeks: list[frappe._dict]) -> tuple[list[dict], str | None]:
	"""The rows of the incident, and the camp week of the first camper among them."""
	own = {registration: week.name for week in weeks for registration in get_own_campers(week)}
	rows, events = [], []
	for person in people:
		someone = frappe._dict(person)
		role = someone.role if someone.role in ROLES else ROLES[0]
		if not someone.registration:
			rows.append({"person_name": someone.person_name, "role": role})
		elif someone.registration in own:
			attendee = frappe.db.get_value("Cmp Registration", someone.registration, "attendee")
			rows.append({"person": attendee, "role": role})
			events.append(own[someone.registration])
		else:
			refuse_camper()
	return rows, events[0] if events else None


def read_time(moment: str | None) -> datetime:
	"""When it happened: now, unless the reporter names an earlier time."""
	now = now_datetime()
	if not moment:
		return now
	moment = get_datetime(moment)
	if moment > now:
		frappe.throw(_("Choose a time that is not in the future."))
	return moment


def save_report(send_key: str, **values) -> None:
	"""Store an incident and tell whoever must know. The same *send_key* stores one and tells once."""
	incident = frappe.get_doc({"doctype": INCIDENT, **values})
	# The incident itself tells Camp Safeguarding.
	if not insert_once(incident, send_key) or incident.is_confidential:
		return
	if incident.severity == URGENT:
		tell_managers()
	else:
		tell_of_new_incident()
