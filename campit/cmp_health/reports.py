# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The number cards of the health center: which health forms and medicines the nurse still has to look at, who is with
her and which doses nobody gave. And the one way in which a report about health leaves Campit.

No role may print or export a sealed record, so Frappe offers neither on these reports. The download keeps no file,
and Frappe's Access Log says who took which report.
"""

from datetime import datetime, time

import frappe
from frappe import _
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.desk.query_report import run
from frappe.desk.utils import provide_binary_file
from frappe.utils import add_days, getdate, now_datetime
from frappe.utils.xlsxutils import make_xlsx

from campit.cmp_camp.reports import get_registrations, get_sessions
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.counts import get_people_in_health_center
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import REVIEWED
from campit.cmp_health.passes import get_missed
from campit.cmp_staff.duty import get_running_weeks, require_health_center
from campit.sealed import sealed_request

NOT_REVIEWED_REPORT = "Camp Health Profiles Not Reviewed"
MISSED_REPORT = "Camp Missed Doses"


def make_columns(columns: list[tuple]) -> list[dict]:
	"""The columns of a report from (fieldname, label, fieldtype, options, width). Each starts on the left, because Frappe
	moves one to the right when it is empty in the first row.
	"""
	keys = ("fieldname", "label", "fieldtype", "options", "width")
	return [{**dict(zip(keys, column, strict=True)), "align": "left"} for column in columns]


def get_not_reviewed(session: str | None = None) -> list[dict]:
	"""The health forms of the campers and staff of *session*, or of each camp week that is not over, that wait for
	a review.

	Everyone stands there once, with their next camp week. In a camp week a form that the family has finished comes
	before one that they are still filling in.
	"""
	sessions = get_sessions(session)
	registrations = get_registrations(sessions, [], CONFIRMED)
	people = [row.attendee for row in registrations]
	profiles = frappe.get_list(
		"Cmp Health Profile",
		filters={"person": ("in", people), "review_status": ("!=", REVIEWED)},
		fields=["name", "person", "review_status", "confirmed_by_family_on", "reviewed_on"],
		limit=0,
	)
	waiting = {profile.person: profile for profile in profiles}

	rows = []
	for name in sessions:
		coming = [row for row in registrations if row.event == name and row.attendee in waiting]
		found = [
			{
				"profile": profile.name,
				"session": name,
				"selection": row.selection,
				"review_status": profile.review_status,
				"finished_on": profile.confirmed_by_family_on,
				"reviewed_on": profile.reviewed_on,
			}
			for row in coming
			if (profile := waiting.pop(row.attendee, None))
		]
		rows += sorted(found, key=lambda row: not row["finished_on"])
	return rows


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_not_reviewed_card(filters: str | list | dict | None = None) -> dict:
	"""How many rows the report has. POST, because a number card asks with it. Nothing is written."""
	frappe.has_permission("Cmp Health Profile", "read", throw=True)
	return {
		"value": len(get_not_reviewed()),
		"fieldtype": "Int",
		"route": ["query-report", NOT_REVIEWED_REPORT],
	}


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_to_accept_card(filters: str | list | dict | None = None) -> dict:
	"""How many medicines of families wait for an answer of the nurse. POST like the other card. Nothing is written."""
	frappe.has_permission("Cmp Medication", "read", throw=True)
	medicines = get_to_accept()
	return {
		"value": len(medicines),
		"fieldtype": "Int",
		"route": ["List", "Cmp Medication"],
		"route_options": {"name": ["in", medicines]},
	}


def get_to_accept() -> list[str]:
	"""What the families of the campers and staff of each camp week that is not over wrote down, and nobody accepted or
	refused for one of these weeks yet.
	"""
	registrations = get_registrations(get_sessions(), [], CONFIRMED)
	rows = frappe.get_list(
		"Cmp Medication",
		filters={"person": ("in", [row.attendee for row in registrations])},
		fields=["name", "person", "registration", "family_medication"],
		order_by="person_name, creation",
		limit=0,
	)
	answered = {(row.registration, row.family_medication) for row in rows}
	places = {}
	for registration in registrations:
		places.setdefault(registration.attendee, []).append(registration.name)
	return [
		row.name
		for row in rows
		if not row.registration and any((place, row.name) not in answered for place in places[row.person])
	]


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_in_health_center_card(filters: str | list | dict | None = None) -> dict:
	"""How many of those who are at camp have an open visit. POST like the other cards. Nothing is written."""
	frappe.only_for("Camp Health")
	require_health_center()
	weeks = [week.name for week in get_running_weeks()]
	return {
		"value": len(get_people_in_health_center(weeks)),
		"fieldtype": "Int",
		"route": ["List", "Cmp Health Visit"],
		"route_options": {"status": "Open", "event": ["in", weeks]},
	}


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_missed_card(filters: str | list | dict | None = None) -> dict:
	"""How many doses nobody gave since yesterday morning. POST like the other cards. Nothing is written."""
	frappe.only_for("Camp Health")
	require_health_center()
	yesterday = add_days(getdate(), -1)
	return {
		"value": len(get_missed(datetime.combine(yesterday, time.min), now_datetime())),
		"fieldtype": "Int",
		"route": ["query-report", MISSED_REPORT],
		"route_options": {"from_date": str(yesterday)},
	}


@frappe.whitelist(methods=["POST"])
@sealed_request
def download_report(report: str, filters: str | dict | None = None) -> None:
	"""Send *report*, one of the health center, as a spreadsheet to Camp Health."""
	frappe.only_for("Camp Health")
	module, reference = frappe.db.get_value("Report", report, ["module", "ref_doctype"]) or (None, None)
	if module != "Cmp Health":
		frappe.throw(_("This report is not about health."))

	filters = frappe.parse_json(filters or {})
	# Frappe checks the roles of the report too.
	found = run(report, filters, are_default_filters=False)
	rows = [[column["label"] for column in found["columns"]]]
	for row in found["result"]:
		names = [column["fieldname"] for column in found["columns"]]
		rows.append([row.get(f"_{name}_link_title") or row.get(name) for name in names])
	make_access_log(
		doctype=reference,
		report_name=report,
		filters=frappe.as_json(filters),
		file_type="XLSX",
		method="Download Health Report",
	)
	provide_binary_file(report, "xlsx", make_xlsx(rows, _(report)).getvalue())
