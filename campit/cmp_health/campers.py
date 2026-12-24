# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whom the nurse has in front of her: the people of the running camp weeks, with the photo, the cabin and the
allergies that stand on each of her screens.

Med Pass, Arrivals, As Needed and Visits share this. `check_camper` and `check_closing` check the user; the other
functions check nobody.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.utils import get_datetime, getdate, now_datetime

from campit.cmp_camp.household import get_person
from campit.cmp_camp.on_site import get_expected, get_on_site, get_stays
from campit.cmp_camp.pickup import is_restricted
from campit.cmp_camp.recipients import get_details, get_unrestricted_guardians
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import CONTACTS
from campit.cmp_health.flags import get_flags
from campit.cmp_staff.duty import (
	HEALTH_ROLE,
	NURSE,
	check_duty,
	get_checks_message,
	get_current_roles,
	has_refused_check,
	is_health_center_on,
	refuse_camper,
)
from campit.photos import get_address

REGISTRATION = "Cmp Registration"
# What decides whether a dose is safe. The nurse reads everything else on the health form.
ALLERGIES = ("has_allergies", "allergies", "food_allergies", "allergy_severity", "needs_epinephrine")
# How far the clock of a phone can be ahead of the camp's.
FAST_CLOCK = timedelta(minutes=5)


def note_read(method: str, weeks: list[frappe._dict]) -> None:
	"""One row of Frappe's Access Log for a request that reads sealed records: who, which method and which camp
	weeks, and never whom she read about or what.
	"""
	make_access_log(method=method, filters=", ".join(week.name for week in weeks))


def get_past_moment(moment: datetime | str) -> datetime:
	"""*moment* as the nurse typed it, which is never after now. A phone that is a little fast means now."""
	now, moment = now_datetime(), get_datetime(moment)
	if moment > now + FAST_CLOCK:
		frappe.throw(_("This time is in the future."))
	return min(moment, now)


def check_camper(person: str) -> frappe._dict:
	"""The place {registration, event} of *person* in a camp week of the nurse who asks, or a refusal."""
	weeks = check_duty(NURSE)
	filters = {"attendee": person, "status": CONFIRMED, "event": ("in", [week.name for week in weeks])}
	places = frappe.get_all(
		REGISTRATION,
		filters=filters,
		fields=["name as registration", "event"],
		order_by="event.start_date desc, name",
	)
	if not places:
		refuse_camper()
	here = {row.registration for row in get_on_site() if row.person == person}
	return next((place for place in places if place.registration in here), places[0])


def check_closing() -> None:
	"""Refuse whoever is not the nurse. It asks for no camp week, because after the last day `check_duty` has none, and
	somebody must still give the medicines back and close the visits. Nothing else goes on after the last day.
	"""
	if HEALTH_ROLE not in get_current_roles() or not is_health_center_on():
		frappe.throw(
			_("This is not open to you right now. Please ask the camp office."), frappe.PermissionError
		)
	if has_refused_check(get_person(frappe.session.user)):
		frappe.throw(get_checks_message(), frappe.PermissionError)


def get_people(weeks: list[frappe._dict]) -> list[frappe._dict]:
	"""Everyone who is at camp in *weeks*, and then who is still to come today: {registration, person, event, cabin,
	is_staff, arrived_on}. Somebody who stays for the next camp week stands there with the one that they are in now.
	"""
	sessions = [week.name for week in weeks]
	return [*get_on_site(sessions), *get_expected(sessions)]


def get_known_people(weeks: list[frappe._dict]) -> set[str]:
	"""Everyone with a confirmed place in *weeks*, also who has not come yet or has left."""
	filters = {"event": ("in", [week.name for week in weeks]), "status": CONFIRMED}
	return set(frappe.get_all(REGISTRATION, filters=filters, pluck="attendee"))


def get_place(person: str, moment: datetime | str) -> tuple[str | None, str | None]:
	"""(registration, camp week) with which *person* was at camp at *moment*, or else their place in a camp week that
	runs on that day.
	"""
	moment = get_datetime(moment)
	places = frappe.get_all(
		REGISTRATION,
		filters={"attendee": person, "status": CONFIRMED},
		fields=["name", "event", "event.start_date as start_date", "event.end_date as end_date"],
		order_by="event.start_date desc, name",
	)
	events = {place.name: place.event for place in places}
	for stay in reversed(get_stays(list(events), moment)):
		if stay.start <= moment:
			return stay.registration, events[stay.registration]
	for place in places:
		if place.start_date <= getdate(moment) <= place.end_date:
			return place.name, place.event
	return None, None


def describe_people(people: Iterable[str]) -> dict[str, dict]:
	"""{person: what stands at the top of a card}: the name, the photo and the allergies, in the words of the family.

	`is_confirmed` says that the family finished the health form for this summer: without it, no allergies means that
	nobody answered. `before_change` has the last reviewed value of what the family changed since.
	"""
	people = list(set(people))
	rows = frappe.get_all(
		"Cmp Person", filters={"name": ("in", people)}, fields=["name", "full_name", "photo", "age"]
	)
	flags = get_flags(people)
	return {
		row.name: {
			"person": row.name,
			"name": row.full_name,
			"age": row.age,
			"photo": get_address("campit.staff_app.get_camper_photo", row.photo, person=row.name),
			"is_confirmed": flags[row.name]["is_confirmed"],
			**{field: flags[row.name][field] for field in ALLERGIES},
			"before_change": {
				field: value
				for field, value in flags[row.name]["before_change"].items()
				if field in ALLERGIES
			},
		}
		for row in rows
	}


def get_phones(person: str) -> list[dict]:
	"""Whom the nurse can call about *person*: [{name, phone}], the guardians first, then the contacts of the health
	form. Nobody whom a pickup restriction keeps from the child.
	"""
	guardians = get_unrestricted_guardians(person)
	details = get_details(guardians)
	phones = [
		{"name": details[guardian].full_name, "phone": details[guardian].primary_phone}
		for guardian in guardians
		if guardian != person
	]
	fields = [field for contact in CONTACTS for field in contact]
	contacts = frappe.db.get_value("Cmp Health Profile", {"person": person}, fields, as_dict=True) or {}
	phones += [
		{"name": contacts.get(name), "phone": contacts.get(phone)}
		for name, phone in CONTACTS
		if not is_restricted(person, None, contacts.get(name), contacts.get(phone))
	]
	seen = set()
	return [row for row in phones if row["phone"] and not (row["phone"] in seen or seen.add(row["phone"]))]
