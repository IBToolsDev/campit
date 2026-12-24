# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The visits to the health center: one screen and one save for somebody who does not feel well.

A visit is open until it has an outcome. While it is open and the camper is at camp, their counselor and the Camp
Managers read "In the health center", and nothing else about it (campit/cmp_health/counts.py). The rules of a visit
stand in its controller, because the nurse can write one on the office pages too, from paper.
"""

from datetime import timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, get_fullname, now_datetime

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE
from campit.cmp_camp.on_site import CHECK_IN, get_on_site
from campit.cmp_health.campers import (
	check_camper,
	check_closing,
	describe_people,
	get_known_people,
	get_phones,
	note_read,
)
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import CHANGED_MEANWHILE, get_version
from campit.cmp_health.doctype.cmp_health_visit.cmp_health_visit import CLOSED, OPEN
from campit.cmp_health.doses import get_last
from campit.cmp_staff.duty import NURSE, check_duty, get_duty, refuse_camper
from campit.orders import ORDER_KEY, retry_when_busy
from campit.sealed import sealed_request

VISIT = "Cmp Health Visit"
# What the nurse types.
VISIT_FIELDS = (
	"visit_on",
	"complaint",
	"assessment",
	"treatment",
	"vitals",
	"outcome",
	"parent_contacted",
	"parent_contacted_on",
	"parent_contact_notes",
)
# So long a closed visit stays in the list, for the next nurse.
SHOWN_CLOSED = timedelta(hours=24)
# A stay that goes on with the next camp week ends in the same moment as the new one begins.
SAME_MOMENT = timedelta(minutes=1)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_visits() -> dict:
	"""{open, closed, people, campers}: the visits that are open, those closed in the last 24 hours, describe_people of
	everyone in them, and everyone at camp by name for a new one: [{person, name, cabin}].
	"""
	weeks = check_duty(NURSE)
	note_read("campit.cmp_health.visits.get_visits", weeks)
	known = get_known_people(weeks)
	fields = ["name", "person", "status", "seen_by", "modified", *VISIT_FIELDS]
	recent = now_datetime() - SHOWN_CLOSED
	visits = [
		*frappe.get_all(VISIT, filters={"status": OPEN}, fields=fields, order_by="visit_on"),
		*frappe.get_all(
			VISIT,
			filters={"status": CLOSED, "modified": (">", recent)},
			fields=fields,
			order_by="modified desc",
		),
	]
	visits = [visit for visit in visits if visit.person in known]
	here = {row.person: row.cabin for row in get_on_site()}
	given = {}
	for dose in get_last({"health_visit": ("in", [visit.name for visit in visits])}):
		given.setdefault(dose.health_visit, []).append(dose)

	rows = [
		{
			"visit": visit.name,
			**{field: visit[field] for field in ("person", "status", *VISIT_FIELDS)},
			"modified": get_version(visit.modified),
			"seen_by": get_fullname(visit.seen_by),
			"is_here": visit.person in here,
			"doses": [
				{"medication_name": dose.medication_name, "given_on": dose.given_on, "status": dose.status}
				for dose in given.get(visit.name, [])
			],
		}
		for visit in visits
	]
	names = frappe.get_all(
		"Cmp Person",
		filters={"name": ("in", list(here))},
		fields=["name as person", "full_name as name"],
		order_by="full_name, name",
	)
	return {
		"open": [row for row in rows if row["status"] == OPEN],
		"closed": [row for row in rows if row["status"] == CLOSED],
		"people": describe_people(visit.person for visit in visits),
		"campers": [{**row, "cabin": here[row.person]} for row in names],
	}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_person(person: str) -> dict:
	"""What stands above a visit of *person*: describe_people, and `phones` of whom the nurse can call."""
	place = check_camper(person)
	note_read("campit.cmp_health.visits.get_person", [frappe._dict(name=place.event)])
	return {**describe_people([person])[person], "phones": get_phones(person)}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def save_visit(
	visit: str | None, person: str | None, values: dict, send_key: str | None, modified: str | None
) -> str:
	"""Store a new visit of *person*, or change the open *visit* that the nurse read as of *modified*. Returns its name.

	With an outcome in *values* the visit is closed. After the camp week an open one can still be closed, and nothing
	else goes on.
	"""
	if not visit:
		return add_visit(person, values, send_key)
	doc = open_visit(visit)
	values = get_tidy_values(values)
	if not values.get("outcome") and doc.person not in get_known_people(get_duty(NURSE)[0]):
		frappe.throw(_("The camp week is over. Choose how this visit ended."))
	is_stored = all(cstr(doc.get(field)) == cstr(value) for field, value in values.items())
	if is_stored and doc.modified_by == frappe.session.user:
		return doc.name
	if get_version(doc.modified) != (modified and get_version(modified)):
		frappe.throw(_(CHANGED_MEANWHILE))
	doc.update(values).save(ignore_permissions=True)
	return doc.name


def add_visit(person: str, values: dict, send_key: str | None) -> str:
	check_camper(person)
	if not ORDER_KEY.fullmatch(send_key or ""):
		frappe.throw(_("Please open this page again."))
	doc = frappe.new_doc(VISIT, person=person, send_key=send_key)
	try:
		doc.update(get_tidy_values(values)).insert(ignore_permissions=True)
	except frappe.UniqueValidationError:
		frappe.clear_last_message()
		return frappe.db.get_value(VISIT, {"send_key": send_key}, "name", for_update=True)
	return doc.name


def open_visit(visit: str) -> Document:
	"""The open visit under a lock, for the nurse on duty, or for her after the camp week."""
	name = frappe.db.get_value(VISIT, visit, "name", for_update=True)
	check_closing()
	if not name:
		refuse_camper()
	return frappe.get_doc(VISIT, name, for_update=True)


def get_tidy_values(values: dict) -> dict:
	"""*values* as Campit keeps them, for the fields that the nurse types. Others are refused."""
	unknown = set(values) - set(VISIT_FIELDS)
	if unknown or any(isinstance(value, dict | list) for value in values.values()):
		frappe.throw(_("Please open this page again."))
	tidy = {field: cstr(value).strip() or None for field, value in values.items()}
	if "parent_contacted" in tidy:
		tidy["parent_contacted"] = cint(values["parent_contacted"])
	if "visit_on" in tidy:
		tidy["visit_on"] = tidy["visit_on"] or now_datetime()
	return tidy


def take_along(check_in: Document, method: str | None = None) -> None:
	"""after_insert of a Cmp Check In. A camper who lies in the health center and stays for the next camp week is still
	there: the open visit goes along, or their new counselor would miss them at the first headcount.
	"""
	visits = frappe.get_all(
		VISIT,
		filters={"person": check_in.person, "status": OPEN, "registration": ("!=", check_in.registration)},
		fields=["name", "registration"],
	)
	if not visits:
		return
	stays = frappe.get_all(
		CHECK_IN,
		filters={"registration": ("in", [visit.registration for visit in visits])},
		fields=["registration", "status", "collected_at"],
	)
	went_on = {
		stay.registration
		for stay in stays
		if stay.status == ON_SITE or (stay.collected_at and stay.collected_at >= now_datetime() - SAME_MOMENT)
	}
	for visit in visits:
		if visit.registration in went_on:
			place = {"registration": check_in.registration, "event": check_in.event}
			frappe.db.set_value(VISIT, visit.name, place, update_modified=False)
