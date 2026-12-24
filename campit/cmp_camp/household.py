# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who is in a household, what part they play in it, and who may change whom.

An Adult is responsible for the household, and a guardian too unless the office takes that away. An Other
Adult lives there and has no say over the children. An adult is in one household. A Child can be in two, and
then the guardians of both may change the child.

The role decides, and not a birthday: a guardian registers a Child of 18 years who is still in school. But from
the adult age on such a child speaks for themselves too, and only they and the office change their details.

A pickup restriction (campit/cmp_camp/pickup.py) takes the child from a guardian, and with the child the say over
the household in which both are.
"""

from collections.abc import Iterable

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import nowdate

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
from campit.cmp_camp.pickup import get_restricted_children, is_restricted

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


def get_guardians_for(child: str, household: str | None) -> list[str]:
	"""The guardians of *household* whom no pickup restriction keeps from *child*."""
	guardians = get_guardians(household) if household else []
	return [guardian for guardian in guardians if not is_restricted(child, guardian, None, None)]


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
		refuse_stranger()


def check_can_see(person: str) -> None:
	"""Refuse a *person* who is neither the signed-in user nor one of `get_family_children`."""
	user = frappe.session.user
	if person not in (get_person(user), *get_family_children(user)):
		refuse_stranger()


def refuse_stranger() -> None:
	frappe.throw(
		_("This person is not in your family. If they should be, please call the camp."),
		frappe.PermissionError,
	)


def get_family_children(user: str) -> list[str]:
	"""Whom *user* may register, and whose registrations they see: each Child of the households in which they are a
	guardian, of whatever age, without those from whom a pickup restriction keeps them. For who may change a child
	see `get_editable_children`.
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
	kept = get_restricted_children(own)
	return [child for child in rows.run(pluck=True) if child not in kept]


def get_editable_children(user: str) -> list[str]:
	"""The children whom *user* may change: those of `get_family_children` who are not known to be of adult age."""
	children = get_family_children(user)
	born = frappe.get_all("Cmp Person", filters={"name": ("in", children)}, fields=["name", "birth_date"])
	return [child.name for child in born if get_life_stage(None, get_age(child.birth_date)) != ADULT]


def speaks_for_themselves(person: str, on_date=None) -> bool:
	"""True for everyone but a child: an adult by their role, and a Child of adult age on *on_date*, today by default."""
	life_stage, birth_date = frappe.db.get_value("Cmp Person", person, ["life_stage", "birth_date"])
	return is_grown(life_stage, birth_date, on_date)


def is_grown(life_stage: str | None, birth_date, on_date=None) -> bool:
	"""`speaks_for_themselves` for code that has read the fields of many people at once."""
	return life_stage != CHILD or get_life_stage(None, get_age(birth_date, on_date)) == ADULT


def signs_for(person: str) -> bool:
	"""True when the signed-in user fills in and signs the forms of *person*: an adult their own, and a guardian
	those of a younger child. The user must be one who sees the registrations of *person*.
	"""
	return speaks_for_themselves(person) == (person == get_person(frappe.session.user))


def get_default_role(person: str) -> str:
	"""Child for someone under the adult age or still in school, else Other Adult, who gets no rights."""
	values = frappe.db.get_value("Cmp Person", person, ["birth_date", "graduation_year"], as_dict=True)
	stage = get_life_stage(None, get_age(values.birth_date))
	if not stage and values.graduation_year and get_grade(values.graduation_year) != GRADUATED:
		stage = CHILD
	return CHILD if stage == CHILD else OTHER_ADULT


def sync_people(people: Iterable[str], is_moved: bool = True) -> None:
	"""Bring *people* in step with the households that they are in, and when someone *is_moved* their registrations.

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
		if is_moved:
			move_registrations(name, role, households, family)


def move_registrations(person: str, role: str | None, households: list[str], family: str | None) -> None:
	"""Let the registrations of *person* that are not over follow them out of a household into *family*, so that the
	guardians who have a child now see them and get the emails.

	In one of *households* a registration stays with the one that made it.
	"""
	if role == CHILD:
		family = next(
			(home for home in [family, *households] if home and get_guardians_for(person, home)), family
		)
	for row in frappe.get_all(
		"Cmp Registration",
		filters={"attendee": person, "event.end_date": (">=", nowdate())},
		fields=["name", "household", "person"],
		order_by="name",
	):
		household = row.household if row.household in households else family
		registered_by = row.person
		if role == CHILD:
			guardians = get_guardians_for(person, household)
			if guardians and registered_by not in (person, *guardians):
				registered_by = min(guardians, key=members(household).index)
		elif role and household != row.household:
			registered_by = person
		if (household, registered_by) != (row.household, row.person):
			# The right to change the household is the one that counts.
			registration = frappe.get_doc("Cmp Registration", row.name, for_update=True)
			registration.save_by_code(household=household, person=registered_by)
