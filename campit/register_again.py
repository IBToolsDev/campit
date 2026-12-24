# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Register Again: whom a family can register again after last season, for which camp weeks, and what it answered then.

It only proposes. The order goes to `orders.place_order` like every other one, which knows nothing of last season.
"""

from collections.abc import Iterable

import frappe
from frappe.model.document import Document

from campit.cmp_camp.derived import get_season
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import CAMP_APP
from campit.cmp_camp.eligibility import get_times
from campit.cmp_camp.household import get_family_children, get_person, speaks_for_themselves
from campit.cmp_camp.last_answers import can_read, get_fitting
from campit.cmp_camp.seasons import get_back, get_coming_season, get_kind, get_last_season
from campit.cmp_camp.seats import CONFIRMED, get_spots
from campit.home import get_own_registrations
from campit.register import NOT_ELIGIBLE, REGISTERED, WAITLIST, get_choices


def get_invited(sessions: list[Document]) -> list[dict]:
	"""{person, first_name} of each one whom Home invites to register again, when *sessions* are open."""
	weeks = get_coming_weeks(sessions)
	places = get_last_places(weeks)
	if not places:
		return []
	choices = get_choices(places, weeks, get_spots([week.name for week in weeks]))
	returning = get_returning(places, weeks, choices)
	people = {"name": ("in", list(returning))}
	names = dict(frappe.get_all("Cmp Person", people, ["name", "first_name"], as_list=True))
	return [{"person": person, "first_name": names[person]} for person in returning]


def get_proposals(sessions: list[Document], choices: dict, household: str | None) -> dict[str, dict]:
	"""{person: {weeks, came_with, answers}} of each one whom the signed-in user can register again for *household*.

	`weeks` is what stands ready to tick, `came_with` the group of last season, and `answers` what
	`last_answers.get_fitting` gives for each form. *choices* is what `register.get_choices` says about *sessions*.
	"""
	weeks = get_coming_weeks(sessions)
	returning = get_returning(get_last_places(weeks), weeks, choices)
	groups = {place.group_reservation for places in returning.values() for place in places}
	fields = ["name", "organization.organization_name as organization"]
	groups = dict(
		frappe.get_all("Cmp Group Reservation", {"name": ("in", list(groups))}, fields, as_list=True)
	)
	forms = {session.question_set for session in sessions if session.question_set}
	answers = get_answers(returning, forms, household)
	return {
		person: {
			"weeks": choose_weeks(places, weeks, choices[person]),
			"came_with": next(
				(groups[place.group_reservation] for place in places if place.group_reservation in groups),
				None,
			),
			"answers": answers[person],
		}
		for person, places in returning.items()
	}


def get_coming_weeks(sessions: list[Document]) -> list[Document]:
	season = get_coming_season()
	return [session for session in sessions if get_season(session.start_date)[0] == season]


def get_last_places(weeks: list[Document]) -> dict[str, list[frappe._dict]]:
	"""{person: the places that they had last season, the first camp week first} of those whom the signed-in user sees
	and may register, when there are *weeks* to register for. Without the kinds of camps for which they are back.
	"""
	season = get_last_season() if weeks else None
	if not season:
		return {}
	rows = get_own_registrations(
		{"status": CONFIRMED, "is_staff": 0, "event.start_date": ("between", get_season(season))}
	)
	user = frappe.session.user
	own, children = get_person(user), get_family_children(user)
	back = get_back({row.attendee for row in rows}, get_coming_season())
	places = {}
	for row in rows:
		# As in `register.get_register`: a child with a login asks a parent.
		may_register = row.attendee in children or (row.attendee == own and speaks_for_themselves(own))
		if may_register and get_kind(row.session_type) not in back[row.attendee]:
			places.setdefault(row.attendee, []).append(row)
	return places


def get_returning(
	places: dict[str, list[frappe._dict]], weeks: list[Document], choices: dict
) -> dict[str, list[frappe._dict]]:
	"""Those of *places* whose person can join one of *weeks*, full or not, that is the kind of camp they came to."""
	kinds = {
		person: {get_kind(week.session_type) for week in weeks if can_join(choices[person][week.name])}
		for person in places
	}
	return {
		person: rows
		for person, rows in places.items()
		if any(get_kind(row.session_type) in kinds[person] for row in rows)
	}


def can_join(choice: dict) -> bool:
	return choice["state"] not in (REGISTERED, NOT_ELIGIBLE)


def choose_weeks(places: list[frappe._dict], weeks: list[Document], choices: dict[str, dict]) -> list[dict]:
	"""{session, selection} of the camp week that stands ready for each of *places*, the last ones of one camper: the copy
	of the camp week of last season when the camper can join it, or else the first of *weeks* with its type.

	One that is full only shows its waitlist, and two on the same days are never both ready.
	"""
	fitting = [week for week in weeks if can_join(choices[week.name])]
	copies = {
		place.name: next((week for week in fitting if place.session in get_origins(week)), None)
		for place in places
	}
	chosen = {}
	# The copies come first, so that no other camp week takes their days.
	for place in sorted(places, key=lambda place: not copies[place.name]):
		free = [
			week for week in fitting if not any(is_same_time(week, choice[0]) for choice in chosen.values())
		]
		week = copies[place.name] or next(
			(week for week in free if week.session_type == place.session_type), None
		)
		if week not in free:
			continue
		choice = choices[week.name]
		selection = choose_selection(choice, place.selection)
		if choice["state"] != WAITLIST and selection not in choice["full_selections"]:
			chosen[week.name] = (week, selection)
	return [{"session": name, "selection": selection} for name, (_week, selection) in chosen.items()]


def choose_selection(choice: dict, last: str | None) -> str | None:
	"""What the camper comes as: Adult or Child by age in a family camp, or else the same as *last*. None when the family
	has to choose, and for a camp week without selections."""
	offered = choice["selections"]
	if preselect := choice.get("preselect"):
		return preselect
	return last if last in offered else offered[0] if len(offered) == 1 else None


def is_same_time(session: Document, other: Document) -> bool:
	(start, end), (other_start, other_end) = get_times(session), get_times(other)
	return start < other_end and other_start < end


def get_origins(session: Document) -> list[str]:
	"""The camp week of which *session* is a copy, the one of which that is a copy, and so on."""
	origins, origin = [], session.copied_from
	while origin and origin not in origins:
		origins.append(origin)
		origin = frappe.get_cached_value("Cmp Session", origin, "copied_from")
	return origins


def get_answers(people: Iterable[str], forms: set[str], household: str | None) -> dict[str, dict[str, dict]]:
	"""{person: {form: what `last_answers.get_fitting` gives}}, from the newest registration with answers to the form that
	the signed-in user may read.
	"""
	found = {person: {} for person in people}
	filters = {"attendee": ("in", list(found)), "source": CAMP_APP, "event.question_set": ("in", list(forms))}
	fields = ["name", "attendee", "household", "owner", "event.question_set as form"]
	reader = get_person(frappe.session.user)
	rows = frappe.get_all(
		"Cmp Registration", filters=filters, fields=fields, order_by="creation desc, name desc"
	)
	for row in rows:
		if row.form in found[row.attendee]:
			continue
		# Not `person`, because a camper who moves takes the registration along to somebody else.
		giver = get_person(row.owner)
		is_confidential = frappe.get_cached_value("Cmp Question Set", row.form, "is_confidential")
		if not can_read(reader, giver, row.attendee, row.household, household, bool(is_confidential)):
			continue
		answers = frappe.get_all(
			"Cmp Answer",
			filters={"parenttype": "Cmp Registration", "parent": row.name},
			fields=["question", "label", "answer"],
		)
		if answers:
			found[row.attendee][row.form] = get_fitting(row.form, answers)
	return found
