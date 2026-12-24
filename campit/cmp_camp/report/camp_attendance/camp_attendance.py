# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""On which days of one camp week each camper was at camp, by the check-ins of the gate, until today."""

from datetime import date, datetime, time, timedelta

import frappe
from frappe import _
from frappe.utils import format_date, getdate

from campit.cmp_camp.on_site import get_stays
from campit.cmp_camp.reports import get_registrations, get_sessions, set_link_titles
from campit.cmp_camp.seats import CONFIRMED


def execute(filters: dict | None = None):
	filters = filters or {}
	# One camp week: the chosen one, or else the next.
	sessions = dict(list(get_sessions(filters.get("session")).items())[:1])
	days = get_days(*sessions.values())
	campers = get_registrations(sessions, ["cabin"], CONFIRMED, is_staff=0)
	data = get_rows(campers, days)
	columns = get_columns(days)
	set_link_titles(columns, data)
	return columns, data


def get_days(session: frappe._dict | None = None) -> list[date]:
	"""The days of *session* that have begun."""
	if not session:
		return []
	first, last = getdate(session.start_date), min(getdate(session.end_date), getdate())
	return [first + timedelta(days=number) for number in range((last - first).days + 1)]


def get_columns(days: list[date]) -> list[dict]:
	return [
		{
			"fieldname": "attendee",
			"label": _("Name"),
			"fieldtype": "Link",
			"options": "Cmp Person",
			"width": 180,
		},
		{
			"fieldname": "cabin",
			"label": _("Cabin"),
			"fieldtype": "Link",
			"options": "Cmp Cabin",
			"width": 120,
		},
		*(
			{
				"fieldname": f"day_{number}",
				"label": format_date(day, "EEE d MMM"),
				"fieldtype": "Int",
				"width": 90,
			}
			for number, day in enumerate(days)
		),
		{"fieldname": "days", "label": _("Days at Camp"), "fieldtype": "Int", "width": 110},
	]


def get_rows(campers: list, days: list[date]) -> list[dict]:
	"""1 for each day with a check-in, so that the total row counts the campers of the day."""
	stays = {}
	if days:
		for stay in get_stays([camper.name for camper in campers], datetime.combine(days[0], time.min)):
			stays.setdefault(stay.registration, []).append(stay)
	rows = []
	for camper in campers:
		here = [was_here(stays.get(camper.name, []), day) for day in days]
		rows.append(
			{
				"attendee": camper.attendee,
				"cabin": camper.cabin,
				**{f"day_{number}": 1 for number, was in enumerate(here) if was},
				"days": sum(here),
			}
		)
	return rows


def was_here(stays: list[frappe._dict], day: date) -> bool:
	start = datetime.combine(day, time.min)
	end = start + timedelta(days=1)
	return any(stay.start < end and (not stay.until or stay.until > start) for stay in stays)
