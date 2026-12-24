# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who reads what the camp writes about someone, and whom no email can reach.

`get_readers` is the one place that decides who gets a message. A rule that keeps someone away from a child, such
as a pickup restriction, belongs there, and then it holds for every email and text.
"""

from collections.abc import Iterable
from typing import NamedTuple

import frappe
from frappe import _

from campit.cmp_camp.consent import is_globally_unsubscribed
from campit.cmp_camp.derived import CHILD, get_age, get_life_stage
from campit.cmp_camp.household import get_guardians, members


class Subject(NamedTuple):
	"""Someone a message is about, and the household that it goes to: for a child in two, the one that registered
	them. Without a person it is for the household itself.
	"""

	person: str | None
	household: str | None


class Recipient(NamedTuple):
	person: str
	address: str


def get_readers(subjects: Iterable[Subject], roles: list[str] | None = None) -> dict[Subject, list[str]]:
	"""{subject: who reads the messages about them}, the primary contact first.

	An adult reads their own. For a child the guardians do, and nobody writes to the child. With *roles*, everyone
	in the household who has one of these household roles reads along.
	"""
	subjects = list(dict.fromkeys(subjects))
	children = get_children([subject.person for subject in subjects if subject.person])
	families = {}
	for household in {subject.household for subject in subjects if subject.household}:
		guardians = set(get_guardians(household))
		everyone = members(household)
		also = members(household, roles) if roles else []
		families[household] = [person for person in everyone if person in guardians], also

	readers = {}
	for subject in subjects:
		guardians, also = families.get(subject.household, ([], []))
		is_adult = subject.person and subject.person not in children
		readers[subject] = list(dict.fromkeys([*([subject.person] if is_adult else guardians), *also]))
	return readers


def get_children(people: list[str]) -> set[str]:
	"""Those of *people* who are no adults, by their age or else by their part in the household."""
	fields = ["name", "birth_date", "life_stage"]
	rows = frappe.get_all("Cmp Person", filters={"name": ("in", people)}, fields=fields)
	return {
		row.name for row in rows if (get_life_stage(None, get_age(row.birth_date)) or row.life_stage) == CHILD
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

	problems = []
	for person in people.values():
		if not person.primary_email:
			problems.append(_("{0}: no email address").format(person.full_name))
		elif is_globally_unsubscribed(person.primary_email):
			problems.append(_("{0}: Email blocked by a site-wide unsubscribe").format(person.full_name))
	return problems
