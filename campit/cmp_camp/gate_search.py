# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What Arrive and Depart share: the guard of a tap, the search, and the cards that it gives.

A search finds the campers and the staff of the camp weeks in which the gate works now, by their name, by the name or
the phone of an adult in one of their households, by the name of their group, or by their pass. A card is a household,
a group that travels together, or the staff of a camp week. The pass proves nothing: it only finds the card.
"""

from collections.abc import Callable, Iterable

import frappe
from frappe import _
from frappe.query_builder import DocType

from campit.cmp_camp.derived import CHILD, is_adult
from campit.cmp_camp.pickup import get_digits, get_name_key, get_names
from campit.cmp_camp.seats import CANCELLED
from campit.cmp_staff.duty import (
	GATE,
	MANAGER_ROLE,
	check_duty,
	get_current_roles,
	get_hidden_children,
	refuse_camper,
)
from campit.photos import get_address

MOST_CARDS = 20
FEWEST_LETTERS, FEWEST_DIGITS = 2, 4
HOUSEHOLD, GROUP, STAFF = "household", "group", "staff"
PERSON_FIELDS = ("first_name", "middle_name", "last_name", "nickname", "primary_phone")
ROW_FIELDS = (
	"name",
	"attendee",
	"attendee_name",
	"household",
	"household.family_name as family_name",
	"event",
	"event.title as session_title",
	"selection",
	"is_staff",
	"status",
	"hold_expires_on",
	"cabin",
	"group_reservation",
	"pass_key",
	"attendee.photo as photo",
	"attendee.birth_date as birth_date",
	"attendee.life_stage as life_stage",
	*(f"attendee.{field} as {field}" for field in PERSON_FIELDS),
)


def read_names(names: str | list[str]) -> list[str]:
	"""The names of the records in a tap, each once."""
	names = frappe.parse_json(names)
	if not isinstance(names, list) or not names or not all(isinstance(name, str) for name in names):
		refuse_camper()
	return list(dict.fromkeys(names))


def is_camp_manager() -> bool:
	return MANAGER_ROLE in get_current_roles()


def check_camp_manager() -> None:
	"""Refuse what only a Camp Manager may do at the gate, on their own phone."""
	if not is_camp_manager():
		frappe.throw(_("Only a Camp Manager can do this. Call the director."), frappe.PermissionError)


def get_checked_rows(registrations: list[str], weeks: list[frappe._dict]) -> list[frappe._dict]:
	"""The rows of *registrations*, or a refusal when one is of another camp week or of a child whom the user may not
	see, in the words for one who does not exist.
	"""
	rows = get_rows(weeks, {"name": ("in", registrations)})
	if len(rows) < len(registrations):
		refuse_camper()
	return rows


def get_rows(weeks: Iterable[frappe._dict], filters: dict | None = None) -> list[frappe._dict]:
	"""The registrations of *weeks*, by name, without a child from whom a pickup restriction keeps the user."""
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"event": ("in", [week.name for week in weeks]), **(filters or {})},
		fields=list(ROW_FIELDS),
		order_by="attendee_name, name",
	)
	hidden = get_hidden_children()
	return [row for row in rows if row.attendee not in hidden]


def goes_alone(row: frappe._dict) -> bool:
	"""True for an adult, who comes and goes without a list."""
	return is_adult(row.life_stage, row.birth_date)


class Search:
	"""What someone typed at the gate: words of a name, or the digits of a phone number."""

	def __init__(self, text: str):
		self.words = [key for word in text.split() if (key := get_name_key(word))]
		digits = "" if any(sign.isalpha() for sign in text) else get_digits(text)
		self.digits = digits.lstrip("0") if len(digits) >= FEWEST_DIGITS else ""
		self.is_too_short = not self.digits and (
			len("".join(self.words)) < FEWEST_LETTERS or not any(sign.isalpha() for sign in text)
		)

	def rank_person(self, person: frappe._dict) -> int | None:
		"""0 when each word begins a name of *person*, 1 when they are somewhere in it, and None for no match."""
		if self.digits:
			return 0 if self.digits in get_digits(person.primary_phone) else None
		parts = [get_name_key(person[field]) for field in PERSON_FIELDS[:-1]]
		return self.rank([*parts, *get_names(person)])

	def rank_name(self, name: str) -> int | None:
		return None if self.digits else self.rank([get_name_key(word) for word in name.split()])

	def rank(self, parts: list[str]) -> int | None:
		if all(any(part.startswith(word) for part in parts) for word in self.words):
			return 0
		return 1 if all(any(word in part for part in parts) for word in self.words) else None


def find_cards(
	rows: list[frappe._dict], groups: dict[str, frappe._dict], text: str
) -> tuple[dict[tuple, list[frappe._dict]], bool]:
	"""{key of a card: its rows} for what someone typed, the best match first, and whether there are more than
	MOST_CARDS. A card of the staff has only those whom the *text* means.
	"""
	search = Search(text)
	if search.is_too_short:
		return {}, False
	adults = get_adults(rows)
	ranks, found_staff = {}, set()
	for row in rows:
		found = [(get_key(row), search.rank_person(row))]
		if row.is_staff:
			if found[0][1] is not None:
				found_staff.add(row.name)
		else:
			found += [(get_key(row), search.rank_person(adult)) for adult in adults.get(row.attendee, ())]
			if group := groups.get(row.group_reservation):
				key = (GROUP, group.name) if group.travels_together else get_key(row)
				found.append((key, search.rank_name(group.organization_name)))
		for key, rank in found:
			if rank is not None:
				ranks[key] = min(rank, ranks.get(key, rank))

	cards = group_rows(rows, groups)
	# `sorted` keeps the order of the names inside each rank.
	keys = sorted((key for key in cards if key in ranks), key=ranks.get)
	best = {key: cards[key] for key in keys[:MOST_CARDS]}
	for key in best:
		if key[0] == STAFF:
			best[key] = [row for row in best[key] if row.name in found_staff]
	return best, len(keys) > MOST_CARDS


def find_pass(rows: list[frappe._dict], pass_key: str) -> dict[tuple, list[frappe._dict]]:
	"""The card of whoever has the pass *pass_key*, or a refusal."""
	owner = next((row for row in rows if row.pass_key and row.pass_key == pass_key.strip()), None)
	if not owner:
		frappe.throw(_("We can't find this pass. Please search by name."), frappe.DoesNotExistError)
	if owner.is_staff:
		return {get_key(owner): [owner]}
	return {get_key(owner): [row for row in rows if get_key(row) == get_key(owner)]}


def get_key(row: frappe._dict) -> tuple:
	"""The card of the staff of a camp week, or of a household. Someone without a household has a card alone."""
	return (STAFF, row.event) if row.is_staff else (HOUSEHOLD, row.household or row.attendee)


def group_rows(rows: list[frappe._dict], groups: dict[str, frappe._dict]) -> dict[tuple, list[frappe._dict]]:
	"""{key of a card: its rows}. A camper of a group that travels together is on two cards."""
	cards = {}
	for row in rows:
		cards.setdefault(get_key(row), []).append(row)
		group = groups.get(row.group_reservation)
		if group and group.travels_together:
			cards.setdefault((GROUP, group.name), []).append(row)
	return cards


def leave_out_cancelled(rows: list[frappe._dict]) -> list[frappe._dict]:
	"""*rows* without a cancelled registration of someone who has another one for the same camp week."""
	kept = {(row.attendee, row.event) for row in rows if row.status != CANCELLED}
	return [row for row in rows if row.status != CANCELLED or (row.attendee, row.event) not in kept]


def get_groups(rows: Iterable[frappe._dict]) -> dict[str, frappe._dict]:
	"""{group reservation: name, organization_name, leader, travels_together} of the campers in *rows*."""
	names = list({row.group_reservation for row in rows if row.group_reservation})
	groups = frappe.get_all(
		"Cmp Group Reservation",
		filters={"name": ("in", names), "status": ("!=", CANCELLED)},
		fields=[
			"name",
			"leader",
			"travels_together",
			"organization.organization_name as organization_name",
		],
	)
	for group in groups:
		group.travels_together = bool(group.travels_together and group.leader)
	return {group.name: group for group in groups}


def get_adults(rows: Iterable[frappe._dict]) -> dict[str, list[frappe._dict]]:
	"""{child: the grown people of each of their households}, to search by. Who may collect the child is another question."""
	Child, Adult, Person = (
		DocType("Cmp Household Member").as_("child"),
		DocType("Cmp Household Member").as_("adult"),
		DocType("Cmp Person"),
	)
	found = (
		frappe.qb.from_(Child)
		.join(Adult)
		.on((Adult.parent == Child.parent) & (Adult.parenttype == Child.parenttype))
		.join(Person)
		.on(Person.name == Adult.member)
		.select(Child.member.as_("child"), *(Person[field] for field in PERSON_FIELDS))
		.where((Child.parenttype == "Cmp Household") & (Adult.household_role != CHILD))
		.where(Child.member.isin(list({row.attendee for row in rows if not row.is_staff}) or [""]))
		.run(as_dict=True)
	)
	adults = {}
	for adult in found:
		adults.setdefault(adult.child, []).append(adult)
	return adults


def make_cards(
	cards: dict[tuple, list[frappe._dict]],
	groups: dict[str, frappe._dict],
	make_person: Callable[[frappe._dict], dict],
) -> list[dict]:
	"""*cards* for the app: {kind, key, title, people}."""
	return [
		{
			"kind": kind,
			"key": f"{kind}:{name}",
			"title": get_title(kind, name, rows[0], groups),
			"people": [make_person(row) for row in rows],
		}
		for (kind, name), rows in cards.items()
	]


def get_title(kind: str, name: str, row: frappe._dict, groups: dict[str, frappe._dict]) -> str:
	if kind == GROUP:
		return groups[name].organization_name
	if kind == STAFF:
		return _("Staff of {0}").format(row.session_title)
	return row.family_name or row.attendee_name


def describe(row: frappe._dict) -> dict:
	"""What each card says about the person of *row*."""
	return {
		"registration": row.name,
		"name": row.attendee_name,
		"first_name": row.first_name,
		"photo": get_address("campit.staff_app.get_camper_photo", row.photo, person=row.attendee),
		"session": row.event,
		"session_title": row.session_title,
		"cabin": row.cabin,
		"position": row.selection if row.is_staff else None,
	}


def get_gate_weeks() -> list[frappe._dict]:
	return check_duty(GATE)


def count_words(number: int, one: str, many: str) -> str | None:
	"""*many* with the *number* in it, *one* for one, and None for none."""
	if not number:
		return None
	return one if number == 1 else many.format(number)


def get_other_manager_words(name: str) -> str:
	"""The refusal for a Camp Manager who must not collect the child *name*: they neither release them nor undo it."""
	return _("Another Camp Manager has to release {0}.").format(name)


def get_changed_words() -> str:
	return _("This changed in the meantime. Please search again.")
