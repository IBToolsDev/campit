# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Campers who have a birthday while they are at camp."""

from datetime import date, timedelta

from frappe import _
from frappe.utils import getdate

from campit.cmp_camp.derived import get_age
from campit.cmp_camp.reports import get_people, get_registrations, get_sessions, set_link_titles
from campit.cmp_camp.seats import CONFIRMED, PENDING


def execute(filters: dict | None = None):
	sessions = get_sessions((filters or {}).get("session"))
	data = get_rows(sessions, get_registrations(sessions, [], (CONFIRMED, PENDING), is_staff=0))
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	columns = [
		("birthday", _("Birthday"), "Date", None, 120),
		("attendee", _("Camper"), "Link", "Cmp Person", 180),
		("age", _("Turns"), "Int", None, 70),
		("session", _("Camp Week"), "Link", "Cmp Session", 200),
		("selection", _("Selection"), "Data", None, 100),
	]
	keys = ("fieldname", "label", "fieldtype", "options", "width")
	return [dict(zip(keys, column, strict=True)) for column in columns]


def get_rows(sessions: dict, registrations: list) -> list[dict]:
	people = get_people(registrations)
	rows = []
	for row in registrations:
		session, birth_date = sessions[row.event], people[row.attendee].birth_date
		if birth_date and (day := get_birthday(getdate(birth_date), session)):
			rows.append(
				{
					"birthday": day,
					"attendee": row.attendee,
					"age": get_age(birth_date, day),
					"session": row.event,
					"selection": row.selection,
				}
			)
	return sorted(rows, key=lambda row: row["birthday"])


def get_birthday(birth_date: date, session: dict) -> date | None:
	"""The day of *session* on which someone born on *birth_date* has a birthday, or None."""
	day, last = getdate(session.start_date), getdate(session.end_date)
	while day <= last:
		if get_age(birth_date, day) != get_age(birth_date, day - timedelta(days=1)):
			return day
		day += timedelta(days=1)
	return None
