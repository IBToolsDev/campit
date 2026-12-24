# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the Register screens of the web app need: whom a user may register, for which camp weeks, and what each
camp week asks. One read holds all of it, so that the screens after it need no connection. The order itself goes
to campit.orders.place_order, which checks everything again.
"""

from collections.abc import Iterable

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, nowdate

from campit.cmp_camp.derived import ADULT, CHILD, get_grade_choices
from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import (
	NO_OPEN_GROUP,
	find_open_group,
)
from campit.cmp_camp.eligibility import (
	get_camper,
	get_double_booking,
	get_misfit,
	get_offered,
	get_times,
	is_open_for_sign_up,
)
from campit.cmp_camp.household import (
	can_change_household,
	get_family_children,
	get_person,
	speaks_for_themselves,
)
from campit.cmp_camp.questions import get_questions
from campit.cmp_camp.seats import CANCELLED, FEW_LEFT, GENDERS, counts_genders, get_least, get_spots
from campit.cmp_money.amounts import get_paying_organization, get_price
from campit.family import get_people
from campit.payment_mode import is_paid
from campit.public_sessions import get_day_and_hour
from campit.sealed import sealed_request

OPEN, FEW, WAITLIST, REGISTERED, NOT_ELIGIBLE = (
	"Open",
	"Few left",
	"Waitlist",
	"Registered",
	"Not eligible",
)
# What a choice holds for someone who cannot register.
NO_SELECTIONS = {"selections": [], "full_selections": [], "needs_approval": False}
PERSON_FIELDS = ("name", "first_name", "full_name", "grade", "age", "photo")


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_register(session: str | None = None, join_code: str | None = None, again: bool = False) -> dict:
	"""Everything that Register shows. *session* is the camp week that the family came for, and *join_code* the
	code of the group with which it comes. With *again* it has what `register_again.get_proposals` proposes too.

	When families pay for camp, each selection and each extra has a `price`, and the group says whether it `pays`.
	"""
	# Imported late, because campit/register_again.py needs this module.
	from campit.register_again import get_proposals

	user = frappe.session.user
	own = get_person(user)
	fields = ["last_name", "family"]
	me = frappe.db.get_value("Cmp Person", own, fields, as_dict=True) if own else frappe._dict()
	# A child with a login asks a parent, also in campit.orders.place_order.
	adults = [own] if own and speaks_for_themselves(own) else []
	children = get_people(get_family_children(user))
	sessions = get_open_sessions()
	group = find_open_group(join_code) if join_code else None
	spots = get_spots([open_session.name for open_session in sessions], group.name if group else None)
	choices = get_choices(adults + [child.name for child in children], sessions, spots)
	# An adult reads their own name only where an adult can come.
	campers = [
		adult
		for adult in adults
		if any(choice["state"] != NOT_ELIGIBLE for choice in choices[adult].values())
	]
	settings = frappe.get_cached_doc("Cmp Settings")
	return {
		"person": own,
		"household": me.family,
		"last_name": me.last_name,
		"children": get_shown(sorted(children, key=lambda child: str(child.birth_date))),
		"people": get_shown(get_people(campers)),
		"sessions": [describe_session(open_session, spots[open_session.name]) for open_session in sessions],
		"choices": choices,
		"can_add_child": can_change_household(own, me.family) if me.family else bool(adults),
		"grades": get_grade_choices(),
		"cabin_label": settings.cabin_label or _("Cabin"),
		"give_url": settings.give_url or None,
		"group": group
		and {
			"join_code": group.join_code,
			"organization": group.organization_name,
			"session": group.event,
			"travels_together": bool(group.travels_together),
			**({"pays": bool(get_paying_organization(group.name))} if is_paid() else {}),
		},
		"notice": _(NO_OPEN_GROUP)
		if join_code and not group
		else get_notice(own, group.event if group else session, sessions),
		**({"again": get_proposals(sessions, choices, me.family)} if again else {}),
	}


def get_shown(people: list[frappe._dict]) -> list[dict]:
	return [{field: person[field] for field in PERSON_FIELDS} for person in people]


def get_open_sessions() -> list[Document]:
	"""The camp weeks for which families can register now, the next one first."""
	filters = {"publish": 1, "allow_sign_ups": 1, "end_date": (">=", nowdate())}
	names = frappe.get_all("Cmp Session", filters=filters, order_by="start_date, title", pluck="name")
	sessions = (frappe.get_cached_doc("Cmp Session", name) for name in names)
	return [session for session in sessions if is_open_for_sign_up(session)]


def get_selections(session: Document) -> list[str | None]:
	"""What a camper can come as; [None] for a camp week without selections for campers.

	Nobody makes themselves a counselor: the office places the staff.
	"""
	return get_offered(session) or [None]


def get_choices(people: Iterable[str], sessions: list[Document], spots: dict) -> dict[str, dict[str, dict]]:
	"""{person: {session: what this person can do about it}}. Never that the person is on the staff of one."""
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"attendee": ("in", list(people)), "is_staff": 0, "status": ("!=", CANCELLED)},
		fields=["attendee", "event", "status"],
	)
	registered = {(row.attendee, row.event): row.status for row in rows}
	choices = {}
	for person in people:
		camper = get_camper(person)
		choices[person] = {
			session.name: {
				"state": REGISTERED,
				"status": registered[person, session.name],
				"reason": None,
				**NO_SELECTIONS,
			}
			if (person, session.name) in registered
			else get_choice(person, camper, session, spots[session.name])
			for session in sessions
		}
	return choices


def get_choice(person: str, camper: frappe._dict, session: Document, spots: frappe._dict) -> dict:
	"""What *person* can do about *session*, of which *spots* are left."""
	misfits = {selection: get_misfit(camper, session, selection) for selection in get_selections(session)}
	fitting = [selection for selection, misfit in misfits.items() if not misfit]
	clash = get_double_booking(person, session, for_family=True)
	reason = clash or (None if fitting else next(iter(misfits.values())))
	if reason:
		# A week that only the days rule out stays on the screen, so that the family reads why.
		shown = {"is_clash": True} if clash and fitting else {}
		return {"state": NOT_ELIGIBLE, "reason": reason, **shown, **NO_SELECTIONS}

	gender = spots.genders.get(camper.gender) or spots
	left = {
		selection: get_least(spots.left, gender["left"], spots.selections.get(selection, spots)["left"])
		for selection in fitting
	}
	most = None if None in left.values() else max(left.values())
	state = OPEN if most is None or most > FEW_LEFT else FEW if most else WAITLIST
	return {
		**get_preselection(camper, session, fitting),
		"state": state,
		"reason": None,
		"selections": [selection for selection in fitting if selection],
		"full_selections": [selection for selection in fitting if selection and left[selection] == 0],
		"needs_approval": bool(
			session.sign_up_requires_approval or (counts_genders(session) and camper.gender not in GENDERS)
		),
	}


def get_preselection(camper: frappe._dict, session: Document, fitting: list[str | None]) -> dict:
	"""In a family camp, Adult or Child by age, so that a wrong choice takes a tap of its own."""
	if session.session_type != "Family Camp":
		return {}
	name = "Adult" if camper.life_stage == ADULT else "Child"
	# The preset names are in the language of whoever made the camp week.
	selection = next((selection for selection in fitting if selection in (name, _(name))), None)
	return {"preselect": selection} if selection else {}


def describe_session(session: Document, spots: frappe._dict) -> dict:
	starts, ends = get_times(session)
	return {
		**{field: session.get(field) for field in ("name", "title", "session_type", "description")},
		"start_date": str(session.start_date),
		"end_date": str(session.end_date),
		"start_time": session.start_time and str(session.start_time),
		"end_time": session.end_time and str(session.end_time),
		# For a camper who goes home from one camp week and starts the next on the same day.
		"starts": starts.isoformat(),
		"ends": ends.isoformat(),
		"selections": [
			{"selection": row.selection, "description": row.description, **show_price(row, session)}
			for row in session.selections
			if not row.is_staff
		],
		"items": [
			{
				"item": row.item,
				"description": row.description,
				"is_limited": bool(row.is_limited),
				"left": spots["items"][row.item]["left"],
				**show_price(row, session),
			}
			for row in session.items
		],
		"question_set": get_questions(session.question_set) if session.question_set else None,
		"needs_approval": bool(session.sign_up_requires_approval),
		"confirmation_text": session.confirmation_text,
	}


def show_price(row: Document, session: Document) -> dict:
	return {"price": get_price(row, session)} if is_paid() else {}


def get_notice(own: str | None, wanted: str | None, open_sessions: list[Document]) -> str | None:
	"""Why this user, or the camp week *wanted*, has to wait."""
	if not own:
		return _("The camp has not linked your account to a person yet. Please call the camp.")
	if not wanted or wanted in [session.name for session in open_sessions]:
		return None
	fields = ["title", "sign_ups_open_on"]
	session = frappe.db.get_value("Cmp Session", {"name": wanted, "publish": 1}, fields, as_dict=True)
	if not session:
		return _("This camp week is not open for registration.")
	opens_on = session.sign_ups_open_on
	if opens_on and opens_on > now_datetime():
		return _("Registration for {0} opens on {1}.").format(session.title, get_day_and_hour(opens_on))
	return _("Registration for {0} is closed.").format(session.title)
