# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who sleeps in which cabin during a camp week, and what a cabin does on each day of it.

`place` is the only way into a cabin. `cabin` is a protected field of a registration, so no form, list or import
goes around `get_refusal`. The board (campit/cmp_camp/page/camp_cabin_board/) only draws what `get_board` says.

A cabin has beds for campers, and a counselor who sleeps there takes none of them. In staff housing it is the other
way round. The beds count over every camp week on the same days, and someone who serves in two of them needs one bed.

The schedule of a camp week is a table on it. `get_lines` says which lines are for a cabin, and Fill Rotation writes the
lines in which the cabins take turns at the activities.
"""

import re
from collections.abc import Iterable
from datetime import date, datetime
from itertools import pairwise

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_months, cint, get_time, getdate

from campit.cmp_camp.derived import get_age, get_grade
from campit.cmp_camp.eligibility import SUMMER_MONTHS, get_overlaps
from campit.cmp_camp.pickup import get_all_restricted_children, get_details, get_name_key, get_names
from campit.cmp_camp.seats import CONFIRMED, GENDERS, PENDING, get_genders, lock_sessions
from campit.cmp_staff.clearance import get_cleared
from campit.cmp_staff.duty import COUNSELOR, check_duty
from campit.orders import retry_when_busy
from campit.public_sessions import get_who
from campit.sealed import sealed_request

CABIN, REGISTRATION = "Cmp Cabin", "Cmp Registration"
# Who has a place in the camp week, and so may have a bed.
PLACED = (CONFIRMED, PENDING)
# Between two names in what a family writes. A hyphen, an apostrophe and a period can be a part of one.
NAME_ENDS = re.compile(r"[\s,;:&/+()!?\"]+")
# The most words that one name has.
LONGEST_NAME = 6
# Audiences of a line of the schedule. A line for girls or boys is for the cabins that they sleep in.
OF_ONE_CABIN = "Cabin"
FOR_CAMPERS = {"Female": {"Girls"}, "Male": {"Boys"}}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_board(session: str) -> dict:
	"""The camp week *session* for the cabin board: {session, cabin_label, people, cabins}.

	Each of `people` has a place in the camp week, with or without a cabin, and `warning` says what `place` would refuse
	about them today. Each of `cabins` has `who` it is for, `taken`, its beds that are not free, and `elsewhere`, how many
	of these the people of other camp weeks on the same days take.
	"""
	frappe.only_for("Camp Manager")
	week = frappe.get_doc("Cmp Session", session)
	cabins = {cabin.name: cabin for cabin in get_cabins()}
	inside = get_inside(week, cabins)
	people = get_people(week)
	details = {row.name: row for rows in inside.values() for row in rows}
	for person in people:
		cabin = cabins.get(person.cabin)
		row = details.get(person.registration)
		person.warning = cabin and get_misfit(cabin, row, inside[cabin.name])
		person.is_outside = bool(cabin) and is_outside(cabin, person)
	return {
		"session": {key: week.get(key) for key in ("name", "title", "start_date", "end_date")},
		"cabin_label": frappe.get_cached_doc("Cmp Settings").cabin_label or _("Cabin"),
		"people": people,
		"cabins": [
			describe_cabin(cabin, inside[cabin.name], week)
			for cabin in cabins.values()
			# Someone in a cabin that is switched off must not vanish from the board.
			if cabin.is_active or inside[cabin.name]
		],
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def place(session: str, registrations: str | dict[str, str | None], cabin: str | None = None) -> dict:
	"""Move people of the camp week *session* into *cabin*, or out of their cabin without one.

	*registrations* is {registration: the cabin that the office saw}. They go in one after the other as long as they
	fit: {placed: [registration], refused: [{registration, why}]}.
	"""
	week = lock_sessions([session]).get(session)
	frappe.only_for("Camp Manager")
	if not week:
		frappe.throw(_("Choose a camp week."))
	cabin = cabin or None
	target = cabin and frappe.get_doc(CABIN, cabin, for_update=True)
	inside = get_inside(week, [cabin], for_update=True)[cabin] if cabin else []
	seen = frappe.parse_json(registrations)
	coming = {row.name: row for row in add_details(get_rows({"name": ("in", list(seen))}, for_update=True))}

	placed, refused = [], []
	for name, shown in seen.items():
		row = coming.get(name)
		why = get_change(week, row, shown)
		if not why and row.cabin != cabin:
			why = target and get_refusal(target, row, inside)
			if not why:
				registration = frappe.get_doc(REGISTRATION, name, for_update=True)
				# The bed was one of the cabin that they leave.
				registration.save_by_code(cabin=cabin, bed_label=None)
				inside.append(row)
		if why:
			refused.append({"registration": name, "why": why})
		else:
			placed.append(name)
	return {"placed": placed, "refused": refused}


def get_change(week: Document, row: frappe._dict | None, shown: str | None) -> str | None:
	"""What has happened to a registration since the office saw it in the cabin *shown*, or None."""
	if not row or row.event != week.name or row.status not in PLACED:
		return _("They have no place in this camp week any more.")
	if row.cabin != (shown or None):
		return _("Someone else has just moved them.")
	return None


def get_refusal(cabin: Document, row: frappe._dict, inside: list[frappe._dict]) -> str | None:
	"""Why the registration *row* cannot go into *cabin*, where *inside* sleep, or None."""
	if not cabin.is_active:
		return _("{0} is switched off.").format(cabin.name)
	if misfit := get_misfit(cabin, row, inside):
		return misfit
	beds, needed = count_beds(cabin, inside), count_beds(cabin, [*inside, row])
	if beds < needed and 0 < cint(cabin.capacity) < needed:
		return _("{0} is full.").format(cabin.name)
	return None


def get_misfit(cabin: Document, row: frappe._dict, inside: list[frappe._dict]) -> str | None:
	"""Why the registration *row* must not sleep in *cabin* together with *inside*, or None. Beds are another question."""
	if cabin.is_staff_housing and not row.is_staff:
		return _("Only staff sleep in {0}.").format(cabin.name)
	# The office may not know the gender yet: the board shows that, and refuses nobody.
	if {cabin.gender, row.gender} == set(GENDERS):
		return (
			_("{0} is for girls and women.") if cabin.gender == "Female" else _("{0} is for boys and men.")
		).format(cabin.name)
	if any(other.attendee in row.kept_from or row.attendee in other.kept_from for other in inside):
		return _("These two can't share a cabin. See the pickup restrictions.")
	return None


def describe_cabin(cabin: frappe._dict, inside: list[frappe._dict], week: Document) -> frappe._dict:
	taken = count_beds(cabin, inside)
	own = count_beds(cabin, [row for row in inside if row.event == week.name])
	return cabin.update(who=get_who(cabin), taken=taken, elsewhere=taken - own)


def count_beds(cabin: Document | frappe._dict, rows: Iterable[frappe._dict]) -> int:
	"""How many beds of *cabin* the people of *rows* take."""
	return len({row.attendee for row in rows if bool(row.is_staff) == bool(cabin.is_staff_housing)})


def get_inside(
	week: Document, cabins: Iterable[str], for_update: bool = False
) -> dict[str, list[frappe._dict]]:
	"""{cabin: who sleeps there during *week*, with this or another camp week}, as `add_details` gives them.

	*for_update* is for a check under the locks of `place`.
	"""
	inside = {cabin: [] for cabin in cabins}
	near = {"start_date": ("<=", week.end_date), "end_date": (">=", week.start_date)}
	same_days = get_overlaps(week, frappe.get_all("Cmp Session", filters=near, pluck="name"))
	filters = {
		"cabin": ("in", list(inside)),
		"event": ("in", [other.name for other in same_days]),
		"status": ("in", PLACED),
	}
	for row in add_details(get_rows(filters, for_update)):
		inside[row.cabin].append(row)
	return inside


def get_rows(filters: dict, for_update: bool) -> list[frappe._dict]:
	fields = ["name", "attendee", "event", "status", "cabin", "is_staff"]
	return frappe.db.get_values(
		REGISTRATION, filters, fields, order_by="name asc", for_update=for_update, as_dict=True
	)


def add_details(rows: list[frappe._dict]) -> list[frappe._dict]:
	"""*rows* of registrations with the `gender` of each person, and `kept_from`: the children whom they must not
	collect. The caller must not pass on more than that two people cannot share a cabin.
	"""
	people = {row.attendee for row in rows}
	genders, kept = get_genders(people, for_update=False), get_all_restricted_children(people)
	return [row.update(gender=genders[row.attendee], kept_from=kept[row.attendee]) for row in rows]


def get_cabins() -> list[frappe._dict]:
	fields = [
		"name",
		"cabin_type",
		"area",
		"gender",
		"capacity",
		"is_staff_housing",
		"is_active",
		"min_age",
		"max_age",
		"min_grade",
		"max_grade",
	]
	return frappe.get_all(CABIN, fields=fields, order_by="is_staff_housing, area, name")


def get_people(week: Document) -> list[frappe._dict]:
	"""Everyone with a place in *week* as the board shows them, by last name and household."""
	rows = frappe.get_all(
		REGISTRATION,
		filters={"event": week.name, "status": ("in", PLACED)},
		fields=[
			"name as registration",
			"attendee",
			"attendee_name as name",
			"attendee.gender as gender",
			"attendee.birth_date as birth_date",
			"attendee.graduation_year as graduation_year",
			"household",
			"household.family_name as household_name",
			"organization",
			"group_reservation.organization as group_organization",
			"is_staff",
			"selection",
			"event",
			"status",
			"cabin",
			"bed_label",
			"roommate_request",
		],
		order_by="attendee.last_name, household, attendee.first_name, name",
	)
	cleared = get_cleared(row.copy().update(name=row.registration) for row in rows if row.is_staff)
	churches = dict(frappe.get_all("Cmp Organization", fields=["name", "organization_name"], as_list=True))
	school_day = add_months(week.start_date, SUMMER_MONTHS)
	for row in rows:
		church = row.pop("organization") or row.pop("group_organization")
		row.update(
			church=churches.get(church),
			age=get_age(row.pop("birth_date"), week.start_date),
			grade=get_grade(row.pop("graduation_year"), school_day),
			is_cleared=cleared.get(row.registration, True),
		)
	add_requests(rows)
	return rows


def add_requests(people: list[frappe._dict]) -> None:
	"""Give each of *people* `friends`, the registrations of those campers whom their family names in full as a
	cabin mate, and `is_met`: True when all of them share the cabin, None when the text names nobody for certain.
	"""
	campers = [row for row in people if not row.is_staff]
	details = get_details(row.attendee for row in campers)
	named: dict[str, list[frappe._dict]] = {}
	for row in campers:
		person = details[row.attendee]
		# A first name alone means nobody for certain.
		for key in get_names(person) if person.last_name else ():
			named.setdefault(key, []).append(row)
	for row in people:
		found = [named[key] for key in find_names(row.roommate_request, named)]
		friends = [rows[0] for rows in found if len(rows) == 1 and rows[0] is not row]
		row.friends = list(dict.fromkeys(friend.registration for friend in friends))
		is_met = bool(row.cabin) and all(friend.cabin == row.cabin for friend in friends)
		row.is_met = is_met if friends else None


def find_names(text: str | None, names: Iterable[str]) -> list[str]:
	"""Those of *names*, which `pickup.get_name_key` made, that *text* has as whole words."""
	words = [key for word in NAME_ENDS.split(text or "") if (key := get_name_key(word))]
	found, start = [], 0
	while start < len(words):
		ends = range(min(start + LONGEST_NAME, len(words)), start, -1)
		# The longest one, so that Anna Smith Jones does not mean Anna Smith.
		end = next((end for end in ends if "".join(words[start:end]) in names), None)
		if end:
			found.append("".join(words[start:end]))
		start = end or start + 1
	return found


def is_outside(cabin: frappe._dict, person: frappe._dict) -> bool:
	"""True for a camper whose age or grade is not one that *cabin* is for. It stops nobody."""
	grades = frappe.get_meta(CABIN).get_field("min_grade").options.split("\n")
	limits = [(person.age, cabin.min_age, cabin.max_age)]
	if person.grade in grades:
		limits.append(
			[grades.index(grade or "") for grade in (person.grade, cabin.min_grade, cabin.max_grade)]
		)
	return not person.is_staff and any(
		value is not None and (value < low or 0 < high < value) for value, low, high in limits
	)


@frappe.whitelist(methods=["GET"])
def get_schedule(session: str, day: str) -> list[dict]:
	"""What the signed-in counselor does on *day* in the camp week *session*, as `get_lines` gives it."""
	week = next((week for week in check_duty(COUNSELOR) if week.name == session), None)
	if not week:
		frappe.throw(_("You have no place on the staff of this camp week."), frappe.PermissionError)
	return get_lines(session, getdate(day), week.cabin)


def get_lines(session: str, day: date, cabin: str | None) -> list[frappe._dict]:
	"""The lines of *day* in the schedule of *session* for the staff of *cabin*, the first one first: {name, start,
	end, description, place, notes, audience, is_header, cabin}.

	They are the lines for everyone and for the staff, those for girls or for boys that are for this cabin, and its own.
	Someone without a cabin gets the lines for girls and for boys, and none of a cabin. The caller checks the user.
	"""
	gender = cabin and frappe.db.get_value(CABIN, cabin, "gender")
	audiences = {"Everyone", "Staff"} | FOR_CAMPERS.get(gender, {"Girls", "Boys"})
	rows = frappe.get_all(
		"Cmp Session Schedule",
		filters=[
			["parenttype", "=", "Cmp Session"],
			["parent", "=", session],
			["start", ">=", day],
			["start", "<", add_days(day, 1)],
		],
		fields=["name", "start", "end", "description", "place", "notes", "audience", "is_header", "cabin"],
		order_by="start, idx",
	)
	return [
		row
		for row in rows
		if row.audience in audiences or (row.audience == OF_ONE_CABIN and cabin and row.cabin == cabin)
	]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def fill_rotation(
	session: str,
	days: str | list[str],
	blocks: str | list[dict[str, str]],
	cabins: str | list[str],
	activities: str | list[str],
	allow_sharing: bool = False,
	preview: bool = True,
) -> list[dict]:
	"""Let *cabins* take turns at *activities* in the camp week *session*, and return the lines, one for each cabin in
	each of *blocks*, {start, end} as times, on each of *days*.

	With *preview* nothing is saved. A save takes away what this wrote before for these cabins on these days, and no line
	that somebody typed. Two cabins at one activity need *allow_sharing*.
	"""
	week = lock_sessions([session]).get(session)
	frappe.only_for("Camp Manager")
	if not week:
		frappe.throw(_("Choose a camp week."))
	days = sorted({getdate(day) for day in frappe.parse_json(days)})
	blocks = sorted((get_time(row["start"]), get_time(row["end"])) for row in frappe.parse_json(blocks))
	cabins, activities = (list(dict.fromkeys(frappe.parse_json(names))) for names in (cabins, activities))
	check_rotation(week, days, blocks, cabins, activities, allow_sharing)

	times = [
		(datetime.combine(day, start), datetime.combine(day, end)) for day in days for start, end in blocks
	]
	lines = [
		{
			"start": start,
			"end": end,
			"description": activities[(turn + number) % len(activities)],
			"audience": OF_ONE_CABIN,
			"cabin": cabin,
			"is_rotation": 1,
		}
		for turn, (start, end) in enumerate(times)
		for number, cabin in enumerate(cabins)
	]
	if not preview:
		kept = [
			row
			for row in week.schedule
			if not (row.is_rotation and row.cabin in cabins and getdate(row.start) in days)
		]
		week.set("schedule", kept)
		# Each row takes its values from a copy, and leaves the lines as the preview shows them.
		week.extend("schedule", [dict(line) for line in lines])
		week.save()
	return lines


def check_rotation(
	week: Document,
	days: list[date],
	blocks: list[tuple],
	cabins: list[str],
	activities: list[str],
	allow_sharing: bool,
) -> None:
	"""Refuse a rotation that has no line, or puts a cabin or an activity in two places at once."""
	if not (days and blocks and cabins and activities):
		frappe.throw(_("Choose the days, the times, the cabins and the activities."))
	if days[0] < getdate(week.start_date) or days[-1] > getdate(week.end_date):
		frappe.throw(_("Choose days of this camp week."))
	if any(start >= end for start, end in blocks):
		frappe.throw(_("Each time needs an end after its start."))
	if any(end > start for (_start, end), (start, _end) in pairwise(blocks)):
		frappe.throw(_("Two of the times overlap."))
	if len(activities) < len(cabins) and not allow_sharing:
		frappe.throw(
			_("There are {0} cabins and {1} activities, so two cabins would be at one activity.").format(
				len(cabins), len(activities)
			)
		)
