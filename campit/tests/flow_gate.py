# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The families of flow_tests/test_gate.py who arrive and leave, made with bench execute.

They come to the running camp week of flow_staff_app.py, whose flow users Camp Gate Volunteer and Camp Office work at
the gate, and Leo comes to a day camp with day codes. Ada misses a waiver that the camp needs first. Somebody must not
take Sam. The bus group of Flow Chapel travels together, and nobody may take Gus of it but his parents.
"""

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, add_to_date, get_datetime, now_datetime, nowdate

from campit.cmp_camp import stays
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.gate_search import get_rows
from campit.cmp_camp.on_site import CHECK_IN
from campit.cmp_camp.required_forms import add_response
from campit.cmp_camp.test_pickup import add_pickup, restrict
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.payment_mode import FREE
from campit.setup.sample_data import delete_documents
from campit.tests import flow_staff_app
from campit.tests.flow_camp import delete_where, make_week
from campit.tests.flow_household import PARENT
from campit.tests.flow_users import add_person, get_user, get_users, remove_people
from campit.tests.people import make_household, make_person
from campit.tests.test_navigation import set_payment_mode

CHURCH = "Flow Chapel"
DAY_CAMP = "Flow Staff Day Camp"
FAMILIES = ("Flowgate", "Flowriver", "Flowday", "Flowbus")
WAIVER = "Flow Waiver"
LATE = "Registered at the gate"


def make() -> dict[str, str]:
	"""Make all of it anew. Returns {first name: registration} of the campers, and their {title: name} of the weeks."""
	remove_all()
	weeks = flow_staff_app.make()
	frappe.db.set_single_value("Cmp Settings", "security_codes", 1)
	week = frappe.get_doc("Cmp Session", weeks[flow_staff_app.WEEK])
	day_camp = make_week(
		DAY_CAMP, -2, session_type="Day Camp Week", start_time="09:00:00", end_time="16:00:00"
	)
	for one in (week, day_camp):
		one.db_set("health_form_needed", "Not Needed")
		frappe.clear_document_cache("Cmp Session", one.name)

	gate = make_family("Flowgate", {"Lea": 38, "Dan": 40}, {"Ben": 11, "Mia": 9, "Ada": 8}, week)
	waiver = make_waiver(title=WAIVER, blocks_check_in=1, event=week.name)
	for name in ("Ben", "Mia"):
		add_response(waiver, gate[name])
	for medicine in ("Flow One", "Flow Two"):
		make_medication(gate["Mia"].attendee, medication_name=medicine)

	river = make_family("Flowriver", {"Tom": 41, "Eva": 39}, {"Sam": 10, "Zoe": 8}, week)
	restrict(
		river["Sam"].attendee, restricted_name="Carl Reed", description="Tall, about 45, with a red beard"
	)
	add_pickup(
		river["Sam"].household, "June Flowriver", relationship="Grandmother", camper=river["Zoe"].attendee
	)

	leader = make_person("Paul", 44, last_name="Flowbus")
	bus = make_group(
		week,
		status="Closed",
		organization=make_organization(CHURCH).name,
		leader=leader.name,
		travels_together=1,
	)
	riders = make_family(
		"Flowbus", {"Ida": 41}, {"Gus": 11, "Kim": 10, "Lou": 9}, week, group_reservation=bus.name
	)
	restrict(riders["Gus"].attendee, restricted_name="Rob Flowbus", description="His uncle")

	day = make_family("Flowday", {"Kay": 36}, {"Leo": 8, "Max": 10}, day_camp)
	kay = frappe.get_doc("Cmp Person", {"first_name": "Kay", "last_name": "Flowday"})
	remove_people(get_users(PARENT))
	kay.db_set("user", get_user(PARENT).name)

	for registration in (*gate.values(), *river.values(), *riders.values()):
		if registration.attendee not in (gate["Ada"].attendee, gate["Ben"].attendee, gate["Mia"].attendee):
			add_response(waiver, registration)
	campers = {**gate, **river, **riders, **day}
	return {**weeks, DAY_CAMP: day_camp.name, **{name: row.name for name, row in campers.items()}}


def make_family(
	last_name: str, adults: dict[str, int], children: dict[str, int], week: Document, **values
) -> dict[str, Document]:
	"""A household with {first name: age} of its *adults* and *children*. Returns {first name: registration}."""
	people = {
		name: make_person(name, age, last_name=last_name) for name, age in {**adults, **children}.items()
	}
	roles = {people[name].name: ADULT if name in adults else CHILD for name in people}
	household = make_household(last_name, roles, primary_contact=people[next(iter(adults))].name).name
	people[next(iter(adults))].db_set("primary_phone", "+1 555 234 0101")
	return {
		name: make_registration(week, people[name], household=household, override_reason=LATE, **values)
		for name in children
	}


def let_in(names: list[str]) -> None:
	"""Check the campers with these first names in, an hour ago, and still today."""
	arrived_on = max(add_to_date(now_datetime(), hours=-1), get_datetime(nowdate()))
	for row in find_rows(names):
		stays.begin(row).db_set("arrived_on", arrived_on)


def forget(name: str) -> None:
	"""Nobody released the camper *name* yesterday."""
	[row] = find_rows([name])
	stays.begin(row).db_set("arrived_on", f"{add_days(nowdate(), -1)} 09:00:00")


def take_money(mode: str) -> None:
	"""The camp takes money by *mode*, and nobody has paid the 150 for Ben and the 87.50 for Mia."""
	if not frappe.db.get_default("currency"):
		# Frappe's setup wizard sets it, and a test site often never ran it.
		frappe.db.set_default("currency", "USD")
	set_payment_mode(mode)
	for name, price in {"Ben": 150, "Mia": 87.5}.items():
		[row] = find_rows([name])
		amounts = {"price": price, "amount_due": price, "payment_status": "Unpaid"}
		frappe.db.set_value("Cmp Registration", row.name, amounts)


def get_payments() -> dict[str, list]:
	"""{payments: [amount, method, number] of each payment of these families}."""
	fields = ["amount", "payment_method", "transaction_reference"]
	of_the_families = {"household.family_name": ("in", FAMILIES)}
	rows = frappe.get_all("Cmp Payment", of_the_families, fields, order_by="creation", as_list=True)
	return {"payments": rows}


def find_rows(names: list[str]) -> list[frappe._dict]:
	people = {"first_name": ("in", names), "last_name": ("in", FAMILIES)}
	attendees = frappe.get_all("Cmp Person", filters=people, pluck="name")
	titles = ("in", (flow_staff_app.WEEK, DAY_CAMP))
	weeks = frappe.get_all("Cmp Session", filters={"title": titles}, fields=["name"])
	return get_rows(weeks, {"attendee": ("in", attendees)})


def get_stays() -> dict[str, list]:
	"""{first name: [status, who took them, whether a Camp Manager gave a reason]} of the newest stay of each camper."""
	rows = frappe.get_all(
		CHECK_IN,
		filters={"person.last_name": ("in", FAMILIES)},
		fields=["person.first_name as name", "status", "collected_by_name", "overridden_by"],
		order_by="arrived_on, creation",
	)
	return {row.name: [row.status, row.collected_by_name, bool(row.overridden_by)] for row in rows}


def count_stays() -> dict[str, int]:
	"""{rows: how many stays there are of these campers, with those that were undone}."""
	return {"rows": len(frappe.get_all(CHECK_IN, filters={"person.last_name": ("in", FAMILIES)}))}


def take_off_the_list(person_name: str) -> None:
	delete_documents("Cmp Authorized Pickup", {"person_name": person_name})


def remove() -> None:
	"""Remove it, and make the parent the person again whom the other flow tests know."""
	remove_all()
	set_payment_mode(FREE)
	frappe.db.set_single_value("Cmp Settings", "security_codes", 0)
	flow_staff_app.remove()
	add_person(PARENT, get_user(PARENT))


def remove_all() -> None:
	people = frappe.get_all("Cmp Person", filters={"last_name": ("in", FAMILIES)}, pluck="name") or ["none"]
	delete_documents("Notification Log", {"document_type": CHECK_IN})
	delete_documents(CHECK_IN, {"person": ("in", people)})
	delete_documents("Cmp Pickup Restriction", {"child": ("in", people)})
	delete_documents("Cmp Medication", {"person": ("in", people)})
	delete_documents("Cmp Form Response", {"question_set.title": WAIVER})
	delete_where("Cmp Registration", {"attendee": ("in", people)})
	for name in frappe.get_all("Cmp Organization", {"organization_name": CHURCH}, pluck="name"):
		delete_documents("Cmp Group Reservation", {"organization": name})
		delete_documents("Cmp Organization", {"name": name})
	households = frappe.get_all("Cmp Household", {"family_name": ("in", FAMILIES)}, pluck="name") or ["none"]
	delete_documents("Cmp Authorized Pickup", {"family": ("in", households)})
	delete_documents("Cmp Payment", {"household": ("in", households)})
	remove_people(get_users(PARENT))
	delete_where("Cmp Household", {"name": ("in", households)})
	delete_where("Cmp Person", {"last_name": ("in", FAMILIES)})
	delete_where("Cmp Question Set", {"title": WAIVER})
	delete_where("Cmp Session", {"title": DAY_CAMP})
