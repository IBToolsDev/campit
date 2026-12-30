# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the nurse decides about the medicines that campers bring: she accepts or refuses each one for a camp week,
adds what no list has, stops it, counts it again and gives it back.

The row of the family stays with the family and counts for each camp week. Each decision makes or changes the copy of
the camp for one registration, whose words nobody changes. What is to be accepted are the rows of the family without
any copy for the registration.
"""

from datetime import date, datetime
from typing import NoReturn

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	add_to_date,
	escape_html,
	get_datetime,
	get_fullname,
	get_time,
	getdate,
	now_datetime,
)

from campit.cmp_camp.on_site import get_stays, is_on_site
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.campers import check_closing, get_known_people
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import CHANGED_MEANWHILE, get_version
from campit.cmp_health.doctype.cmp_medication.cmp_medication import (
	ACCEPTED,
	REFUSED,
	RETURNED,
	STOPPED,
	CmpMedication,
)
from campit.cmp_health.doses import ask, get_count, get_last, note, set_count
from campit.cmp_health.passes import get_days, get_label, get_pass_times, get_slots, get_weeks
from campit.cmp_staff.duty import NURSE, check_duty, refuse_camper
from campit.health_form import MEDICATION_FIELDS, describe, get_tidy_values
from campit.orders import check_key, retry_when_busy
from campit.sealed import sealed_request

MEDICATION = "Cmp Medication"
# What the camp has in its cabinet until it goes home.
WITH_CAMP = (ACCEPTED, STOPPED)
# How long after the last stay a medicine can still go on into the next camp week. A day camper goes home on Friday.
DAYS_BETWEEN_WEEKS = 7


def get_first_doses(
	medicine: CmpMedication | frappe._dict, week: frappe._dict, has_arrived: bool
) -> list[dict]:
	"""The passes of today and tomorrow, of which the nurse chooses the first dose at camp: {first_dose_on, pass_time,
	label, is_next}. The next one that has not begun is hers unless she takes another, because most children had their
	morning dose at home. Before the first day only somebody who *has_arrived* gets one.

	For whom the camp still expects, the next one is not before the camp week begins. Without an Arrive At nobody knows
	when that is, so none is suggested.
	"""
	if medicine.self_carry:
		return []
	now = now_datetime()
	first = getdate(now) if has_arrived else max(getdate(now), week.start_date)
	slots = get_slots(medicine, week, get_days(first, add_days(first, 1)))
	begins = now
	if not has_arrived:
		has_start = week.start_time not in (None, "")
		begins = datetime.combine(week.start_date, get_time(week.start_time)) if has_start else datetime.max
	coming = next((slot for slot in slots if slot.due_on > now and slot.due_on >= begins), None)
	return [
		{
			"first_dose_on": slot.due_on,
			"pass_time": slot.pass_time,
			"label": get_label(slot.pass_time),
			"is_next": slot is coming,
		}
		for slot in slots
	]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def accept(
	registration: str,
	medication: str,
	first_dose_on: str | None,
	count_received: float | str | None,
	count_per_dose: float | str | None,
	modified: str,
) -> str:
	"""Take *medication*, a row of the family that the nurse read as of *modified*, for *registration*. Returns the copy.

	An empty *count_received* means that nobody counts it, such as a cream.
	"""
	place = open_place(registration)
	row = open_family_row(place, medication)
	values = {
		"first_dose_on": check_first_dose(row, place, first_dose_on),
		**get_counts(count_received, count_per_dose),
	}
	if copy := find_answer(place, row, ACCEPTED):
		is_same = all(
			copy[key] == values[key] for key in ("first_dose_on", "count_received", "count_per_dose")
		)
		if not (is_same and copy.owner == frappe.session.user):
			refuse_second(copy)
		return copy.name
	check_is_seen(row, modified)
	return make_copy(place, row, status=ACCEPTED, **values)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def refuse_medicine(registration: str, medication: str, reason: str, modified: str) -> str:
	"""Write down why the camp does not take *medication* for *registration*. Returns the copy."""
	place = open_place(registration)
	row = open_family_row(place, medication)
	reason = check_reason(reason)
	if copy := find_answer(place, row):
		if copy.status != REFUSED or copy.owner != frappe.session.user:
			refuse_second(copy)
		return copy.name
	check_is_seen(row, modified)
	return make_copy(place, row, status=REFUSED, refusal_reason=reason)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def add_medicine(
	registration: str,
	values: dict,
	send_key: str,
	first_dose_on: str | None = None,
	count_received: float | str | None = None,
	count_per_dose: float | str | None = None,
	confirmed: bool = False,
) -> str:
	"""Write down and accept a medicine that is in the bag and on no list. Returns the copy.

	The family gets the row too, for its next camp week. When the camp stopped or refused the medicine of this name
	before, the new words go into the row that is there, or the next camp week would show both.
	"""
	place = open_place(registration)
	check_key(send_key)
	rows = lock_rows(place.person)
	if stored := next((row for row in rows if row.send_key == send_key), None):
		return stored.name

	row = frappe.new_doc(MEDICATION, person=place.person)
	row.update(get_tidy_values(MEDICATION, MEDICATION_FIELDS, values))
	same = [other for other in rows if get_key(other.medication_name) == get_key(row.medication_name)]
	ended = {
		other.family_medication
		for other in same
		if other.registration == place.registration and other.status != ACCEPTED
	}
	again = next((other.name for other in same if other.name in ended), None)
	is_there = any(
		(other.registration == place.registration and other.status == ACCEPTED)
		or (not other.registration and other.name != again)
		for other in same
	)
	if is_there and not confirmed:
		ask("same", _("This camper has this medicine already. Add it once more?"))

	if again:
		words = {field: row.get(field) for field in MEDICATION_FIELDS}
		row = frappe.get_doc(MEDICATION, again, for_update=True)
		row.update(words)
	row.save(ignore_permissions=True)
	return make_copy(
		place,
		row,
		status=ACCEPTED,
		first_dose_on=check_first_dose(row, place, first_dose_on),
		send_key=send_key,
		**get_counts(count_received, count_per_dose),
	)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def take_over(registration: str, first_dose_on: str | None = None) -> list[str]:
	"""Accept for *registration* what the camp has of this camper from the camp week before, with the count that is
	left, when the family still wants it as it is. The older copies are given back. Returns the new ones, and a second
	tap finds nothing to do.

	Before the camper is here nobody knows which doses they get at home, so then it needs *first_dose_on*, from which
	all of them go on.
	"""
	place = open_place(registration)
	rows = lock_rows(place.person)
	older = get_older_copies([place], rows).get(place.registration, [])
	unchanged = [
		frappe.get_doc(MEDICATION, row.name, for_update=True) for row in older if is_unchanged(row, rows)
	]
	since = None if place.has_arrived else check_common_start(unchanged, place, first_dose_on)
	copies = []
	for old in unchanged:
		# The same moment on both, by which `get_counted` finds the new one.
		now = now_datetime()
		values = {
			"accepted_on": now,
			"first_dose_on": get_first_dose_after(old, place, since),
			"count_per_dose": old.count_per_dose,
			"count_received": old.count_left,
			"count_left": old.count_left,
		}
		copies.append(
			make_copy(place, old, status=ACCEPTED, family_medication=old.family_medication, **values)
		)
		old.save_by_code(status=RETURNED, returned_on=now, count_returned=old.count_left)
	return copies


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def stop(medication: str, reason: str) -> None:
	"""End *medication* from now on. The camp keeps it until it goes home."""
	copy = open_copy(medication)
	reason = check_reason(reason)
	if copy.status == STOPPED and copy.stopped_by == frappe.session.user:
		return
	if copy.status != ACCEPTED:
		refuse_second(copy)
	copy.save_by_code(
		status=STOPPED, stopped_on=now_datetime(), stopped_by=frappe.session.user, stop_reason=reason
	)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def count_again(
	medication: str,
	count_left: float | str,
	reason: str | None = None,
	count_per_dose: float | str | None = None,
) -> float:
	"""Keep what the nurse counted, with a *reason* when it is another number than the camp expected. A medicine that
	nobody counted so far needs *count_per_dose*, and is counted from now on.
	"""
	copy = open_copy(medication)
	if copy.status not in WITH_CAMP:
		refuse_second(copy)
	if not copy.count_per_dose:
		copy.db_set(get_counts(count_left, count_per_dose))
		return copy.count_left
	reason = (reason or "").strip()
	if get_count(count_left) != copy.count_left and not reason:
		ask("reason", _("This is another number than expected. Write down why."))
	return set_count(copy, count_left, reason)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def give_back(
	medication: str, count_returned: float | str | None = None, not_returned: str | None = None
) -> None:
	"""The medicine went home with *count_returned* tablets, or with all that are left, or it did not go home, and
	*not_returned* says where it is. Also after the camp week.
	"""
	name = frappe.db.get_value(MEDICATION, medication, "name", for_update=True)
	check_closing()
	copy = name and frappe.get_doc(MEDICATION, name, for_update=True)
	if not copy or not copy.registration:
		refuse_camper()
	if copy.status == RETURNED:
		return
	if copy.status not in WITH_CAMP:
		refuse_second(copy)
	not_returned = (not_returned or "").strip()
	count = 0 if not_returned else copy.count_left
	if copy.count_per_dose and not not_returned and count_returned not in (None, ""):
		count = get_count(count_returned)
	copy.save_by_code(status=RETURNED, returned_on=now_datetime(), count_returned=count)
	if not_returned:
		note(copy, _("Not returned: {0}").format(not_returned))


def open_place(registration: str) -> frappe._dict:
	"""The confirmed place {registration, person, event, week, has_arrived} under a lock, in a camp week of the nurse who
	asks. Two nurses who decide about one camper go one after the other.
	"""
	fields = ["name as registration", "attendee as person", "event", "status"]
	place = frappe.db.get_value("Cmp Registration", registration, fields, as_dict=True, for_update=True)
	weeks = {week.name for week in check_duty(NURSE)}
	if not place or place.status != CONFIRMED or place.event not in weeks:
		refuse_camper()
	return place.update(
		week=get_weeks({place.event})[place.event], has_arrived=bool(is_on_site(registration))
	)


def open_copy(medication: str) -> CmpMedication:
	"""The camp's copy *medication* under a lock, for the nurse on duty. Also one of the camp week before, of somebody
	who has stayed for this one, because its last doses can still wait.
	"""
	name = frappe.db.get_value(MEDICATION, medication, "name", for_update=True)
	weeks = check_duty(NURSE)
	copy = name and frappe.get_doc(MEDICATION, name, for_update=True)
	if not copy or not copy.registration:
		refuse_camper()
	event = frappe.db.get_value("Cmp Registration", copy.registration, "event")
	if event not in {week.name for week in weeks} and copy.person not in get_known_people(weeks):
		if getdate(frappe.db.get_value("Cmp Session", event, "end_date")) < getdate():
			frappe.throw(_("The camp week is over, so Campit writes down nothing more about this medicine."))
		refuse_camper()
	return copy


def get_counted(copy: CmpMedication) -> CmpMedication:
	"""Where the tablets of *copy* are now, under a lock: in the one that took it over for the next camp week, or in
	itself. A dose of the evening before can be written down after that.
	"""
	while copy.status == RETURNED:
		taken_over = {"person": copy.person, "registration": ("is", "set"), "accepted_on": copy.returned_on}
		name = frappe.db.get_value(MEDICATION, taken_over, "name", for_update=True)
		if not name:
			break
		copy = frappe.get_doc(MEDICATION, name, for_update=True)
	return copy


def lock_rows(person: str) -> list[frappe._dict]:
	"""The rows of the family and the copies of *person*, as they are now. A plain read could answer from before this
	request waited for the other nurse.
	"""
	fields = [
		"name",
		"owner",
		"modified_by",
		"person",
		"registration",
		"family_medication",
		*MEDICATION_FIELDS,
		"status",
		"accepted_on",
		"first_dose_on",
		"count_received",
		"count_per_dose",
		"send_key",
	]
	return frappe.db.get_values(MEDICATION, {"person": person}, fields, as_dict=True, for_update=True)


def open_family_row(place: frappe._dict, medication: str) -> CmpMedication:
	name = frappe.db.get_value(MEDICATION, medication, "name", for_update=True)
	row = name and frappe.get_doc(MEDICATION, name, for_update=True)
	if not row or row.registration or row.person != place.person:
		frappe.throw(_(CHANGED_MEANWHILE))
	return row


def find_answer(place: frappe._dict, row: CmpMedication, *statuses: str) -> frappe._dict | None:
	"""The last copy of *row* for this place, or the last one with one of *statuses*."""
	copies = [
		copy
		for copy in lock_rows(place.person)
		if copy.registration == place.registration
		and copy.family_medication == row.name
		and (not statuses or copy.status in statuses)
	]
	return max(copies, key=lambda copy: copy.name, default=None)


def make_copy(place: frappe._dict, row: CmpMedication, **values) -> str:
	"""The camp's copy of *row* for one registration, in the words that it has now."""
	copy = frappe.new_doc(MEDICATION, person=place.person)
	copy.update(get_words(row, getdate()))
	if values["status"] == ACCEPTED:
		copy.update({"accepted_on": now_datetime(), "accepted_by": frappe.session.user})
	copy.save_by_code(
		**{"family_medication": row.name, "registration": place.registration, "event": place.event, **values}
	)
	return copy.name


def get_words(row: CmpMedication | frappe._dict, day: date) -> dict:
	"""What the camp takes over from *row* on *day*. An own time that is the time of a chosen meal belongs to the meal, or
	a new time of this meal in the settings would make two doses out of one.
	"""
	words = describe(row)
	if words["other_time"] not in get_pass_times(row, day):
		words["other_time"] = None
	return words


def refuse_second(copy: CmpMedication | frappe._dict) -> NoReturn:
	"""Another nurse was first, or another tap."""
	frappe.throw(
		_("{0} changed this in the meantime: {1}. Please look at it again.").format(
			escape_html(get_fullname(copy.modified_by)), _(copy.status)
		)
	)


def check_is_seen(row: CmpMedication, modified: str) -> None:
	"""Refuse to accept words that the family changed after the nurse read them."""
	if get_version(modified) != get_version(row.modified):
		frappe.throw(_(CHANGED_MEANWHILE))


def check_reason(reason: str | None) -> str:
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Write down why."))
	return reason


def check_first_dose(
	medicine: CmpMedication, place: frappe._dict, first_dose_on: str | None
) -> datetime | None:
	"""The pass that the nurse chose, or None for a medicine that belongs to no pass."""
	if medicine.self_carry or not get_pass_times(medicine, getdate()):
		return None
	doses = get_first_doses(medicine, place.week, place.has_arrived)
	if not doses and not medicine.is_prn:
		frappe.throw(_("The camper is at home at the times of this medicine, so the camp does not give it."))
	return check_choice(doses, first_dose_on) if doses else None


def check_common_start(
	medicines: list[CmpMedication], place: frappe._dict, first_dose_on: str | None
) -> datetime | None:
	"""The pass from which *medicines* go on together, or None when none of them belongs to a pass."""
	doses = {}
	for medicine in medicines:
		for dose in get_first_doses(medicine, place.week, place.has_arrived):
			doses.setdefault(dose["first_dose_on"], dose)
	doses = [doses[moment] for moment in sorted(doses)]
	coming = next((dose for dose in doses if dose["is_next"]), None)
	doses = [{**dose, "is_next": dose is coming} for dose in doses]
	return check_choice(doses, first_dose_on) if doses else None


def check_choice(doses: list[dict], first_dose_on: str | None) -> datetime:
	"""The one of *doses* that the nurse chose. Without her answer it asks, and `first_doses` in the response has them.
	Nothing is taken for granted here, because a child can have had this dose at home.
	"""
	chosen = get_datetime(first_dose_on) if first_dose_on else None
	if not chosen or chosen not in [dose["first_dose_on"] for dose in doses]:
		frappe.local.response["first_doses"] = doses
		ask("first_dose", _("Choose the first dose at camp."))
	return chosen


def get_counts(count_received: float | str | None, count_per_dose: float | str | None) -> dict[str, float]:
	"""The three counts of a medicine. An empty *count_received* means that nobody counts it, and all three are 0."""
	if count_received in (None, ""):
		return dict.fromkeys(("count_received", "count_left", "count_per_dose"), 0)
	received = get_count(count_received)
	per_dose = get_count(1 if count_per_dose in (None, "") else count_per_dose)
	if not per_dose:
		frappe.throw(_("Type how many the camper takes at once, such as 1 or 0.5."))
	return {"count_received": received, "count_left": received, "count_per_dose": per_dose}


def get_older_copies(places: list[frappe._dict], rows: list[frappe._dict]) -> dict[str, list[frappe._dict]]:
	"""{registration: the copies of the camp week before that nobody took over or gave back}, out of the *rows* of the
	people of *places*. The nurse takes over those that `is_unchanged`. Only when the last stay there ended a few days ago, or a bag of last summer would come back.
	"""
	older = [row for row in rows if row.registration and row.status == ACCEPTED]
	since = add_to_date(now_datetime(), days=-DAYS_BETWEEN_WEEKS)
	recent = {stay.registration for stay in get_stays(list({row.registration for row in older}), since)}
	found = {}
	for place in places:
		answered = {
			row.family_medication
			for row in rows
			if row.registration == place.registration and row.family_medication
		}
		found[place.registration] = [
			row
			for row in older
			if row.person == place.person
			and row.registration != place.registration
			and row.registration in recent
			and row.family_medication not in answered
		]
	return {registration: copies for registration, copies in found.items() if copies}


def is_unchanged(copy: frappe._dict, rows: list[frappe._dict]) -> bool:
	"""Whether the family still has the medicine of the older *copy* among *rows*, in the words that the camp accepted.
	They can have changed or removed it at home since, and then the camp must not go on as before. A new time of a meal
	is no change of theirs.
	"""
	row = next((row for row in rows if row.name == copy.family_medication and not row.registration), None)
	return bool(row) and get_words(row, getdate(copy.accepted_on)) == describe(copy)


def get_first_dose_after(
	old: CmpMedication, place: frappe._dict, since: datetime | None = None
) -> datetime | None:
	"""The first pass of the new camp week for a medicine that goes on: from *since*, which the nurse chose, or else
	after the older stay when the camper just stayed, or after the new arrival, and never one for which the older copy
	has a dose.
	"""
	if old.self_carry:
		return None
	now = now_datetime()
	stays = get_stays([old.registration, place.registration], add_to_date(now, days=-DAYS_BETWEEN_WEEKS))
	ended = [stay.until for stay in stays if stay.registration == old.registration and stay.until]
	came = [stay.start for stay in stays if stay.registration == place.registration]
	start = min(came, default=now)
	if ended and max(ended) <= start and getdate(max(ended)) == getdate(start):
		start = max(ended)
	start = since or start

	days = get_days(getdate(start), add_days(getdate(start), 2))
	done = {
		(dose.dose_date, dose.pass_time)
		for dose in get_last({"medication": old.name, "dose_date": ("in", days)})
	}
	slots = get_slots(old, place.week, days)
	return next(
		(slot.due_on for slot in slots if slot.due_on >= start and (slot.day, slot.pass_time) not in done),
		None,
	)


def get_key(name: str | None) -> str:
	"""The same text for one medicine, however it is written."""
	return " ".join((name or "").casefold().split())
