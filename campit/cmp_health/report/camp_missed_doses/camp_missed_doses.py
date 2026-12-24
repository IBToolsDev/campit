# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The doses that nobody gave: written as Missed, or an hour late without a word. Of a chosen camp week or, without one,
of the last seven days.
"""

from datetime import datetime, time

import frappe
from frappe import _
from frappe.utils import add_days, format_time, getdate, now_datetime

from campit.cmp_camp.reports import get_sessions, set_link_titles
from campit.cmp_health.passes import get_label, get_missed
from campit.cmp_health.reports import make_columns
from campit.cmp_staff.duty import require_health_center

DAYS = 7


def execute(filters: dict | None = None):
	frappe.only_for("Camp Health")
	require_health_center()
	filters = frappe._dict(filters or {})
	data = [
		{
			"day": slot.day,
			"pass_time": get_label(slot.pass_time),
			"time": format_time(slot.due_on, "HH:mm"),
			"cabin": slot.cabin,
			"person": slot.person,
			"medicine": slot.medicine.medication_name,
			"dose": slot.medicine.dose,
			"status": _("Missed") if slot.dose else _("Nobody recorded it"),
			"why": slot.dose and (slot.dose.correction_reason or slot.dose.reason or slot.dose.notes),
			"record": slot.dose and slot.dose.name,
		}
		for slot in get_missed(*get_period(filters), [filters.session] if filters.session else None)
	]
	data.reverse()
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	return make_columns(
		[
			("day", _("Day"), "Date", None, 110),
			("pass_time", _("Pass"), "Data", None, 110),
			("time", _("Time"), "Data", None, 80),
			("cabin", _("Cabin"), "Link", "Cmp Cabin", 120),
			("person", _("Name"), "Link", "Cmp Person", 170),
			("medicine", _("Medicine"), "Data", None, 200),
			("dose", _("Dose"), "Data", None, 120),
			("status", _("Status"), "Data", None, 160),
			("why", _("Why"), "Data", None, 240),
			("record", _("Record"), "Link", "Cmp Medication Dose", 130),
		]
	)


def get_period(filters: frappe._dict) -> tuple[datetime, datetime]:
	week = get_sessions(filters.session).get(filters.session) if filters.session else None
	first = filters.from_date or (week.start_date if week else add_days(getdate(), -DAYS))
	until = datetime.combine(getdate(filters.to_date), time.max) if filters.to_date else now_datetime()
	return datetime.combine(getdate(first), time.min), min(until, now_datetime())
