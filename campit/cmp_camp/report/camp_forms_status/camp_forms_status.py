# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How many need each form, and how many have done it. Without the confidential forms."""

from collections import Counter

from frappe import _, scrub

from campit.cmp_camp.readiness import get_all_items
from campit.cmp_camp.reports import get_registrations, get_sessions
from campit.cmp_camp.required_forms import DONE, EXPIRED, MISSING, NEEDS_CORRECTION
from campit.cmp_camp.seats import CONFIRMED

STATES = (DONE, MISSING, EXPIRED, NEEDS_CORRECTION)


def execute(filters: dict | None = None):
	sessions = get_sessions((filters or {}).get("session"))
	items = get_all_items(get_registrations(sessions, ["household"], CONFIRMED))
	counts, labels = {}, {}
	for item in [item for found in items.values() for item in found if not item["is_confidential"]]:
		# Two forms can have the same title.
		key = (item["kind"], item["form"])
		labels[key] = item["label"]
		counts.setdefault(key, Counter())[item["state"]] += 1
	data = [
		{
			"item": labels[key],
			"needed": counts[key].total(),
			**{scrub(state): counts[key][state] for state in STATES},
		}
		for key in sorted(counts, key=labels.get)
	]
	return get_columns(), data


def get_columns() -> list[dict]:
	columns = [{"fieldname": "item", "label": _("Item"), "fieldtype": "Data", "width": 200}]
	counts = [("needed", _("Needed")), *((scrub(state), _(state)) for state in STATES)]
	return columns + [
		{"fieldname": name, "label": label, "fieldtype": "Int", "width": 150} for name, label in counts
	]
