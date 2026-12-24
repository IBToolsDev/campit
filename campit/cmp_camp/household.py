# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who is in a household, what part they play in it, and who may change whom.

An Adult is responsible for the household, and a guardian too unless the office takes that away. An Other
Adult lives there and has no say over the children. An adult is in one household. A Child can be in two, and
then the guardians of both may change the child.

A pickup restriction (campit/cmp_camp/pickup.py) takes the child from a guardian, and with the child the say over
the household in which both are.
"""

from collections.abc import Iterable

import frappe
from frappe import _
from frappe.model.document import Document

from campit.cmp_camp.derived import (
	ADULT,
	CHILD,
	GRADUATED,
	get_age,
	get_derived_values,
	get_grade,
	get_life_stage,
	save_changes,
)
from campit.cmp_camp.pickup import get_restricted_children

OTHER_ADULT = "Other Adult"


def get_person(user: str) -> str | None:
	"""The person who signs in as *user*, or None."""
	return user and frappe.db.get_value("Cmp Person", {"user": user}, "name")


def get_own_person(for_update: bool = False) -> str:
	"""The person who is signed in, or a refusal for a user whom the camp has not linked to one.

	*for_update* is for a request that changes something, and must come before any other read: after the wait for
	a lock, a plain read still answers from before it.
	"""
	person = frappe.db.get_value("Cmp Person", {"user": frappe.session.user}, "name", for_update=for_update)
	if not person:
		frappe.throw(
			_("The camp has not linked your account to a person yet. Please call the camp."),
			frappe.PermissionError,
		)
	return person


def role_of(person: str) -> str | None:
	"""The household role of *person*, or None. Someone in two households is a Child in both."""
	return frappe.db.get_value(
		"Cmp Household Member", {"parenttype": "Cmp Household", "member": person}, "household_role"
	)


def members(household: str, roles: list[str] | None = None) -> list[str]:
	"""The people of *household*, the primary contact first; with *roles*, only those who have one of them."""
	filters = {"parenttype": "Cmp Household", "parent": household}
	if roles is not None:
		filters["household_role"] = ("in", roles)
	people = frappe.get_all("Cmp Household Member", filters=filters, order_by="idx", pluck="member")
	contact = frappe.db.get_value("Cmp Household", household, "primary_contact")
	return sorted(people, key=lambda person: person != contact)


def get_guardians(household: str) -> list[str]:
	"""The people whom *household* names as its guardians. For what one of them may change see `can_change_household`."""
	filters = {"parenttype": "Cmp Household", "parent": household, "is_guardian": 1}
	return frappe.get_all("Cmp Household Member", filters=filters, order_by="idx", pluck="member")


def can_change_household(person: str, household: str) -> bool:
	"""True for a guardian of *household* whom no pickup restriction keeps from a child in it."""
	return person in get_guardians(household) and get_restricted_children(person).isdisjoint(
		members(household)
	)


def get_household_to_change() -> Document | None:
	"""The household of the signed-in guardian, locked, or None for someone who is in none.

	Each read before the last lock is a locking one (see `get_own_person`).
	"""
	own = get_own_person(for_update=True)
	family = frappe.db.get_value("Cmp Person", own, "family", for_update=True)
	if not family:
		return None
	household = frappe.get_doc("Cmp Household", family, for_update=True)
	if not can_change_household(own, family):
		refuse_household_change()
	return household


def refuse_household_change() -> None:
	frappe.throw(
		_("Only a guardian of the household can change this. If you should be one, please call the camp."),
		frappe.PermissionError,
	)


def can_edit(user: str, person: str) -> bool:
	"""True when *user* may change *person* in the web app: themselves, or a child whose guardian they are."""
	own = get_person(user)
	return bool(own) and (own == person or person in get_editable_children(user))


def check_can_edit(person: str, for_update: bool = False) -> None:
	"""Refuse a *person* whom the signed-in user may not change, in the words for one who does not exist.

	For *for_update* see `get_own_person`.
	"""
	if for_update:
		frappe.db.get_value("Cmp Person", person, "name", for_update=True)
	if not can_edit(frappe.session.user, person):
		frappe.throw(
			_("This person is not in your family. If they should be, please call the camp."),
			frappe.PermissionError,
		)


def get_editable_children(user: str) -> list[str]:
	"""The children of the households in which *user* is a guardian, without those known to be of adult age and
	those from whom a pickup restriction keeps the user.
	"""
	own = get_person(user)
	if not own:
		return []

	Guardian = frappe.qb.DocType("Cmp Household Member").as_("guardian")
	Child = frappe.qb.DocType("Cmp Household Member").as_("child")
	rows = (
		frappe.qb.from_(Guardian)
		.join(Child)
		.on((Child.parent == Guardian.parent) & (Child.parenttype == Guardian.parenttype))
		.select(Child.member)
		.distinct()
		.where((Guardian.parenttype == "Cmp Household") & (Guardian.member == own))
		.where((Guardian.is_guardian == 1) & (Child.household_role == CHILD))
	)
	children = set(rows.run(pluck=True)) - get_restricted_children(own)
	born = frappe.get_all("Cmp Person", filters={"name": ("in", children)}, fields=["name", "birth_date"])
	return [child.name for child in born if get_life_stage(None, get_age(child.birth_date)) != ADULT]


def get_default_role(person: str) -> str:
	"""Child for someone under the adult age or still in school, else Other Adult, who gets no rights."""
	values = frappe.db.get_value("Cmp Person", person, ["birth_date", "graduation_year"], as_dict=True)
	stage = get_life_stage(None, get_age(values.birth_date))
	if not stage and values.graduation_year and get_grade(values.graduation_year) != GRADUATED:
		stage = CHILD
	return CHILD if stage == CHILD else OTHER_ADULT


def sync_people(people: Iterable[str]) -> None:
	"""Bring *people* in step with the households that they are in.

	`family` stays one of them, and the oldest of them when it is not.
	"""
	for name in people:
		rows = frappe.get_all(
			"Cmp Household Member",
			filters={"parenttype": "Cmp Household", "member": name},
			fields=["parent", "household_role"],
			order_by="creation, name",
		)
		households = [row.parent for row in rows]
		fields = ["name", "family", "birth_date", "graduation_year", "age", "grade", "life_stage"]
		person = frappe.db.get_value("Cmp Person", name, fields, as_dict=True)
		family = person.family if person.family in households else next(iter(households), None)
		role = rows[0].household_role if rows else None
		save_changes(person, {"family": family, **get_derived_values(person, role)})
