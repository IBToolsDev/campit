# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Forms screen of the web app: what each one of a family still needs before camp, and where to do it.

A guardian also sees the adults of their household whom it registered. These sign for themselves, so the guardian
reads how far they are and opens nothing.
"""

import frappe
from frappe.utils import nowdate

from campit.cmp_camp.derived import ADULT
from campit.cmp_camp.household import OTHER_ADULT, can_change_household, get_person, members, signs_for
from campit.cmp_camp.readiness import get_family_items, get_rows
from campit.cmp_camp.required_forms import DONE, get_session, list_once
from campit.home import get_own_registrations
from campit.photos import get_photo_address


@frappe.whitelist(methods=["GET"])
def get_forms() -> dict:
	"""{people: [{person, first_name, photo, items, ready, signs_alone}]}, the next camp week first.

	What covers several camp weeks of someone stands there once, due before the first of them. A child with a login
	reads their own items and opens none, because a parent does that.
	"""
	own = get_person(frappe.session.user)
	rows = get_own_registrations({"event.end_date": (">=", nowdate())})
	seen = {row.attendee for row in rows}
	rows += get_adults_of_household(own)
	items = get_family_items(rows)
	entries = [((row.attendee, item["key"]), item["state"], item) for row in rows for item in items[row.name]]
	due_on = {}
	for key, state, item in entries:
		if state != DONE:
			due_on.setdefault(key, item["due_on"])
	people = {}
	for item in list_once(entries):
		day = due_on.get((item["person"], item["key"]))
		people.setdefault(item["person"], []).append({**item, "due_on": day})

	filters = {"name": ("in", list(people))}
	details = frappe.get_all("Cmp Person", filters=filters, fields=["name", "first_name", "photo"])
	details = {person.name: person for person in details}
	return {
		"people": [
			{
				"person": person,
				"first_name": details[person].first_name,
				"photo": get_photo_address(person, details[person].photo) if person in seen else None,
				"items": found,
				"ready": all(item["state"] == DONE for item in found),
				"signs_alone": person != own and not signs_for(person),
			}
			for person, found in people.items()
		]
	}


def get_adults_of_household(own: str | None) -> list[frappe._dict]:
	"""The registrations that the household of the guardian *own* made for its other adults."""
	household = own and frappe.db.get_value("Cmp Person", own, "family")
	if not household or not can_change_household(own, household):
		return []
	adults = [person for person in members(household, [ADULT, OTHER_ADULT]) if person != own]
	filters = {"household": household, "attendee": ("in", adults), "event.end_date": (">=", nowdate())}
	return sorted(get_rows(filters), key=lambda row: get_session(row).start_date)
