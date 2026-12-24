# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who is at camp: campers and staff, by their Cmp Check Ins. The one answer for the gate, the cabins, the kitchen,
the nurse, Today and the urgent message.

One Cmp Check In is one stay, from `arrived_on` to `collected_at`. No job ends one. Someone whom nobody released after
a camp week with nights still counts as here, because they need their meals and their medicine. A row that a day camp
left open on an earlier day counts for nothing, and stands in `get_not_released`.

These functions check nobody: the caller asks `duty.check_duty` first.
"""

from datetime import date, datetime, time

import frappe
from frappe import _
from frappe.utils import add_days, get_datetime, get_time, getdate, now_datetime

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, UNDONE
from campit.cmp_camp.eligibility import get_times
from campit.cmp_camp.readiness import DAY_CAMPS
from campit.cmp_camp.seats import CONFIRMED

CHECK_IN = "Cmp Check In"
SESSION_FIELDS = tuple(
	f"event.{field} as {field}"
	for field in ("session_type", "start_date", "start_time", "end_date", "end_time")
)


def get_on_site(sessions: list[str] | None = None) -> list[frappe._dict]:
	"""Who is here now in *sessions*, or in all camp weeks, the first to arrive first: {check_in, registration, person,
	event, cabin, is_staff, arrived_on, is_overdue}.

	`cabin` is the one of today, also for someone who has moved. `is_overdue` says that their day or their camp week is
	over.
	"""
	return [row for row in get_open_stays(sessions) if not row.pop("is_left_open")]


def get_not_released(sessions: list[str] | None = None) -> list[frappe._dict]:
	"""The stays that a day camp left open on an earlier day, as `get_on_site` gives them. Nobody knows who came for
	these campers, and they are not counted as here.
	"""
	return [row for row in get_open_stays(sessions) if row.pop("is_left_open")]


def get_open_stays(sessions: list[str] | None) -> list[frappe._dict]:
	filters = {"status": ON_SITE}
	if sessions is not None:
		filters["event"] = ("in", sessions)
	shown = ["registration", "person", "event", "is_staff", "arrived_on"]
	rows = frappe.get_all(
		CHECK_IN,
		filters=filters,
		fields=["name as check_in", *shown, "registration.cabin as cabin", *SESSION_FIELDS],
		order_by="arrived_on, name",
	)
	now = now_datetime()
	return [
		frappe._dict(
			{key: row[key] for key in ("check_in", *shown, "cabin")},
			is_overdue=now > get_end(row, row.arrived_on),
			is_left_open=is_day_session(row) and getdate(row.arrived_on) < getdate(now),
		)
		for row in rows
	]


def get_expected(sessions: list[str], each_registration: bool = False) -> list[frappe._dict]:
	"""Who is still to come today in *sessions*, by name: {registration, person, event, cabin, is_staff}. In a camp week
	with nights that is on its first day alone.

	It counts people, so it leaves out who is here with another camp week. With *each_registration* it has these too,
	because the gate checks them in to the next one.
	"""
	today = getdate()
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"event": ("in", sessions), "status": CONFIRMED},
		fields=["name as registration", "attendee as person", "event", "cabin", "is_staff", *SESSION_FIELDS],
		order_by="attendee_name, name",
	)
	last_came = get_last_days([row.registration for row in rows])
	counted = {row.person for row in get_on_site()}
	expected = []
	for row in rows:
		if not is_due(row, last_came.get(row.registration), today):
			continue
		if row.person in counted and not each_registration:
			continue
		counted.add(row.person)
		expected.append(
			frappe._dict({key: row[key] for key in ("registration", "person", "event", "cabin", "is_staff")})
		)
	return expected


def is_due(row: frappe._dict, last_came: date | None, today: date) -> bool:
	"""True when the camper of *row*, who came last on the day *last_came*, should still come *today*."""
	if is_day_session(row):
		return row.start_date <= today <= row.end_date and (not last_came or last_came < today)
	return row.start_date == today and not last_came


def get_last_days(registrations: list[str]) -> dict[str, date]:
	"""{registration: the last day on which someone came with it}. An Undone check-in is none."""
	rows = frappe.get_all(
		CHECK_IN,
		filters={"registration": ("in", registrations), "status": ("!=", UNDONE)},
		fields=["registration", "arrived_on"],
		order_by="arrived_on",
	)
	return {row.registration: getdate(row.arrived_on) for row in rows}


def get_stays(registrations: list[str], since: datetime | str) -> list[frappe._dict]:
	"""When the people of *registrations* were here after *since*: {registration, start, until}, the first one first.

	`until` is None while nobody knows it. A stay that a day camp left open ends with its day.
	"""
	rows = frappe.get_all(
		CHECK_IN,
		filters={"registration": ("in", registrations), "status": ("!=", UNDONE)},
		fields=["registration", "arrived_on", "collected_at", "status", *SESSION_FIELDS],
		order_by="arrived_on, name",
	)
	stays = [
		frappe._dict(registration=row.registration, start=row.arrived_on, until=get_until(row))
		for row in rows
	]
	return [stay for stay in stays if not stay.until or stay.until > get_datetime(since)]


def get_until(row: frappe._dict) -> datetime | None:
	if row.status != ON_SITE:
		return row.collected_at
	return get_midnight(row.arrived_on) if is_day_session(row) else None


def is_on_site(registration: str, for_update: bool = False) -> str | None:
	"""The open Cmp Check In of *registration*, also one of an earlier day, or None.

	*for_update* is for a request that waited for a lock: a plain read still answers from before it.
	"""
	open_stay = {"registration": registration, "status": ON_SITE}
	return frappe.db.get_value(CHECK_IN, open_stay, "name", for_update=for_update)


def refuse_while_on_site(registration: str) -> None:
	"""Refuse to cancel or move a *registration*, which is locked, while its camper is here."""
	if is_on_site(registration, for_update=True):
		frappe.throw(_("This camper is at camp. Release them first."))


def is_day_session(session: frappe._dict) -> bool:
	"""True for a camp week without nights, by its session_type, start_date and end_date."""
	return session.session_type in DAY_CAMPS or session.start_date == session.end_date


def get_end(session: frappe._dict, arrived_on: datetime) -> datetime:
	"""When someone who came on *arrived_on* should have gone home."""
	if not is_day_session(session):
		return get_times(session)[1]
	if session.end_time in (None, ""):
		return get_midnight(arrived_on)
	return datetime.combine(getdate(arrived_on), get_time(session.end_time))


def get_midnight(moment: datetime) -> datetime:
	"""The end of the day of *moment*."""
	return datetime.combine(add_days(getdate(moment), 1), time.min)
