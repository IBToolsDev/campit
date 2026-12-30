# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Cabin tab of the staff app (/camp/staff/cabin): the campers of a counselor, the headcount, Report Missing and the
swim levels.

A counselor sees what they need to look after their own campers, and nothing of a home: no phone, address, answer,
restriction, diagnosis or medicine. The lifeguard has no cabin, so the swim list shows every camper of the camp week,
with a photo and a level.
"""

from datetime import datetime

import frappe
from frappe import _
from frappe.utils import add_days, getdate, now_datetime

from campit.cmp_camp.derived import get_age
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import UNDONE
from campit.cmp_camp.on_site import CHECK_IN, get_midnight, get_on_site, get_stays, is_day_session
from campit.cmp_camp.report.camp_birthdays_at_camp.camp_birthdays_at_camp import get_birthday
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.counts import get_people_in_health_center
from campit.cmp_health.flags import get_flags
from campit.cmp_staff.duty import (
	COUNSELOR,
	check_duty,
	get_hidden_children,
	is_health_center_on,
	refuse_camper,
)
from campit.incidents import URGENT, read_people, save_report
from campit.orders import retry_when_busy
from campit.public_pages import get_contact
from campit.sealed import sealed_request
from campit.staff_app import get_own_campers

REGISTRATION = "Cmp Registration"
HERE, HEALTH_CENTER, LEFT, NOT_HERE = "here", "health_center", "left", "not_here"


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_cabin() -> dict:
	"""The counselor's own campers: {weeks: [{session, title, cabin, campers}], camp_phone}.

	Each camper has registration, person, first_name, last_name, age, has_photo, photo_permission, birthday (when it is in
	this camp week), swim_level and swim_tested_on (empty until a test in this camp week), flags (`flags.get_flags`) and
	place: here, health_center, left or not_here, or None while nobody of the camp week was ever checked in. The
	headcount shows the phone of the camp also when Report Missing can't be sent.
	"""
	weeks = check_duty(COUNSELOR)
	return {
		"weeks": [
			{"session": week.name, "title": week.title, "cabin": week.cabin, "campers": get_campers(week)}
			for week in weeks
		],
		"camp_phone": get_contact()["phone"],
	}


def get_campers(week: frappe._dict) -> list[dict]:
	rows = frappe.get_all(
		REGISTRATION,
		filters={"name": ("in", get_own_campers(week))},
		fields=[
			"name as registration",
			"attendee as person",
			"attendee.first_name as first_name",
			"attendee.last_name as last_name",
			"attendee.birth_date as birth_date",
			"attendee.photo as photo",
			"attendee.photo_permission as photo_permission",
			"swim_level",
			"swim_tested_on",
		],
		order_by="attendee_name, name",
	)
	flags = get_flags([row.person for row in rows], week.start_date)
	places = get_places(week, rows)
	for row in rows:
		birth_date = row.pop("birth_date")
		row.update(
			age=get_age(birth_date),
			has_photo=bool(row.pop("photo")),
			birthday=get_birthday(birth_date, week) if birth_date else None,
			flags=flags[row.person],
			place=places[row.registration],
		)
	return rows


def get_places(week: frappe._dict, campers: list[frappe._dict]) -> dict[str, str | None]:
	"""{registration: where the camper is now}. Whoever goes home from a day camp comes again the next day.

	A camp that does not use Arrive knows it of nobody.
	"""
	if not frappe.db.exists(CHECK_IN, {"event": week.name, "status": ("!=", UNDONE)}):
		return dict.fromkeys(camper.registration for camper in campers)
	here = {row.registration for row in get_on_site([week.name])}
	nurse = get_people_in_health_center([week.name]) if is_health_center_on() else set()
	since = get_midnight(add_days(now_datetime(), -1)) if is_day_session(week) else datetime.min
	stays = get_stays([camper.registration for camper in campers], since)
	left = {stay.registration for stay in stays} - here

	places = {}
	for camper in campers:
		if camper.registration in here:
			places[camper.registration] = HEALTH_CENTER if camper.person in nurse else HERE
		else:
			places[camper.registration] = LEFT if camper.registration in left else NOT_HERE
	return places


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def report_missing(registrations: str | list, send_key: str) -> None:
	"""Campers of the counselor's own cabin are missing: store one urgent incident, then tell every Camp Manager once."""
	weeks = check_duty(COUNSELOR)
	missing = [{"registration": registration} for registration in frappe.parse_json(registrations)]
	persons, event = read_people(missing, weeks)
	if not event:
		refuse_camper()
	[cabin] = [week.cabin for week in weeks if week.name == event]
	save_report(
		send_key,
		incident_type="Safety",
		severity=URGENT,
		occurred_on=now_datetime(),
		event=event,
		narrative=_("Missing at the headcount of {0}.").format(cabin),
		persons=persons,
	)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_swim_list(session: str) -> list[dict]:
	"""Every camper of the camp week *session* for whoever tests them, those without a test first: {registration, person,
	first_name, last_name, has_photo, swim_level}.
	"""
	if session not in [week.name for week in check_duty(COUNSELOR)]:
		refuse_camper()
	rows = frappe.get_all(
		REGISTRATION,
		filters={"event": session, "is_staff": 0, "status": CONFIRMED},
		fields=[
			"name as registration",
			"attendee as person",
			"attendee.first_name as first_name",
			"attendee.last_name as last_name",
			"attendee.photo as has_photo",
			"swim_level",
		],
		order_by="attendee_name, name",
	)
	hidden = get_hidden_children()
	rows = [row.update(has_photo=bool(row.has_photo)) for row in rows if row.person not in hidden]
	return sorted(rows, key=lambda row: bool(row.swim_level))


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def save_swim_level(registration: str, swim_level: str) -> None:
	"""Write down what a camper of the counselor's camp week showed in the water. An empty *swim_level* is Not Tested."""
	weeks = [week.name for week in check_duty(COUNSELOR)]
	camper = {"name": registration, "event": ("in", weeks), "is_staff": 0, "status": CONFIRMED}
	person = frappe.db.get_value(REGISTRATION, camper, "attendee")
	if not person or person in get_hidden_children():
		refuse_camper()
	if swim_level not in frappe.get_meta(REGISTRATION).get_options("swim_level").split("\n"):
		frappe.throw(_("Choose one of the swim levels."))
	values = {"swim_level": swim_level, "swim_tested_on": getdate() if swim_level else None}
	# Without a new `modified`, so that no open form of the office is refused.
	frappe.db.set_value(REGISTRATION, registration, values, update_modified=False)
