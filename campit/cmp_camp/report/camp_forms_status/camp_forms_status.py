# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How many need each form, and how many have done it: the campers, and then the staff. Without the confidential forms."""

from collections import Counter

from frappe import _, scrub

from campit.cmp_camp.readiness import get_all_items
from campit.cmp_camp.reports import get_registrations, get_sessions
from campit.cmp_camp.required_forms import DONE, EXPIRED, MISSING, NEEDS_CORRECTION
from campit.cmp_camp.seats import CONFIRMED

STATES = (DONE, MISSING, EXPIRED, NEEDS_CORRECTION)


def execute(filters: dict | None = None):
	sessions = get_sessions((filters or {}).get("session"))
	registrations = get_registrations(sessions, ["household", "is_staff"], CONFIRMED)
	items = get_all_items(registrations)
	counts = {}
	for row in registrations:
		for item in items[row.name]:
			if not item["is_confidential"]:
				# Two forms can have the same title.
				key = (row.is_staff, item["label"], item["kind"], item["form"] or "")
				counts.setdefault(key, Counter())[item["state"]] += 1
	data = [
		{
			"item": label,
			"group": _("Staff") if is_staff else _("Campers"),
			"needed": count.total(),
			**{scrub(state): count[state] for state in STATES},
		}
		for (is_staff, label, _kind, _form), count in sorted(counts.items())
	]
	return get_columns(), data


def get_columns() -> list[dict]:
	columns = [
		{"fieldname": "item", "label": _("Item"), "fieldtype": "Data", "width": 200},
		{"fieldname": "group", "label": _("Who"), "fieldtype": "Data", "width": 100},
	]
	counts = [("needed", _("Needed")), *((scrub(state), _(state)) for state in STATES)]
	return columns + [
		{"fieldname": name, "label": label, "fieldtype": "Int", "width": 150} for name, label in counts
	]
