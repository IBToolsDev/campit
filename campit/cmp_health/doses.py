# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The one place that writes Cmp Medication Doses and moves the count of a medicine.

A dose never changes. A correction is a new row that names the old one in `corrects`, and the last row of such a chain
counts. So whoever reads doses asks `get_last`. The unique keys `dose_key` and `corrects` are what stops two nurses:
nothing looks first, because a request that waited for a lock can still read what was true before it waited.

These functions check nobody: the caller asks `duty.check_duty` and holds the lock of the medicine.
"""

from datetime import datetime

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import (
	add_days,
	escape_html,
	flt,
	format_datetime,
	get_datetime,
	get_fullname,
	getdate,
	now_datetime,
)

from campit.cmp_health.campers import get_past_moment
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import GIVEN

DOSE = "Cmp Medication Dose"
FIELDS = (
	"name",
	"person",
	"registration",
	"medication",
	"standing_order",
	"medication_name",
	"dose",
	"dose_given",
	"status",
	"dose_date",
	"pass_time",
	"due_on",
	"given_on",
	"given_by",
	"count_used",
	"reason",
	"parent_called",
	"notes",
	"corrects",
	"correction_reason",
	"health_visit",
	"dose_key",
	"creation",
	"owner",
)


def get_last(filters: dict | list, for_update: bool = False) -> list[frappe._dict]:
	"""The doses that count, the first one first: each that no other row corrects.

	*filters* go by what a correction takes over from the row before it: the person, the medicine, the visit, the day
	and the pass, and never the status or a time. *for_update* is for a request that waited for another nurse.
	"""
	order = "creation, name"
	if for_update:
		rows = frappe.db.get_values(
			DOSE, filters, list(FIELDS), as_dict=True, order_by=order, for_update=True
		)
	else:
		rows = frappe.get_all(DOSE, filters=filters, fields=list(FIELDS), order_by=order)
	corrected = {row.corrects for row in rows if row.corrects}
	return [row for row in rows if row.name not in corrected]


def get_chains(filters: dict) -> list[list[frappe._dict]]:
	"""Each dose with all that was written about it: [the first row, ..., the one that counts]. *filters* as for
	`get_last`.
	"""
	rows = frappe.get_all(DOSE, filters=filters, fields=list(FIELDS), order_by="creation, name")
	corrections = {row.corrects: row for row in rows if row.corrects}
	chains = [[row] for row in rows if not row.corrects]
	for chain in chains:
		while newer := corrections.get(chain[-1].name):
			chain.append(newer)
	return chains


def get_given(people: list[str], since: datetime, for_update: bool = False) -> list[frappe._dict]:
	"""Each dose that *people* got after *since*, whatever the medicine is called, the last one first."""
	# A nurse can type a time from the day before the pass.
	filters = {"person": ("in", people), "dose_date": (">=", add_days(getdate(since), -1))}
	given = [row for row in get_last(filters, for_update) if row.status == GIVEN and row.given_on > since]
	return sorted(given, key=lambda row: row.given_on, reverse=True)


def insert_dose(**values) -> Document | None:
	"""Store a dose, or return None when its `dose_key` is taken or its row is corrected already."""
	doc = frappe.get_doc({"doctype": DOSE, **values})
	doc.flags.set_by_code = True
	try:
		return doc.insert(ignore_permissions=True)
	except frappe.UniqueValidationError:
		frappe.clear_last_message()
		return None


def find_dose(**unique: str) -> frappe._dict:
	"""The stored dose with this `dose_key`, or the one that corrects this one, as it is now."""
	return frappe.db.get_value(DOSE, unique, list(FIELDS), as_dict=True, for_update=True)


def get_who(dose: frappe._dict) -> str:
	"""Who wrote *dose* down and when, for the second nurse. Never the medicine."""
	return _("{0} recorded this at {1}: {2}.").format(
		escape_html(get_fullname(dose.owner)), format_datetime(dose.creation, "short"), _(dose.status)
	)


def take_from_count(medication: Document, needed: float, new_count: float | str | None) -> None:
	"""Take *needed* from the count of *medication*, or give it back when it is less than 0.

	The nurse counts again when there is not enough left, and *new_count* is what she found. A medicine that nobody
	counts, such as a cream, asks for nothing.
	"""
	if not medication.count_per_dose:
		return
	left = medication.count_left
	if new_count not in (None, ""):
		left = set_count(medication, new_count)
	if needed > left:
		ask("count", _("Not enough is left. Count again: how many were there before this dose?"))
	# The words of the medicine stay, so this is no change of the record.
	medication.db_set("count_left", flt(left - needed, 3), update_modified=False)


def set_count(medication: Document, count: float | str, reason: str | None = None) -> float:
	"""Keep what the nurse counted, and leave a comment when it differs from what was left."""
	count = get_count(count)
	if count != medication.count_left:
		text = _("Counted {0}, and {1} were expected.").format(show(count), show(medication.count_left))
		note(medication, f"{text} {reason}" if reason else text)
		medication.db_set("count_left", count, update_modified=False)
	return count


def get_count(value: float | str | None) -> float:
	"""A number of tablets that somebody typed. Half a tablet is one."""
	try:
		count = float(str(value).replace(",", "."))
	except ValueError:
		count = -1
	if not 0 <= count < 100_000:
		frappe.throw(_("Type how many there are, such as 12 or 7.5."))
	return flt(count, 3)


def show(count: float) -> str:
	return f"{count:g}"


def note(doc: Document, text: str) -> None:
	"""A comment on a sealed record, which only those read who can open it."""
	doc.add_comment("Info", escape_html(text))


def ask(what: str, question: str) -> None:
	"""Stop until the nurse answers *question*. The screen reads `asks` and sends the answer with the same tap."""
	frappe.local.response["asks"] = what
	frappe.throw(question)


def get_given_on(given_on: str | datetime | None, earliest: datetime) -> datetime:
	"""When a dose was given: now, or the earlier time that the nurse typed, to the minute."""
	moment = get_past_moment(given_on or now_datetime())
	if moment < earliest:
		frappe.throw(_("This time is too long ago. Look at the day and the time again."))
	return moment
