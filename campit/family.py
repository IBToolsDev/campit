# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Family screen of the web app: a user's household, the people in it, and who may change what.

An adult changes themselves. A guardian also changes the children and the address, and adds people. Someone whom a
pickup restriction keeps from a child of the household has no say over it, and reads neither the child's name nor
the address. The browser never names a household: the server takes the one that the signed-in user is in. A field
that the browser leaves out keeps its value, so two parents who save at once don't undo each other.
"""

from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from campit.accounts import get_tidy_email, get_tidy_name, open_household
from campit.cmp_camp.consent import (
	allow_texts,
	allowed,
	get_text_terms,
	is_always_allowed,
	is_globally_unsubscribed,
	leave_out_refusals,
	record,
)
from campit.cmp_camp.derived import (
	ADULT,
	CHILD,
	GRADUATED,
	get_age,
	get_grade,
	get_grade_choices,
	get_life_stage,
)
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	CAMP_APP,
	EMAIL,
	GIVEN,
	SMS,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import (
	CAMP_PROMOTIONS,
	CAMP_UPDATES,
)
from campit.cmp_camp.hiring import has_applied_or_serves
from campit.cmp_camp.household import (
	OTHER_ADULT,
	can_change_household,
	check_can_edit,
	get_editable_children,
	get_household_to_change,
	get_own_person,
	get_person,
	members,
	refuse_household_change,
	role_of,
	speaks_for_themselves,
)
from campit.cmp_camp.pickup import get_restricted_children, refuse_second_record
from campit.orders import retry_when_busy
from campit.photos import get_photo_address
from campit.pickup_list import get_pickup_list
from campit.public_pages import get_contact

HOUSEHOLD_FIELDS = (
	"family_name",
	"address_line1",
	"address_line2",
	"city",
	"state",
	"pincode",
	"country",
	"home_church_name",
)
# What two records of one child have in common.
IDENTITY_FIELDS = {"first_name", "last_name", "nickname", "birth_date"}
# What a parent or guardian answers for a child who has a login. The age decides who signs for the child.
GUARDIAN_FIELDS = {"birth_date", "graduation_year", "photo_permission"}
# What the browser gets about someone whom the user may change.
PERSON_FIELDS = (
	"name",
	"first_name",
	"last_name",
	"nickname",
	"full_name",
	"birth_date",
	"age",
	"gender",
	"graduation_year",
	"grade",
	"photo",
	"photo_permission",
)


@frappe.whitelist(methods=["GET"])
def get_family() -> dict:
	"""Everything on the Family screen, in one request.

	The details of a person go only to those who may change them. An Other Adult sees who else is in the household,
	and a guardian also how to reach the other adults. `needs_guardian` is True for a child, who does not change
	GUARDIAN_FIELDS. `is_birth_date_kept` is True for someone whose birth date only the camp changes.
	"""
	own = get_own_person()
	family = frappe.db.get_value("Cmp Person", own, "family")
	household = frappe.get_doc("Cmp Household", family) if family else None
	rows = household.members if household else [frappe._dict(member=own, household_role=ADULT)]
	can_edit = not household or can_change_household(own, family)
	kept = get_restricted_children(own).intersection(row.member for row in rows)
	rows = [row for row in rows if row.member not in kept]

	editable = {own, *get_editable_children(frappe.session.user)}
	people = {person.name: person for person in get_people([row.member for row in rows])}
	contacts = get_contacts([row.member for row in rows if row.household_role != CHILD])
	adults, children = [], []
	for row in rows:
		person = people[row.member]
		if row.member in editable:
			is_kept = bool(person.birth_date) and has_applied_or_serves(row.member, for_update=False)
			person = {**person, "is_birth_date_kept": is_kept}
		else:
			person = {field: person[field] for field in ("name", "first_name", "full_name")}
		person = {**person, "is_you": row.member == own, "can_edit": row.member in editable}
		if row.household_role == CHILD:
			children.append(person)
			continue
		if can_edit or row.member == own:
			person.update(contacts[row.member])
		is_guardian = bool(row.is_guardian and (can_edit or row.member != own))
		adults.append({**person, "is_guardian": is_guardian})

	return {
		"can_edit": can_edit,
		"needs_guardian": not speaks_for_themselves(own),
		"household": {
			field: household and household.get(field) if not kept or field == "family_name" else None
			for field in HOUSEHOLD_FIELDS
		},
		"adults": adults,
		"children": children,
		"pickup": get_pickup_list(household) if can_edit and children else None,
		"grades": get_grade_choices(),
		"countries": frappe.get_all("Country", pluck="name", order_by="name") if can_edit else [],
		"camp_country": frappe.db.get_single_value("System Settings", "country"),
		"messages": get_messages(own),
		"contact": get_contact(),
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def add_person(
	first_name: str,
	last_name: str,
	birth_date: str | None = None,
	gender: str | None = None,
	graduation_year: int | None = None,
	household_role: str = CHILD,
	nickname: str | None = None,
	primary_email: str | None = None,
	primary_phone: str | None = None,
) -> dict:
	"""Add someone to the household of the signed-in guardian, and return them as get_people does.

	A second tap, or a second try after a lost connection, returns the same person.
	"""
	household = get_or_open_household()
	values = get_tidy_values(
		{
			"first_name": first_name,
			"last_name": last_name,
			"nickname": nickname,
			"birth_date": birth_date,
			"gender": gender or "Unverified",
			"graduation_year": graduation_year,
			"primary_email": primary_email,
			"primary_phone": primary_phone,
		}
	)
	person = frappe.get_doc({"doctype": "Cmp Person", **values})
	check_person(person, household_role)
	check_age(person, household_role)
	if found := find_in_household(household, person):
		return get_people([found])[0]
	if household_role == CHILD:
		refuse_second_record(person, {row.member for row in household.members})

	person.insert(ignore_permissions=True)
	row = {"member": person.name, "household_role": household_role}
	household.append("members", {**row, "is_guardian": int(household_role == ADULT)})
	household.save(ignore_permissions=True)
	return get_people([person.name])[0]


def get_or_open_household() -> Document:
	"""The household of the signed-in guardian, locked. An adult who is in none gets one of their own."""
	if household := get_household_to_change():
		return household
	person = frappe.get_doc("Cmp Person", get_own_person())
	if person.life_stage == CHILD:
		refuse_household_change()
	return open_household(person)


def get_tidy_values(given: dict) -> dict:
	"""The details in *given* as Campit keeps them, without those that the browser did not send (None)."""
	values = {field: value for field, value in given.items() if value is not None}
	for field, value in values.items():
		if isinstance(value, str):
			value = value.strip()
		if field in ("first_name", "last_name", "nickname") and value:
			value = get_tidy_name(value)
		elif field == "primary_email" and value:
			value = get_tidy_email(value)
		elif field == "birth_date":
			value = getdate(value) if value else None
		values[field] = value
	return values


def check_person(person: Document, role: str | None) -> None:
	"""Refuse a *person* who lacks what the camp needs of someone with this household *role*."""
	if not person.first_name:
		frappe.throw(_("Enter the first name."))
	if role == CHILD and not person.birth_date:
		frappe.throw(_("Enter the birth date of {0}.").format(person.first_name))
	if role == CHILD and person.gender not in ("Female", "Male"):
		frappe.throw(_("Choose the gender of {0}.").format(person.first_name))


def check_age(person: Document, role: str | None) -> None:
	"""Refuse a birth date that does not fit the household *role*."""
	stage = get_life_stage(None, get_age(person.birth_date))
	# Someone who is in school at the adult age still comes as a child of the family.
	is_in_school = get_grade(person.graduation_year) not in (None, GRADUATED)
	if role == CHILD and stage == ADULT and not is_in_school:
		frappe.throw(_("{0} is an adult by this birth date. Add them as an adult.").format(person.first_name))
	if role in (ADULT, OTHER_ADULT) and stage == CHILD:
		frappe.throw(_("{0} is a child by this birth date.").format(person.first_name))


def check_new_birth_date(person: Document, before: date | None, role: str | None) -> None:
	"""Refuse a birth date in place of *before* that only the camp may change, because the age decides which staff checks
	someone needs. An adult by age stays one. Whoever applied or serves can only add the date that is missing, and only
	that of an adult.
	"""
	was_adult, is_adult = (get_life_stage(None, get_age(day)) == ADULT for day in (before, person.birth_date))
	# The role of an adult in the household says more than the date.
	is_adult_lost = was_adult and not is_adult and role not in (ADULT, OTHER_ADULT)
	if is_adult_lost or ((before or not is_adult) and has_applied_or_serves(person.name)):
		frappe.throw(_("To change this birth date, please call the camp."))


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def save_person(
	person: str,
	first_name: str | None = None,
	last_name: str | None = None,
	nickname: str | None = None,
	birth_date: str | None = None,
	gender: str | None = None,
	graduation_year: int | None = None,
	primary_phone: str | None = None,
	photo_permission: str | None = None,
) -> dict:
	"""Change the details of *person* that are given: the user, or a child whose guardian they are. An empty text or
	a 0 clears a detail. The email address is no such detail: the camp knows by it whose account it is.
	"""
	check_can_edit(person, for_update=True)
	own = get_person(frappe.session.user)
	values = get_tidy_values(
		{
			"first_name": first_name,
			"last_name": last_name,
			"nickname": nickname,
			"birth_date": birth_date,
			"gender": gender,
			"graduation_year": graduation_year,
			"primary_phone": primary_phone,
			"photo_permission": photo_permission,
		}
	)
	if person == own and not GUARDIAN_FIELDS.isdisjoint(values) and not speaks_for_themselves(person):
		frappe.throw(_("Please ask a parent or guardian to change this."), frappe.PermissionError)
	doc = frappe.get_doc("Cmp Person", person)
	birth_date_before = doc.birth_date
	doc.update(values)
	role = role_of(person)
	check_person(doc, role)
	if "birth_date" in values:
		check_age(doc, role)
	if doc.birth_date != birth_date_before:
		check_new_birth_date(doc, birth_date_before, role)
	if role == CHILD and not IDENTITY_FIELDS.isdisjoint(values):
		household = frappe.db.get_value("Cmp Person", own, "family")
		refuse_second_record(doc, {person, *members(household)})
	doc.save(ignore_permissions=True)
	return get_people([person])[0]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def save_household(
	family_name: str | None = None,
	address_line1: str | None = None,
	address_line2: str | None = None,
	city: str | None = None,
	state: str | None = None,
	pincode: str | None = None,
	country: str | None = None,
	home_church_name: str | None = None,
) -> None:
	"""Change the details of the signed-in guardian's household that are given."""
	household = get_or_open_household()
	household.update(
		get_tidy_values(
			{
				"family_name": family_name,
				"address_line1": address_line1,
				"address_line2": address_line2,
				"city": city,
				"state": state,
				"pincode": pincode,
				"country": country,
				"home_church_name": home_church_name,
			}
		)
	)
	if not household.family_name:
		frappe.throw(_("Enter the name of your household."))
	household.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def save_preferences(emails: dict[str, bool] | None = None, texts: bool | None = None) -> dict:
	"""Keep what the signed-in user, and nobody else, wants to hear from the camp: *emails* by purpose, and all
	*texts*. An answer that they gave before is not written again.
	"""
	own = get_own_person(for_update=True)
	for purpose, is_on in (emails or {}).items():
		if is_always_allowed(EMAIL, purpose) or not frappe.db.exists("Cmp Communication Purpose", purpose):
			frappe.throw(_("You cannot change this message."))
		if is_on != allowed(own, EMAIL, purpose) or (not is_on and can_refuse(own, purpose)):
			record(own, EMAIL, purpose, GIVEN if is_on else WITHDRAWN, CAMP_APP)
	if texts is not None and allowed(own, SMS, CAMP_UPDATES) != texts:
		allow_texts(own, texts)
	return get_messages(own)


def can_refuse(person: str, purpose: str) -> bool:
	"""True for an offer that is off because *person* never said anything about it. One of them comes all the same: the
	invitation to the next season (`consent.people_to_invite`).
	"""
	is_open = purpose == CAMP_PROMOTIONS and not allowed(person, EMAIL, purpose)
	return is_open and bool(leave_out_refusals([person], EMAIL, purpose))


def get_messages(person: str) -> dict:
	"""What *person* hears from the camp, and where."""
	email, phone = frappe.db.get_value("Cmp Person", person, ["primary_email", "primary_phone"])
	purposes = frappe.get_all(
		"Cmp Communication Purpose", fields=["name as purpose", "description"], order_by="creation"
	)
	for row in purposes:
		row.is_on = allowed(person, EMAIL, row.purpose)
		row.is_fixed = is_always_allowed(EMAIL, row.purpose)
		row.can_refuse = can_refuse(person, row.purpose)
	return {
		"email": email,
		"is_email_blocked": is_globally_unsubscribed(email),
		"purposes": purposes,
		"phone": phone,
		"texts": allowed(person, SMS, CAMP_UPDATES),
		"text_terms": get_text_terms(),
	}


def find_in_household(household: Document, person: Document) -> str | None:
	"""The one in *household* whom the unsaved *person* describes too, or a refusal when the details differ."""
	fields = ("nickname", "birth_date", "gender", "graduation_year", "primary_email", "primary_phone")
	full_name = " ".join(part for part in (person.first_name, person.last_name) if part)
	found = frappe.db.get_value(
		"Cmp Person",
		{
			"name": ("in", [row.member for row in household.members]),
			"full_name": full_name,
			"birth_date": person.birth_date or ("is", "not set"),
		},
		["name", *fields],
		as_dict=True,
	)
	if not found:
		return None
	if any((found[field] or None) != (person.get(field) or None) for field in fields):
		frappe.throw(_("{0} is in your household already.").format(full_name))
	return found.name


def get_people(people: list[str]) -> list[dict]:
	"""The details of *people* in that order. The caller checks who may read them."""
	rows = frappe.get_all("Cmp Person", filters={"name": ("in", people)}, fields=PERSON_FIELDS)
	for row in rows:
		row.photo = get_photo_address(row.name, row.photo)
		# An unknown age is stored as 0.
		row.age = row.age if row.birth_date else None
	return sorted(rows, key=lambda row: people.index(row.name))


def get_contacts(people: list[str]) -> dict[str, dict]:
	"""{person: how the camp reaches them, and whether they sign in}."""
	fields = ["name", "primary_email", "primary_phone", "user"]
	return {
		row.name: {
			"primary_email": row.primary_email,
			"primary_phone": row.primary_phone,
			"has_account": bool(row.user),
		}
		for row in frappe.get_all("Cmp Person", filters={"name": ("in", people)}, fields=fields)
	}
