# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may collect a child, and who must not.

What shows a child to a family asks `get_restricted_children`, and what hands a child over asks
`get_allowed_adults`. The words for everyone stay the same: nothing tells a family that there is a restriction.

A restriction counts while Valid Until is empty or not over. It means the Restricted Person and everyone else
with that name, because families type names and someone can be in CampIT twice. `namesake` is the one person who
the office said is somebody else. A phone number counts only for a name that a family typed, because a couple
often shares one.
"""

import unicodedata
from collections.abc import Iterable

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from campit.cmp_camp.derived import ADULT, get_renewal_day

RESTRICTION, PICKUP = "Cmp Pickup Restriction", "Cmp Authorized Pickup"
# A shorter number says too little about whose it is.
SHORTEST_PHONE = 7


def get_restricted_children(person: str) -> set[str]:
	"""The children from whom an active restriction keeps *person*."""
	return get_all_restricted_children([person])[person]


def get_all_restricted_children(people: Iterable[str]) -> dict[str, set[str]]:
	"""{person: the children from whom an active restriction keeps them}."""
	kept = {person: set() for person in people}
	restrictions = get_active_restrictions()
	details = get_details(kept) if restrictions else {}
	for person in details.values():
		names = get_names(person)
		kept[person.name] = {row.child for row in restrictions if is_meant(row, person.name, names)}
	return kept


def is_restricted(child: str, person: str | None, name: str | None, phone: str | None) -> bool:
	"""True when *person*, or whoever a family wrote down as *name* and *phone*, must not collect *child*."""
	return bool(find_restrictions(child, person, name, phone))


def find_restrictions(child: str, person: str | None, name: str | None, phone: str | None) -> list[str]:
	"""The active restrictions of *child* that mean *person*, *name* or *phone*."""
	restrictions = get_active_restrictions(child)
	if not restrictions:
		return []
	names = get_names(get_details([person]).get(person), name)
	return [row.name for row in restrictions if is_meant(row, person, names, phone)]


def get_restrictions(child: str) -> list[frappe._dict]:
	"""What the staff at the gate reads about those who must not collect *child*. Never a name or a reason."""
	return [
		frappe._dict(description=row.description or _("Call the director."), photo=row.photo)
		for row in get_active_restrictions(child)
	]


def get_allowed_adults(child: str) -> list[frappe._dict]:
	"""Who may take *child* home: the Adults of each household of the child, and those whom the households named.

	Each has person, person_name, relationship, phone, photo and notes, and `pickup` names the Cmp Authorized
	Pickup of someone from outside the household.
	"""
	homes = get_homes(child)
	filters = {"parenttype": "Cmp Household", "parent": ("in", homes), "household_role": ADULT}
	adults = frappe.get_all("Cmp Household Member", filters=filters, order_by="parent, idx", pluck="member")
	details = get_details(adults)
	allowed = [
		frappe._dict(
			person=adult,
			person_name=details[adult].full_name,
			relationship=None,
			phone=details[adult].primary_phone,
			photo=details[adult].photo,
			notes=None,
			pickup=None,
		)
		for adult in dict.fromkeys(adults)
		if not is_restricted(child, adult, None, None)
	]
	return allowed + [
		row
		for row in frappe.get_all(
			PICKUP,
			filters=[["family", "in", homes]],
			or_filters=[["valid_until", "is", "not set"], ["valid_until", ">=", nowdate()]],
			fields=[
				"name as pickup",
				"person",
				"person_name",
				"relationship",
				"phone",
				"photo",
				"notes",
				"camper",
			],
			order_by="person_name, name",
		)
		if row.pop("camper") in (None, "", child)
		and not is_restricted(child, row.person, row.person_name, row.phone)
	]


def is_confirmed(household: str, start_date) -> bool:
	"""True when a guardian confirmed the pickup list of *household* for the season of a camp week from *start_date*."""
	day = frappe.db.get_value("Cmp Household", household, "pickup_confirmed_on")
	return bool(day) and getdate(day) >= get_renewal_day(start_date)


def get_active_restrictions(child: str | None = None) -> list[frappe._dict]:
	"""The restrictions that count today, of *child* or of all, each with the `names` and the `phone` of whom it means.

	The caller must not pass on more than whether there is one, or what `get_restrictions` gives.
	"""
	rows = frappe.get_all(
		RESTRICTION,
		filters={"child": child} if child else {},
		or_filters=[["valid_until", "is", "not set"], ["valid_until", ">=", nowdate()]],
		fields=[
			"name",
			"child",
			"restricted_person",
			"restricted_name",
			"namesake",
			"description",
			"photo",
		],
		order_by="creation",
	)
	people = get_details(row.restricted_person for row in rows if row.restricted_person)
	for row in rows:
		person = people.get(row.restricted_person)
		row.names = get_names(person, row.restricted_name)
		row.phone = person and person.primary_phone
		row.photo = row.photo or (person and person.photo)
	return rows


def is_meant(row: frappe._dict, person: str | None, names: set[str], phone: str | None = None) -> bool:
	"""True when the restriction *row* means *person*, or someone with one of *names* or with *phone*."""
	if person and person == row.restricted_person:
		return True
	if person and person in (row.child, row.namesake):
		return False
	return bool(names & row.names) or is_same_phone(phone, row.phone)


def get_details(people: Iterable[str]) -> dict[str, frappe._dict]:
	fields = [
		"name",
		"first_name",
		"middle_name",
		"last_name",
		"nickname",
		"full_name",
		"birth_date",
		"primary_phone",
		"photo",
	]
	rows = frappe.get_all("Cmp Person", filters={"name": ("in", list(people))}, fields=fields)
	return {row.name: row for row in rows}


def get_homes(child: str) -> list[str]:
	filters = {"parenttype": "Cmp Household", "member": child}
	return frappe.get_all("Cmp Household Member", filters=filters, pluck="parent", order_by="creation, name")


def get_names(person: frappe._dict | None, *typed: str | None) -> set[str]:
	"""The ways in which a family writes the name of *person*, and the names that someone *typed*, to compare them."""
	names = [(name,) for name in typed]
	if person:
		first, middle, last = person.first_name, person.middle_name, person.last_name
		names += [(first, last), (last, first), (first, middle, last), (person.nickname, last)]
	return {key for parts in names if (key := "".join(map(get_name_key, parts)))}


def get_name_key(name: str | None) -> str:
	"""*name* without regard to case, spaces, hyphens and accents."""
	letters = unicodedata.normalize("NFKD", (name or "").casefold())
	return "".join(
		sign for sign in letters if unicodedata.category(sign)[0] in "LMN" and not unicodedata.combining(sign)
	)


def is_same_phone(one: str | None, other: str | None) -> bool:
	"""True for one number, also when only one of the two has the code of the country or the area."""
	keys = ["".join(sign for sign in phone or "" if sign.isdecimal()).lstrip("0") for phone in (one, other)]
	short, long = sorted(keys, key=len)
	return len(short) >= SHORTEST_PHONE and long.endswith(short)
