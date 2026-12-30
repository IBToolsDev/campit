# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The log of the health center: each visit and each dose with all that was written about it, the last one first.

Of a dose that somebody corrected, the last row counts, and the log says why it was corrected.
"""

import frappe
from frappe import _
from frappe.utils import add_days, get_fullname, getdate

from campit.cmp_camp.reports import set_link_titles
from campit.cmp_health.doses import DOSE, get_last
from campit.cmp_health.reports import make_columns
from campit.cmp_health.sheets import is_from_job
from campit.cmp_staff.duty import require_health_center

VISIT = "Cmp Health Visit"
VISITS, DOSES = "Visits", "Doses"


def execute(filters: dict | None = None):
	frappe.only_for("Camp Health")
	require_health_center()
	filters = frappe._dict(filters or {})
	data = []
	if filters.show != DOSES:
		data += get_visits(filters)
	if filters.show != VISITS:
		data += get_doses(filters)
	add_cabins(data)
	data.sort(key=lambda row: row["happened_on"], reverse=True)
	columns = get_columns()
	set_link_titles(columns, data)
	return columns, data


def get_columns() -> list[dict]:
	return make_columns(
		[
			("happened_on", _("Date and Time"), "Datetime", None, 180),
			("person", _("Name"), "Link", "Cmp Person", 160),
			("cabin", _("Cabin"), "Link", "Cmp Cabin", 110),
			("kind", _("Kind"), "Data", None, 80),
			("what", _("What Is Wrong, or Medicine"), "Data", None, 260),
			("details", _("Details"), "Data", None, 260),
			("treatment", _("What the Nurse Did"), "Data", None, 220),
			("outcome", _("Outcome"), "Data", None, 160),
			("parent_called", _("A Parent Was Called"), "Data", None, 150),
			("recorded_by", _("Recorded By"), "Data", None, 140),
			("record", _("Record"), "Dynamic Link", "record_type", 130),
		]
	)


def get_visits(filters: frappe._dict) -> list[dict]:
	visits = frappe.get_all(
		VISIT,
		filters=get_filters(filters, "visit_on"),
		fields=[
			"name",
			"person",
			"registration",
			"visit_on",
			"complaint",
			"assessment",
			"vitals",
			"treatment",
			"outcome",
			"status",
			"parent_contacted",
			"parent_contact_notes",
			"seen_by",
		],
	)
	return [
		{
			"happened_on": visit.visit_on,
			"person": visit.person,
			"registration": visit.registration,
			"kind": _("Visit"),
			"what": visit.complaint,
			"details": join(visit.assessment, visit.vitals),
			"treatment": visit.treatment,
			"outcome": _(visit.outcome or visit.status),
			"parent_called": join(_("Yes") if visit.parent_contacted else None, visit.parent_contact_notes),
			"recorded_by": get_fullname(visit.seen_by),
			"record_type": VISIT,
			"record": visit.name,
		}
		for visit in visits
	]


def get_doses(filters: frappe._dict) -> list[dict]:
	return [
		{
			"happened_on": dose.given_on or dose.due_on or dose.creation,
			"person": dose.person,
			"registration": dose.registration,
			"kind": _("Dose"),
			"what": f"{dose.medication_name}, {dose.dose_given or dose.dose}",
			"details": join(
				# A corrected dose that nobody gave has the same words in both.
				dose.reason if dose.reason != dose.correction_reason else None,
				dose.notes,
				_("Corrected: {0}").format(dose.correction_reason) if dose.corrects else None,
			),
			"outcome": _(dose.status),
			"parent_called": _("Yes") if dose.parent_called else None,
			"recorded_by": "Campit" if is_from_job(dose) else get_fullname(dose.owner),
			"record_type": DOSE,
			"record": dose.name,
		}
		for dose in get_last(get_filters(filters, "dose_date"))
	]


def get_filters(filters: frappe._dict, moment: str) -> list[list]:
	"""The chosen camp week and days, for the field *moment* of a visit or a dose."""
	found = []
	if filters.session:
		found.append(["event", "=", filters.session])
	if filters.from_date:
		found.append([moment, ">=", getdate(filters.from_date)])
	if filters.to_date:
		# A visit has a time, so the last day ends where the next one begins.
		found.append([moment, "<", add_days(getdate(filters.to_date), 1)])
	return found


def join(*parts: str | None) -> str:
	return "; ".join(part for part in parts if part)


def add_cabins(data: list[dict]) -> None:
	names = {row["registration"] for row in data if row["registration"]}
	places = frappe.get_all(
		"Cmp Registration", filters={"name": ("in", list(names))}, fields=["name", "cabin"], as_list=True
	)
	cabins = dict(places)
	for row in data:
		row["cabin"] = cabins.get(row.pop("registration"))
