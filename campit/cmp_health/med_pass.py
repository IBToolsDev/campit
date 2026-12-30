# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Med Pass: the nurse goes through the cabins at breakfast and writes down each dose with one tap.

campit/cmp_health/passes.py says what is due. A dose has the medicine, the day and the name of the pass in its
`dose_key`, so two taps and two nurses give one dose, and the second one reads who was first.
"""

from datetime import date, datetime, time, timedelta

import frappe
from frappe import _
from frappe.utils import add_days, format_datetime, get_datetime, get_fullname, getdate, now_datetime

from campit.cmp_camp.on_site import get_on_site
from campit.cmp_health.campers import check_camper, describe_people, get_known_people, note_read
from campit.cmp_health.counts import count_medicines
from campit.cmp_health.doctype.cmp_medication.cmp_medication import RETURNED, CmpMedication
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import (
	GIVEN,
	HELD,
	MISSED,
	NOT_NEEDED,
	REFUSED,
)
from campit.cmp_health.doses import (
	DOSE,
	ask,
	find_dose,
	get_given,
	get_given_on,
	get_who,
	insert_dose,
	take_from_count,
)
from campit.cmp_health.medicines import check_reason, get_counted, get_key, open_copy
from campit.cmp_health.passes import MARGIN, SHOWN_LATE, get_due, get_label, is_late
from campit.cmp_staff.duty import NURSE, check_duty, is_health_center_on, refuse_camper
from campit.orders import retry_when_busy
from campit.sealed import sealed_request

# What the nurse writes down herself. Missed is for the job, and for her in a correction.
ANSWERS = (GIVEN, REFUSED, HELD, NOT_NEEDED)
# So long after a pass the job writes Missed, and so far back it looks after some nights without it.
MISSED_AFTER = timedelta(hours=6)
DAYS_BACK = 7
# How far back the card says when this medicine was given last.
LAST_GIVEN_WITHIN = timedelta(days=3)
# What a correction takes over from the row that it corrects.
TAKEN_OVER = (
	"person",
	"medication",
	"standing_order",
	"medication_name",
	"dose",
	"dose_given",
	"dose_date",
	"pass_time",
	"due_on",
	"notes",
	"health_visit",
)
SAVEPOINT = "campit_dose"


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_pass(day: str | None = None, pass_time: str | None = None) -> dict:
	"""The pass *pass_time* of *day*, or the one of this hour: {day, pass_time, passes, late, cabins: [{cabin, doses}],
	before_arrival, people: {person: describe_people}}.

	`passes` are those of the day: {pass_time, label, due_on, to_give, is_open}. `late` has what is red or Missed in the
	last 24 hours, from whichever day, and what still waits from yesterday, and it is left out of the cabins. Each dose
	has the medicine, what was recorded, and when the camper had this medicine last, from any list. `not_accepted` is
	how many campers who are here have a medicine that the nurse has neither accepted nor refused, and that shows in no
	pass. `before_arrival` has the doses of this pass for campers who came only after it, by Campit: nobody waits for
	them, and the nurse can still say that she gave one.
	"""
	weeks = check_duty(NURSE)
	note_read("campit.cmp_health.med_pass.get_pass", weeks)
	now = now_datetime()
	day = check_day(day)
	slots = get_shown(
		min(now - SHOWN_LATE, datetime.combine(day, time.min)), datetime.combine(day, time.max), weeks
	)
	late = [
		slot
		for slot in slots
		if now - SHOWN_LATE <= slot.due_on <= now
		and (is_late(slot, now) or (slot.day < getdate(now) and is_waiting(slot)))
	]
	today = [slot for slot in slots if slot.day == day]
	passes = get_passes(today, now)
	chosen = choose_pass(passes, pass_time, now)
	shown = [slot for slot in today if slot.pass_time == chosen and slot not in late]
	before_arrival = [slot for slot in shown if slot.came_on and not slot.dose]

	people = {slot.person for slot in (*late, *shown)}
	given = get_given(list(people), now - LAST_GIVEN_WITHIN)
	on_site = get_on_site()
	here = {row.person for row in on_site}
	people = describe_people(people)

	def describe(slots: list[frappe._dict]) -> list[dict]:
		cards = [describe_slot(slot, given, here) for slot in slots]
		return sorted(cards, key=lambda card: (people[card["person"]]["name"], card["person"]))

	cabins = {}
	for slot in shown:
		if slot not in before_arrival:
			cabins.setdefault(slot.cabin, []).append(slot)
	return {
		"day": day,
		"pass_time": chosen,
		"passes": passes,
		"late": [describe_slot(slot, given, here) for slot in late],
		"cabins": [
			# Those without a cabin stand last, where nobody overlooks them.
			{"cabin": cabin, "doses": describe(cabins[cabin])}
			for cabin in sorted(cabins, key=lambda cabin: (not cabin, cabin or ""))
		],
		"before_arrival": describe(before_arrival),
		"people": people,
		"not_accepted": count_not_accepted(on_site, weeks),
	}


def count_not_accepted(on_site: list[frappe._dict], weeks: list[frappe._dict]) -> int:
	sessions = {week.name for week in weeks}
	found = count_medicines([row.registration for row in on_site if row.event in sessions])
	return sum(bool(medicines["to_accept"]) for medicines in found.values())


def check_day(day: str | None) -> date:
	"""Today, or another day for which the nurse can still write something down."""
	today = getdate()
	day = getdate(day) if day else today
	if not add_days(today, -DAYS_BACK) <= day <= add_days(today, 1):
		frappe.throw(_("Choose a day of the last week."))
	return day


def get_shown(since: datetime, until: datetime, weeks: list[frappe._dict]) -> list[frappe._dict]:
	"""What is due for the people of *weeks*, also with the camp week before of somebody who has stayed for this one."""
	sessions, known = {week.name for week in weeks}, get_known_people(weeks)
	due = get_due(since, until, before_arrival=True)
	return [slot for slot in due if slot.event in sessions or slot.person in known]


def get_passes(slots: list[frappe._dict], now: datetime) -> list[dict]:
	passes = {}
	for slot in slots:
		found = passes.setdefault(
			slot.pass_time,
			{
				"pass_time": slot.pass_time,
				"label": get_label(slot.pass_time),
				"due_on": slot.due_on,
				"to_give": 0,
				"is_open": slot.due_on - MARGIN <= now,
			},
		)
		found["to_give"] += is_waiting(slot)
	return sorted(passes.values(), key=lambda found: found["due_on"])


def is_waiting(slot: frappe._dict) -> bool:
	"""True while the nurse has said nothing about this dose, also when the job has written Missed."""
	if slot.dose:
		return slot.dose.status == MISSED and not slot.dose.corrects
	return not slot.came_on


def choose_pass(passes: list[dict], pass_time: str | None, now: datetime) -> str | None:
	"""The pass that the nurse chose, or the first one that is not over, or the last one of the day."""
	names = [found["pass_time"] for found in passes]
	if pass_time in names:
		return pass_time
	coming = [found["pass_time"] for found in passes if found["due_on"] + MARGIN >= now]
	return next(iter(coming or reversed(names)), None)


def describe_slot(slot: frappe._dict, given: list[frappe._dict], here: set[str]) -> dict:
	medicine = slot.medicine
	key = get_key(medicine.medication_name)
	last = next(
		(row for row in given if row.person == slot.person and get_key(row.medication_name) == key), None
	)
	return {
		"medication": medicine.name,
		"person": slot.person,
		"cabin": slot.cabin,
		"day": slot.day,
		"pass_time": slot.pass_time,
		"label": get_label(slot.pass_time),
		"due_on": slot.due_on,
		"came_on": slot.came_on,
		**{key: medicine[key] for key in ("medication_name", "dose", "route", "reason", "instructions")},
		"count_left": medicine.count_left if medicine.count_per_dose else None,
		"count_per_dose": medicine.count_per_dose or None,
		"last_given": last and last.given_on,
		"is_here": slot.person in here,
		"recorded": describe_dose(slot.dose) if slot.dose else None,
	}


def describe_dose(dose: frappe._dict) -> dict:
	"""What the nurse reads about a dose: who wrote it down, when, and what."""
	return {
		"dose": dose.name,
		"status": dose.status,
		"given_on": dose.given_on,
		"recorded_on": get_datetime(dose.creation),
		# The job that writes Missed is nobody.
		"by": None if dose.status == MISSED and not dose.corrects else get_fullname(dose.owner),
		"why": dose.correction_reason or dose.reason,
		"is_corrected": bool(dose.corrects),
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def record_dose(
	medication: str,
	day: str,
	pass_time: str,
	status: str = GIVEN,
	reason: str | None = None,
	given_on: str | None = None,
	new_count: float | str | None = None,
	confirmed: bool = False,
) -> dict:
	"""Write down what happened with *medication* at the pass *pass_time* of *day*. Returns {recorded, count_left}.

	A second tap changes nothing. When somebody else was first, the refusal has `recorded`, what they wrote. The
	refusal has `asks` when the nurse has to answer something first: "early", before the pass opens, and
	"before_arrival", when the camper came only after it, which *confirmed* answers, "count", when not enough is left,
	which *new_count* answers, and "given_on", when the dose is from an earlier day or from before the arrival.
	Otherwise an empty *given_on* means now.
	"""
	copy = open_copy(medication)
	if status not in ANSWERS:
		frappe.throw(_("Choose what happened with this dose."))
	reason = None if status == GIVEN else check_reason(reason)
	slot = find_slot(copy, check_day(day), pass_time)
	is_before_arrival = bool(slot.came_on and not slot.dose)
	if is_before_arrival and status == GIVEN and not confirmed:
		question = _("Campit has this camper here since {0}. Did you give this dose at camp?")
		ask("before_arrival", question.format(format_datetime(slot.came_on, "short")))
	given_on = get_moment(given_on, slot.due_on, is_before_arrival) if status == GIVEN else None
	check_not_stopped(copy, given_on)

	key = f"{copy.name}|{slot.day}|{slot.pass_time}"
	used = copy.count_per_dose if status == GIVEN else 0
	frappe.db.savepoint(SAVEPOINT)
	dose = insert_dose(
		medication=copy.name,
		person=copy.person,
		registration=copy.registration,
		event=slot.event,
		medication_name=copy.medication_name,
		dose=copy.dose,
		dose_date=slot.day,
		pass_time=slot.pass_time,
		due_on=slot.due_on,
		status=status,
		reason=reason,
		given_on=given_on,
		given_by=frappe.session.user if given_on else None,
		count_used=used,
		dose_key=key,
	)
	if not dose:
		return answer_second(copy, key, status, reason, given_on, new_count)
	try:
		if slot.due_on - MARGIN > now_datetime() and not confirmed:
			ask("early", _("This pass has not begun yet. Is this the right dose?"))
		take_from_count(get_counted(copy), used, new_count)
	except frappe.ValidationError:
		frappe.db.rollback(save_point=SAVEPOINT)
		raise
	return get_answer(copy, dose)


def get_moment(
	given_on: str | datetime | None, due_on: datetime, is_before_arrival: bool = False
) -> datetime:
	"""When a dose of *due_on* was given. Nobody gives a dose of an earlier day now, or one from before the arrival, so it
	asks for the time, or the next dose would seem to come too early.
	"""
	now = now_datetime()
	is_of_earlier_day = getdate(due_on) < getdate(now) and due_on + MARGIN < now
	if not given_on and (is_of_earlier_day or is_before_arrival):
		question = _("This dose was due on {0}. When did the camper get it?")
		ask("given_on", question.format(format_datetime(due_on, "short")))
	return get_given_on(given_on, due_on - timedelta(days=1))


def check_not_stopped(copy: CmpMedication, given_on: datetime | None) -> None:
	"""A dose from before the end can still be written down, and none from after it."""
	if given_on and copy.stopped_on and given_on >= copy.stopped_on:
		frappe.throw(_("This medicine was stopped. Give no more of it."))


def find_slot(copy: CmpMedication, day: date, pass_time: str) -> frappe._dict:
	"""The dose of *copy* that is due at this pass, or that was due before the camper came, or a refusal. What nobody
	should get is not written down as given.
	"""
	start, end = (datetime.combine(day, moment) for moment in (time.min, time.max))
	for slot in get_due(start, end, medication=copy.name, before_arrival=True):
		if slot.pass_time == pass_time:
			return slot
	frappe.throw(_("This medicine is not due at this pass. Please load the list again."))


def answer_second(
	copy: CmpMedication,
	key: str,
	status: str,
	reason: str | None,
	given_on: datetime | None,
	new_count: float | str | None,
) -> dict:
	"""For a dose that has a row already: the same tap once more, a row that the job wrote, or another nurse."""
	dose = find_dose(dose_key=key)
	while newer := find_dose(corrects=dose.name):
		dose = newer
	if dose.status == MISSED and not dose.corrects:
		# Written down late, and the job was faster.
		dose = correct(
			copy, dose, status, given_on, _("Written down later."), reason=reason, new_count=new_count
		)
	elif dose.status != status or dose.owner != frappe.session.user:
		refuse_second_dose(dose)
	return get_answer(copy, dose)


def refuse_second_dose(dose: frappe._dict) -> None:
	frappe.local.response["recorded"] = describe_dose(dose)
	frappe.throw(get_who(dose))


def get_answer(copy: CmpMedication | None, dose: frappe._dict) -> dict:
	"""What the card shows after the tap, so that the list need not load again."""
	counted = copy and get_counted(copy)
	is_counted = counted and counted.count_per_dose
	return {"recorded": describe_dose(dose), "count_left": counted.count_left if is_counted else None}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def correct_dose(
	dose: str,
	status: str,
	given_on: str | None,
	correction_reason: str,
	new_count: float | str | None = None,
) -> dict:
	"""Write a new row that takes the place of *dose*: what really happened, when, and why it was written wrongly.

	Missed says that nobody gave it. The count goes back or down with the correction. Returns {recorded, count_left}.
	"""
	medication = frappe.db.get_value(DOSE, dose, "medication")
	copy = open_copy(medication) if medication else None
	old = find_dose(name=dose)
	if not old:
		refuse_camper()
	if not copy:
		# A dose from a standing order.
		check_camper(old.person)
	if status not in (*ANSWERS, MISSED):
		frappe.throw(_("Choose what happened with this dose."))
	reason = check_reason(correction_reason)
	given_on = given_on or old.given_on
	if status == GIVEN and not (given_on or old.due_on):
		# As needed, and somebody had said that nobody gave it. So the row has no time any more, and now would be wrong.
		ask("given_on", _("When did the camper get it?"))
	# The pass, or the day of a dose as needed.
	moment = old.due_on or datetime.combine(old.dose_date, time.min)
	given_on = get_moment(given_on, moment) if status == GIVEN else None
	return get_answer(copy, correct(copy, old, status, given_on, reason, new_count=new_count))


def correct(
	copy: CmpMedication | None,
	old: frappe._dict,
	status: str,
	given_on: datetime | None,
	correction_reason: str,
	reason: str | None = None,
	new_count: float | str | None = None,
) -> frappe._dict:
	"""Store the row that corrects *old*, or say who has corrected it. The caller holds the lock of the medicine."""
	if copy:
		check_not_stopped(copy, given_on)
	used = copy.count_per_dose if copy and status == GIVEN else 0
	taken_over = {field: old[field] for field in TAKEN_OVER}
	# Why somebody needed a medicine stays true, whatever happened with it.
	is_as_needed = not old.pass_time
	frappe.db.savepoint(SAVEPOINT)
	row = insert_dose(
		**{
			**taken_over,
			**frappe.db.get_value(DOSE, old.name, ["registration", "event", "parent_called"], as_dict=True),
			"status": status,
			"given_on": given_on,
			"given_by": frappe.session.user if given_on else None,
			"count_used": used,
			"reason": old.reason
			if is_as_needed
			else reason or (status != GIVEN and correction_reason) or None,
			"corrects": old.name,
			"correction_reason": correction_reason,
		}
	)
	if not row:
		newer = find_dose(corrects=old.name)
		is_same = (newer.status, newer.given_on, newer.owner) == (status, given_on, frappe.session.user)
		if not is_same:
			refuse_second_dose(newer)
		return newer
	try:
		# What went home cannot go back into the cabinet.
		if copy and (counted := get_counted(copy)).status != RETURNED:
			take_from_count(counted, used - old.count_used, new_count)
	except frappe.ValidationError:
		frappe.db.rollback(save_point=SAVEPOINT)
		raise
	return row


def write_missed_doses() -> None:
	"""Each hour: write Missed for each dose that is more than six hours late and that nobody recorded, also after some
	nights without this job. A dose has one key, so it can run twice, and a nurse who was faster stays first.
	"""
	if not is_health_center_on():
		return
	now = now_datetime()
	for slot in get_due(now - timedelta(days=DAYS_BACK), now - MISSED_AFTER):
		if slot.dose:
			continue
		try:
			write_missed(slot)
			frappe.db.commit()  # nosemgrep: frappe-manual-commit (so that no nurse waits for the whole job)
		except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):
			# The next hour writes it.
			frappe.db.rollback()


def write_missed(slot: frappe._dict) -> None:
	insert_dose(
		medication=slot.medicine.name,
		person=slot.person,
		registration=slot.registration,
		event=slot.event,
		medication_name=slot.medicine.medication_name,
		dose=slot.medicine.dose,
		dose_date=slot.day,
		pass_time=slot.pass_time,
		due_on=slot.due_on,
		status=MISSED,
		dose_key=f"{slot.medicine.name}|{slot.day}|{slot.pass_time}",
	)
