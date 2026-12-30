# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How a stay at camp begins, ends and is undone: the rules of Cmp Check In. Only campit/arrive.py and
campit/depart.py call these functions, after `duty.check_duty`.

One row is one stay, and a person has at most one row On Site, also when two camp weeks overlap. Nothing is deleted:
an arrival that was wrong is Undone, a release that was wrong is On Site again, and a comment on the row keeps the
reason and what the wrong release said.

How two gates stay apart: each request calls `lock_registrations` or `lock_stays` before the guard and before any other
read. After that, a plain read about these people is right: who is at home with them, who may collect them and who
must not, their registrations and their stays.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.utils import cstr, escape_html, format_datetime, format_time, get_fullname, getdate, now_datetime

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED, UNDONE
from campit.cmp_camp.on_site import CHECK_IN, get_midnight, is_day_session
from campit.cmp_camp.pickup import PICKUP, RESTRICTION
from campit.cmp_camp.seats import CONFIRMED, lock_orders

# Why a stay ended without an adult. The row keeps the English words.
NEXT_WEEK = N_("Stayed for the next camp week")
NOT_RECORDED = N_("The release was not recorded")
MERGED = N_("This person was in Campit twice")
WITHOUT_ADULT = (NEXT_WEEK, NOT_RECORDED, MERGED)
# How long someone at the gate can undo their own tap.
UNDO_MINUTES = 15
STAY_FIELDS = (
	"name",
	"person",
	"registration",
	"event",
	"is_staff",
	"status",
	"arrived_on",
	"checked_in_by",
	"collected_at",
	"released_by",
	"collected_by_name",
	"collected_by",
	"authorized_pickup",
	"group_reservation",
	"overridden_by",
	"override_reason",
	"notes",
	"security_code",
	"client_key",
	"registration.status as registration_status",
	"event.title as session_title",
	"event.session_type as session_type",
	"event.start_date as start_date",
	"event.end_date as end_date",
)
# What a row says about the end of a stay.
END_FIELDS = (
	"collected_at",
	"released_by",
	"collected_by_name",
	"collected_by",
	"authorized_pickup",
	"group_reservation",
	"overridden_by",
	"override_reason",
	"notes",
)


def lock_registrations(registrations: Iterable[str]) -> None:
	"""Before any other read: let nobody else change what decides about the campers of *registrations*."""
	lock_orders()
	filters = {"name": ("in", list(registrations))}
	lock_people(frappe.get_all("Cmp Registration", filters=filters, pluck="attendee"))


def lock_stays(check_ins: Iterable[str]) -> list[frappe._dict]:
	"""The same for the stays *check_ins*, which it returns as they are now, by name. An unknown one is left out."""
	lock_orders()
	filters = {"name": ("in", list(check_ins))}
	lock_people(frappe.get_all(CHECK_IN, filters=filters, pluck="person"))
	return get_stays(filters)


def lock_people(people: Iterable[str]) -> None:
	"""Lock the groups of *people*, their households with everyone in them, the lists of who may collect them and who
	must not, their registrations and their stays, in the order that campit/cmp_camp/seats.py gives.
	"""
	people = set(people)
	if not people:
		return
	places = {"attendee": ("in", sorted(people)), "group_reservation": ("is", "set")}
	groups = frappe.get_all("Cmp Registration", filters=places, pluck="group_reservation", distinct=True)
	if groups:
		lock_rows("Cmp Group Reservation", {"name": ("in", sorted(groups))})
	member = {"parenttype": "Cmp Household", "member": ("in", sorted(people))}
	homes = sorted(set(frappe.get_all("Cmp Household Member", filters=member, pluck="parent")))
	if homes:
		inside = {"parenttype": "Cmp Household", "parent": ("in", homes)}
		lock_rows("Cmp Household", {"name": ("in", homes)})
		lock_rows("Cmp Household Member", inside)
		lock_rows(PICKUP, {"family": ("in", homes)})
		# The brothers and sisters have one day code (campit/cmp_camp/day_codes.py).
		people.update(frappe.get_all("Cmp Household Member", filters=inside, pluck="member"))
	lock_rows("Cmp Household Member", member)
	lock_rows(RESTRICTION, {"child": ("in", sorted(people))})
	lock_rows("Cmp Registration", {"attendee": ("in", sorted(people))})
	lock_rows(CHECK_IN, {"person": ("in", sorted(people))})


def lock_rows(doctype: str, filters: dict) -> None:
	"""Lock the rows that *filters* find. `orders.retry_when_busy` starts over when they changed since this request began:
	a plain read answers from before the wait, and an adult who was just taken off a list would still stand on it.
	"""
	fields = ["name", "modified"]
	stored = frappe.db.get_values(doctype, filters, fields, order_by="name asc", for_update=True)
	if stored != frappe.db.get_values(doctype, filters, fields, order_by="name asc"):
		raise frappe.QueryDeadlockError


def get_stays(filters: dict) -> list[frappe._dict]:
	"""The stays that *filters* find, the first to arrive first."""
	return frappe.get_all(
		CHECK_IN, filters=filters, fields=list(STAY_FIELDS), order_by="arrived_on, creation, name"
	)


def is_left_open(stay: frappe._dict) -> bool:
	"""True for the open *stay* of a day camp on an earlier day: nobody recorded who came for this camper."""
	return is_day_session(stay) and getdate(stay.arrived_on) < getdate()


def can_move_on(stay: frappe._dict) -> bool:
	"""True when the next check-in of this person may end the open *stay*: the camp week is over, or the release of an
	earlier day was forgotten. Someone who serves in two camp weeks at once is here with the first one.
	"""
	return is_left_open(stay) or stay.end_date <= getdate()


def begin(registration: frappe._dict, **values) -> Document:
	"""Let the person of *registration* be here from now on, and end the open stay that is in the way."""
	moment = now_datetime()
	for stay in get_stays({"person": registration.attendee, "status": ON_SITE}):
		end_before(stay, moment)
	check_in = frappe.new_doc(CHECK_IN)
	check_in.save_by_code(
		registration=registration.name,
		person=registration.attendee,
		event=registration.event,
		cabin=registration.cabin,
		is_staff=registration.is_staff,
		status=ON_SITE,
		arrived_on=moment,
		checked_in_by=frappe.session.user,
		**values,
	)
	return check_in


def end_before(stay: frappe._dict, moment: datetime) -> None:
	"""End the open *stay* at *moment*, when the same person arrives again."""
	if is_left_open(stay):
		end(stay, get_midnight(stay.arrived_on), notes=NOT_RECORDED)
	else:
		end(stay, moment, notes=NEXT_WEEK)


def end(stay: frappe._dict, moment: datetime, **values) -> None:
	"""End *stay* at *moment*. *values* say with whom or why."""
	doc = frappe.get_doc(CHECK_IN, stay.name)
	doc.save_by_code(status=RELEASED, collected_at=moment, released_by=frappe.session.user, **values)


def get_beginnings(rows: Iterable[frappe._dict]) -> dict[str, datetime]:
	"""{person: since when they are here without a break} for *rows* of `on_site.get_on_site`: an arrival in the next camp
	week ends the stay of the one before at the same moment.
	"""
	began = {row.person: row.arrived_on for row in rows}
	filters = {"person": ("in", list(began)), "status": RELEASED, "notes": NEXT_WEEK}
	fields = ["person", "arrived_on", "collected_at"]
	for stay in frappe.get_all(CHECK_IN, filters=filters, fields=fields, order_by="arrived_on desc"):
		if stay.collected_at == began[stay.person]:
			began[stay.person] = stay.arrived_on
	return began


def join_stays(person: str) -> None:
	"""After a merge into *person*: end all but the newest of their stays that are open."""
	*older, _newest = get_stays({"person": person, "status": ON_SITE}) or [None]
	for stay in older:
		if is_left_open(stay):
			end_before(stay, now_datetime())
		else:
			end(stay, now_datetime(), notes=NEXT_WEEK if stay.end_date <= getdate() else MERGED)


def get_undo_refusal(stay: frappe._dict, newest: frappe._dict | None, is_manager: bool) -> str | None:
	"""Why the signed-in user cannot undo the last tap on *stay*, or None. *newest* is the last stay of this person."""
	if not newest or stay.name != newest.name:
		return _("Only the newest entry of this person can be undone.")
	if stay.status == RELEASED and stay.registration_status != CONFIRMED:
		return _("The office has to confirm this registration again first.")
	if is_manager:
		return None
	is_open = stay.status == ON_SITE
	user, moment = (stay.checked_in_by, stay.arrived_on) if is_open else (stay.released_by, stay.collected_at)
	is_own = user == frappe.session.user
	if is_own and now_datetime() - moment <= timedelta(minutes=UNDO_MINUTES):
		return None
	return _("You can undo your own tap for {0} minutes. After that, ask a Camp Manager.").format(
		UNDO_MINUTES
	)


def get_newest_stays(people: Iterable[str]) -> dict[str, frappe._dict]:
	"""{person: their last stay that is not Undone}."""
	stays = get_stays({"person": ("in", list(people)), "status": ("!=", UNDONE)})
	return {stay.person: stay for stay in stays}


def undo(stay: frappe._dict, reason: str, is_manager: bool) -> None:
	"""Take back the last tap on *stay*, which is locked: the release, or the arrival."""
	reason = cstr(reason).strip()
	if not reason:
		frappe.throw(_("Write down why."))
	if refusal := get_undo_refusal(stay, get_newest_stays([stay.person]).get(stay.person), is_manager):
		frappe.throw(refusal)
	doc = frappe.get_doc(CHECK_IN, stay.name)
	if stay.status == RELEASED:
		reopen(doc)
		notes = [_("undid the release. Reason: {0}").format(reason), get_end_words(stay)]
		if stay.override_reason:
			notes.append(_("A Camp Manager had written: {0}").format(stay.override_reason))
	else:
		doc.save_by_code(status=UNDONE)
		reopen_the_one_before(stay)
		notes = [_("undid the arrival. Reason: {0}").format(reason)]
	# Frappe sends the text of a Comment to each browser that has the row open, and that of an Info to none.
	doc.add_comment("Info", "<br>".join(escape_html(note) for note in notes))


def get_end_words(stay: frappe._dict) -> str:
	"""When someone left, with whom, and who released them. For the staff."""
	is_today = getdate(stay.collected_at) == getdate()
	moment = (format_time if is_today else format_datetime)(stay.collected_at, "short")
	user = get_fullname(stay.released_by)
	if stay.collected_by_name:
		return _("Left at {0} with {1}. Released by {2}.").format(moment, stay.collected_by_name, user)
	return _("Left at {0}. Released by {1}.").format(moment, user)


def reopen(doc: Document) -> None:
	doc.save_by_code(status=ON_SITE, **dict.fromkeys(END_FIELDS))


def reopen_the_one_before(stay: frappe._dict) -> None:
	"""After the arrival *stay* was undone: open the stay again that it had ended."""
	before = get_newest_stays([stay.person]).get(stay.person)
	was_ended_by_it = before and before.notes in (NEXT_WEEK, NOT_RECORDED) and not before.overridden_by
	if was_ended_by_it and before.status == RELEASED:
		reopen(frappe.get_doc(CHECK_IN, before.name))
