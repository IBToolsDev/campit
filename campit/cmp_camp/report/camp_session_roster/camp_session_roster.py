# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who comes to one camp week, with the parent or guardian to call and what is still missing: the campers, and then the
staff with their position.
"""

import frappe
from frappe import _
from frappe.utils import getdate

from campit.cmp_camp.derived import get_age
from campit.cmp_camp.readiness import get_missing_names
from campit.cmp_camp.reports import (
	get_camp_grade,
	get_people,
	get_registrations,
	get_sessions,
	set_link_titles,
)
from campit.cmp_camp.seats import CONFIRMED


def execute(filters: dict | None = None):
	filters = filters or {}
	# One camp week: the chosen one, or else the next.
	sessions = dict(list(get_sessions(filters.get("session")).items())[:1])
	registrations = get_registrations(
		sessions,
		[
			"registrant_name",
			"phone",
			"email",
			"roommate_request",
			"organization",
			"is_staff",
			"missing_items",
		],
		filters.get("status") or CONFIRMED,
	)
	data = get_rows(sessions, sorted(registrations, key=lambda row: row.is_staff))
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	columns = [
		("attendee", _("Name"), "Link", "Cmp Person", 180),
		("selection", _("Selection"), "Data", None, 100),
		("status", _("Status"), "Data", None, 100),
		("gender", _("Gender"), "Data", None, 80),
		("age", _("Age"), "Int", None, 60),
		("grade", _("Grade"), "Data", None, 100),
		("guardian", _("Parent or Guardian"), "Data", None, 160),
		("phone", _("Phone"), "Data", "Phone", 130),
		("email", _("Email"), "Data", "Email", 200),
		("missing_items", _("Still Missing"), "Data", None, 200),
		("extras", _("Extras"), "Data", None, 150),
		("roommate_request", _("Would Like to Stay With"), "Data", None, 180),
		("organization", _("Church or Group"), "Link", "Cmp Organization", 150),
		("registration", _("Registration"), "Link", "Cmp Registration", 130),
	]
	keys = ("fieldname", "label", "fieldtype", "options", "width")
	return [dict(zip(keys, column, strict=True)) for column in columns]


def get_rows(sessions: dict, registrations: list) -> list[dict]:
	people, extras = get_people(registrations), get_extras(registrations)
	rows = []
	for row in registrations:
		session, person = sessions[row.event], people[row.attendee]
		rows.append(
			{
				"attendee": row.attendee,
				"selection": row.selection,
				"status": _(row.status),
				"gender": person.gender,
				"age": get_age(person.birth_date, getdate(session.start_date)),
				"grade": get_camp_grade(person, session),
				"guardian": row.registrant_name,
				"phone": row.phone,
				"email": row.email,
				"missing_items": ", ".join(get_missing_names(row.missing_items)),
				"extras": extras.get(row.name),
				"roommate_request": row.roommate_request,
				"organization": row.organization,
				"registration": row.name,
			}
		)
	return rows


def get_extras(registrations: list) -> dict[str, str]:
	"""{registration: its extras in words}. The caller has read the registrations with the user's rights."""
	if not registrations:
		return {}
	items = frappe.get_all(
		"Cmp Session Item",
		filters={"parenttype": "Cmp Registration", "parent": ("in", [row.name for row in registrations])},
		fields=["parent", "item", "my_quantity"],
		order_by="parent asc, idx asc",
	)
	extras = {}
	for row in items:
		text = f"{row.item} x{row.my_quantity}" if row.my_quantity > 1 else row.item
		extras.setdefault(row.parent, []).append(text)
	return {name: ", ".join(texts) for name, texts in extras.items()}
