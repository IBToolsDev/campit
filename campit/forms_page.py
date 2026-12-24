# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Forms screen of the web app: what each one of a family still needs before camp, and where to do it.

It has the registrations that Home has. Someone of adult age signs alone, so their guardian reads how far they are
and opens nothing.
"""

import frappe
from frappe.utils import nowdate

from campit.cmp_camp.household import get_person, signs_for
from campit.cmp_camp.readiness import get_all_items, get_family_items, is_to_fill_in
from campit.cmp_camp.required_forms import DONE, list_once
from campit.home import get_own_registrations
from campit.photos import get_photo_address
from campit.sealed import sealed_request


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_forms() -> dict:
	"""{people: [{person, first_name, photo, items, ready, signs_alone}]}, the next camp week first.

	A child with a login reads their own items and opens none, because a parent does that. `ready` is false when all of
	these items are done but the camp needs another one (see `get_unready_people`).
	"""
	own = get_person(frappe.session.user)
	registrations = get_own_registrations({"event.end_date": (">=", nowdate())})
	unready = get_unready_people(registrations)
	people = {}
	for item in list_items(registrations):
		people.setdefault(item["person"], []).append(item)

	filters = {"name": ("in", list(people))}
	details = frappe.get_all("Cmp Person", filters=filters, fields=["name", "first_name", "photo"])
	details = {person.name: person for person in details}
	return {
		"people": [
			{
				"person": person,
				"first_name": details[person].first_name,
				"photo": get_photo_address(person, details[person].photo),
				"items": found,
				"ready": person not in unready and all(item["state"] == DONE for item in found),
				"signs_alone": person != own and not signs_for(person),
			}
			for person, found in people.items()
		]
	}


def get_unready_people(registrations: list[frappe._dict]) -> set[str]:
	"""Those of whom the camp still needs something for *registrations*. That can also be what the signed-in user does not
	read, such as the pickup list for a child with a login. A deposit does not count: nobody else hears of money.
	"""
	items = get_all_items(registrations).values()
	return {item["person"] for found in items for item in found if is_to_fill_in(item)}


def list_items(registrations: list[frappe._dict]) -> list[dict]:
	"""What the signed-in user reads of all that *registrations* need, of which the next camp week comes first.

	What covers several camp weeks of someone stands there once, with the title and the due date of the first one for
	which it is not done.
	"""
	items = get_family_items(registrations)
	entries = [
		((row.attendee, item["key"]), item["state"], item)
		for row in registrations
		for item in items[row.name]
	]
	first = {}
	for key, state, item in entries:
		if state != DONE:
			first.setdefault(key, {"session_title": item["session_title"], "due_on": item["due_on"]})
	return [
		{**item, "due_on": None, **first.get((item["person"], item["key"]), {})}
		for item in list_once(entries)
	]
