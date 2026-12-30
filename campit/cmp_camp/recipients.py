# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who reads what the camp writes about someone, and whom no message can reach.

`get_readers` is the one place that decides who gets a message, and a pickup restriction holds there for every
email and text.
"""

import re
from collections.abc import Iterable
from typing import NamedTuple

import frappe
from frappe import _
from frappe.model.document import Document

from campit.cmp_camp.consent import (
	allowed_people,
	get_globally_unsubscribed,
	is_globally_unsubscribed,
	people_to_invite,
)
from campit.cmp_camp.derived import ADULT, CHILD, get_age, get_life_stage
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import EMAIL
from campit.cmp_camp.pickup import (
	get_active_restrictions,
	get_all_restricted_children,
	is_restricted,
)

# Why someone gets no copy of a message.
NO_READER, NO_ADDRESS = "no reader", "no address"
# Without the yes that this message needs, or with a no to an invitation, which needs none.
NOT_ALLOWED, REFUSED = "not allowed", "refused"
BLOCKED, SHARED, FAILED = "blocked", "shared", "failed"


class Subject(NamedTuple):
	"""Someone a message is about, and the household that it goes to: for a child in two, the one that registered
	them. Without a household it goes to each one of the child, and without a person it is for the household itself.
	*is_staff* is for a place on the staff of a camp week.
	"""

	person: str | None
	household: str | None
	is_staff: bool = False


class Recipient(NamedTuple):
	person: str
	address: str


class Copy(NamedTuple):
	"""What one person was sent. A copy that failed does not count, until their address is another one."""

	person: str
	address: str
	is_failed: bool


class Reach(NamedTuple):
	"""Who gets a message now, who has it already, and {reason: the people or subjects} for the others."""

	waiting: list[Recipient]
	got_it: list[str]
	left_out: dict[str, list[str | Subject]]


def get_subject(registration: Document | frappe._dict) -> Subject:
	"""The subject of a registration. A row without `is_staff` is an error, or parents would read about a counselor."""
	is_staff = registration["is_staff"] if isinstance(registration, dict) else registration.is_staff
	return Subject(registration.attendee, registration.household, bool(is_staff))


def get_readers(subjects: Iterable[Subject], roles: list[str] | None = None) -> dict[Subject, list[str]]:
	"""{subject: who reads the messages about them}, the primary contact first.

	An adult reads their own. For a child the guardians do, and nobody writes to the child before the adult age.
	From then on someone whose role is Child reads along at an address of their own. With *roles*, everyone in the
	household who has one of these household roles reads along.

	A place on the staff belongs to the staff member: from the adult age nobody reads along, whatever their part in
	the household is.

	Nobody whom a pickup restriction keeps from a child reads about the child, or about a household with the child
	in it. When that leaves a child without a reader, the guardians of the child's other households read.
	"""
	subjects = list(dict.fromkeys(subjects))
	people = [subject.person for subject in subjects if subject.person]
	children = get_children(people)
	grown = get_grown_children(children)
	families = get_families({subject.household for subject in subjects if subject.household})
	everywhere = get_guardians_everywhere(
		subject.person for subject in subjects if not subject.household and subject.person in children
	)
	kept = get_all_restricted_children({row.member for family in families.values() for row in family})
	readers = {}
	for subject in subjects:
		if subject.is_staff and (subject.person not in children or subject.person in grown):
			readers[subject] = [subject.person]
			continue
		everyone = families.get(subject.household, [])
		about = {subject.person} if subject.person else {row.member for row in everyone}
		family = [row for row in everyone if kept[row.member].isdisjoint(about)]
		own = [row.member for row in family if row.is_guardian]
		if subject.person and subject.person not in children:
			own = [subject.person]
		else:
			if subject.person and not own and (not everyone or any(row.is_guardian for row in everyone)):
				found = everywhere.get(subject.person)
				own = get_unrestricted_guardians(subject.person) if found is None else list(found)
			# Without a guardian the office reads that this person has no address.
			if subject.person in grown and (grown[subject.person] or not own):
				own.append(subject.person)
		also = [row.member for row in family if row.household_role in (roles or ())]
		readers[subject] = list(dict.fromkeys([*own, *also]))
	return readers


def get_unrestricted_guardians(child: str) -> list[str]:
	"""The guardians of each household of *child* whom no pickup restriction keeps from the child."""
	return get_guardians_everywhere([child])[child]


def get_guardians_everywhere(children: Iterable[str]) -> dict[str, list[str]]:
	"""The same for many *children*: {child: guardians}."""
	homes = {child: [] for child in children}
	rows = frappe.get_all(
		"Cmp Household Member",
		filters={"parenttype": "Cmp Household", "member": ("in", list(homes))},
		fields=["member", "parent"],
		order_by="creation, name",
	)
	for row in rows:
		homes[row.member].append(row.parent)
	families = get_families({row.parent for row in rows})
	guardians = {
		child: list(dict.fromkeys(row.member for home in found for row in families[home] if row.is_guardian))
		for child, found in homes.items()
	}
	kept = get_all_restricted_children({person for found in guardians.values() for person in found})
	return {
		child: [person for person in found if child not in kept[person]] for child, found in guardians.items()
	}


def replace_restricted(person: str, camper: str, household: str | None) -> str:
	"""*person*, or who else stands for *camper* when a pickup restriction keeps *person* from them."""
	if not is_restricted(camper, person, None, None):
		return person
	[readers] = get_readers([Subject(camper, household)]).values()
	return next(iter(readers), camper)


def leave_out_shared(
	readers: dict[Subject, list[str]], people: dict[str, frappe._dict], field: str
) -> dict[Subject, list[str]]:
	"""*readers* without those whose address in *field* is also the one of a person who is kept from the child: that
	person would read along.
	"""
	kept = {}
	for row in get_active_restrictions():
		addresses = row.emails if field == "primary_email" else row.phones
		if keys := {key for address in addresses if (key := get_key(address))}:
			kept.setdefault(row.child, set()).update(keys)
	families = get_families({subject.household for subject in readers if not subject.person}) if kept else {}
	found = {}
	for subject, own in readers.items():
		about = (
			[subject.person]
			if subject.person
			else [row.member for row in families.get(subject.household, [])]
		)
		keys = set().union(*(kept.get(person, ()) for person in about))
		found[subject] = [person for person in own if get_key(people[person][field]) not in keys]
	return found


def get_families(households: Iterable[str]) -> dict[str, list[frappe._dict]]:
	"""{household: its member rows}, the primary contact first."""
	names = ("in", list(households))
	contacts = set(frappe.get_all("Cmp Household", filters={"name": names}, pluck="primary_contact"))
	rows = frappe.get_all(
		"Cmp Household Member",
		filters={"parenttype": "Cmp Household", "parent": names},
		fields=["parent", "member", "household_role", "is_guardian"],
		order_by="idx",
	)
	families = {}
	for row in sorted(rows, key=lambda row: row.member not in contacts):
		families.setdefault(row.parent, []).append(row)
	return families


def get_children(people: list[str]) -> set[str]:
	"""Those of *people* who are children by their part in a household, or else by their age."""
	filters = {"name": ("in", people), "life_stage": CHILD}
	return set(frappe.get_all("Cmp Person", filters=filters, pluck="name"))


def get_grown_children(children: Iterable[str]) -> dict[str, str | None]:
	"""{person: their email address} of those of *children* who are of adult age."""
	filters = {"name": ("in", list(children))}
	rows = frappe.get_all("Cmp Person", filters=filters, fields=["name", "birth_date", "primary_email"])
	return {
		row.name: row.primary_email for row in rows if get_life_stage(None, get_age(row.birth_date)) == ADULT
	}


def get_details(people: Iterable[str]) -> dict[str, frappe._dict]:
	"""{person: full_name, primary_email and primary_phone}."""
	fields = ["name", "full_name", "primary_email", "primary_phone"]
	rows = frappe.get_all("Cmp Person", filters={"name": ("in", list(people))}, fields=fields)
	return {row.name: row for row in rows}


def get_email_problems(subjects: list[Subject]) -> list[str]:
	"""A sentence for each reader of the messages about *subjects* whom no email reaches, for the office to call."""
	readers = get_readers(subjects)
	people = get_details(person for found in readers.values() for person in found)
	if not people:
		return [_("No adult gets the emails about this. Add a guardian to the household.")]

	reached = {
		person for found in leave_out_shared(readers, people, "primary_email").values() for person in found
	}
	problems = []
	for person in people.values():
		if not person.primary_email:
			problems.append(_("{0}: no email address").format(person.full_name))
		elif person.name not in reached:
			problems.append(_("{0}: no email address of their own").format(person.full_name))
		elif is_globally_unsubscribed(person.primary_email):
			problems.append(_("{0}: Email blocked by a site-wide unsubscribe").format(person.full_name))
	return problems


def get_reach(
	subjects: Iterable[Subject],
	channel: str,
	purpose: str,
	roles: list[str] | None = None,
	copies: Iterable[Copy] = (),
	is_invitation: bool = False,
) -> Reach:
	"""Whom a message about *subjects* reaches on *channel*, which is EMAIL or SMS, after *copies* of it went out.

	Each address gets one copy, and only people who allow *purpose* there. An email with an invitation to the next season
	also goes to those of `consent.people_to_invite`. Who only reads along because of *roles* needs a yes there too,
	because the camp may not know them.
	"""
	readers = get_readers(subjects, roles)
	people = get_details(person for found in readers.values() for person in found)
	field = "primary_email" if channel == EMAIL else "primary_phone"
	allowed = allowed_people(people, channel, purpose)
	families = set()
	if is_invitation and channel == EMAIL:
		usual = get_readers(readers) if roles else readers
		families = {person for found in usual.values() for person in found}
		allowed |= people_to_invite(families)
	blocked = get_globally_unsubscribed(row[field] for row in people.values()) if channel == EMAIL else ()
	reached = {person for found in leave_out_shared(readers, people, field).values() for person in found}
	got_it = {copy.person for copy in copies if not copy.is_failed}
	used = {get_key(copy.address) for copy in copies if not copy.is_failed}
	failed = {(copy.person, get_key(copy.address)) for copy in copies if copy.is_failed}

	reach = Reach([], [], {})
	for subject, found in readers.items():
		if not found:
			reach.left_out.setdefault(NO_READER, []).append(subject)
	for person in dict.fromkeys(person for found in readers.values() for person in found):
		address = people[person][field]
		key = get_key(address)
		if person in got_it:
			reach.got_it.append(person)
			continue
		reasons = {
			NO_ADDRESS: not address or person not in reached,
			REFUSED: person in families - allowed,
			NOT_ALLOWED: person not in allowed,
			BLOCKED: key in blocked,
			FAILED: (person, key) in failed,
			SHARED: key in used,
		}
		if reason := next((reason for reason, applies in reasons.items() if applies), None):
			reach.left_out.setdefault(reason, []).append(person)
		else:
			used.add(key)
			reach.waiting.append(Recipient(person, address))
	return reach


def get_key(address: str | None) -> str:
	"""The same text for one address or phone number, however it is written."""
	address = address or ""
	return address.lower() if "@" in address else re.sub(r"\D", "", address)
