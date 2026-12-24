# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What each camper still needs, the first due day first, with the parent or guardian to call. The staff come after the
campers, with their position.

A confidential form is not in this list. It stands on the registration.
"""

from frappe import _

from campit.cmp_camp.readiness import get_all_items
from campit.cmp_camp.reports import get_registrations, get_sessions, set_link_titles
from campit.cmp_camp.required_forms import DONE
from campit.cmp_camp.seats import CONFIRMED


def execute(filters: dict | None = None):
	sessions = get_sessions((filters or {}).get("session"))
	contact = ["registrant_name", "phone", "email"]
	registrations = get_registrations(sessions, ["household", "is_staff", *contact], CONFIRMED)
	items = get_all_items(registrations)
	missing = [
		(row, item)
		for row in registrations
		for item in items[row.name]
		if item["state"] != DONE and not item["is_confidential"]
	]
	missing.sort(key=lambda entry: (entry[0].is_staff, entry[1]["due_on"]))
	data = [
		{
			"due_on": item["due_on"],
			"attendee": row.attendee,
			"selection": row.selection,
			"item": item["label"],
			"state": _(item["state"]),
			"session": row.event,
			**{field: row[field] for field in contact},
			"registration": row.name,
		}
		for row, item in missing
	]
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	columns = [
		("due_on", _("Due On"), "Date", None, 110),
		("attendee", _("Name"), "Link", "Cmp Person", 180),
		("selection", _("Selection"), "Data", None, 100),
		("item", _("Item"), "Data", None, 180),
		("state", _("State"), "Data", None, 150),
		("session", _("Camp Week"), "Link", "Cmp Session", 180),
		("registrant_name", _("Parent or Guardian"), "Data", None, 160),
		("phone", _("Phone"), "Data", "Phone", 130),
		("email", _("Email"), "Data", "Email", 200),
		("registration", _("Registration"), "Link", "Cmp Registration", 130),
	]
	keys = ("fieldname", "label", "fieldtype", "options", "width")
	return [dict(zip(keys, column, strict=True)) for column in columns]
