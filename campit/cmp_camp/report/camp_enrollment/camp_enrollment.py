# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How many campers come to each camp week, by selection, gender and grade."""

from collections import Counter

from frappe import _

from campit.cmp_camp.derived import FINAL_GRADE, GRADUATED, KINDERGARTEN
from campit.cmp_camp.reports import (
	get_camp_grade,
	get_people,
	get_registrations,
	get_sessions,
	set_link_titles,
)
from campit.cmp_camp.seats import CONFIRMED, PENDING, WAITLISTED

STATUSES = (CONFIRMED, PENDING, WAITLISTED)
GRADES = [KINDERGARTEN, *(f"Grade {number}" for number in range(1, FINAL_GRADE + 1)), GRADUATED]


def execute(filters: dict | None = None):
	sessions = get_sessions((filters or {}).get("session"))
	data = get_rows(sessions, get_registrations(sessions, [], is_staff=0))
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data, None, get_chart(sessions, data)


def get_columns() -> list[dict]:
	columns = [
		{"fieldname": "session", "label": _("Camp Week"), "fieldtype": "Link", "options": "Cmp Session"},
		{"fieldname": "selection", "label": _("Selection"), "fieldtype": "Data"},
		{"fieldname": "gender", "label": _("Gender"), "fieldtype": "Data"},
		{"fieldname": "grade", "label": _("Grade"), "fieldtype": "Data"},
	]
	counts = [(status.lower(), _(status)) for status in STATUSES] + [("total", _("Total"))]
	columns += [{"fieldname": name, "label": label, "fieldtype": "Int"} for name, label in counts]
	return [column | {"width": 200 if column["fieldname"] == "session" else 120} for column in columns]


def get_rows(sessions: dict, registrations: list) -> list[dict]:
	people = get_people(registrations)
	counts = {}
	for row in registrations:
		person = people[row.attendee]
		key = (row.event, row.selection, person.gender, get_camp_grade(person, sessions[row.event]))
		counts.setdefault(key, Counter())[row.status] += 1

	order = list(sessions)
	keys = sorted(
		counts,
		key=lambda key: (
			order.index(key[0]),
			key[1] or "",
			key[2] or "",
			GRADES.index(key[3]) if key[3] in GRADES else len(GRADES),
		),
	)
	return [
		{
			**dict(zip(("session", "selection", "gender", "grade"), key, strict=True)),
			**{status.lower(): counts[key][status] for status in STATUSES},
			"total": counts[key].total(),
		}
		for key in keys
	]


def get_chart(sessions: dict, data: list[dict]) -> dict:
	"""The campers of each camp week, stacked by status. The Camp workspace shows it too."""
	totals = {name: Counter() for name in sessions}
	for row in data:
		totals[row["session"]].update({status: row[status.lower()] for status in STATUSES})
	return {
		"data": {
			"labels": [session.title for session in sessions.values()],
			"datasets": [
				{"name": _(status), "values": [totals[name][status] for name in sessions]}
				for status in STATUSES
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
	}
