# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The times that decide when a medicine is due: the four meals of Cmp Settings, and the hours of a camp week.

A new time counts from tomorrow, because a camper may have had a dose of today already, here or at home. So each of
the two keeps in `earlier_times` the times that counted before, {the last day on which they did: {field: time}}, and
every day can be looked up by its own times, however late the job for missed doses comes.
"""

from datetime import date

import frappe
from frappe.model.document import Document
from frappe.utils import nowdate

PASS_FIELDS = ("breakfast_time", "lunch_time", "dinner_time", "bedtime_time")
HOUR_FIELDS = ("start_time", "end_time")


def keep_earlier_times(doc: Document, fields: tuple[str, ...]) -> None:
	"""validate of *doc*: remember the times of today when one of *fields* changes. After a second change on the same
	day these are still the ones with which the day began. What a browser sends as `earlier_times` counts for nothing.
	"""
	before = doc.get_doc_before_save()
	earlier = frappe.parse_json(before.get("earlier_times") or "{}") if before else {}
	if before and any(doc.has_value_changed(field) for field in fields):
		times = {field: None if before.get(field) is None else str(before.get(field)) for field in fields}
		earlier.setdefault(nowdate(), times)
	doc.earlier_times = frappe.as_json(earlier) if earlier else None


def get_earlier_times(source: Document | frappe._dict, day: date) -> dict[str, str | None]:
	"""{field: time} as it was on *day*, or nothing when the times of now counted then already."""
	earlier = frappe.parse_json(source.get("earlier_times") or "{}")
	last_day = min((until for until in earlier if until >= str(day)), default=None)
	return earlier[last_day] if last_day else {}
