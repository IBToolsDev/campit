# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The paper of a camp week: the roster of each cabin, the schedule of each day, the pickup sheet, and the packet with
all three for a morning without a network.

Frappe opens a print format to whoever reads the record, and takes any format with any record. So each function here asks
for the role and for a camp week by itself. On a roster stand the flags that a counselor reads in the staff app, and never
a diagnosis or a medicine. The pickup sheet and the packet have the red stop of a child on them, so they are for Camp
Manager alone.
"""

from collections.abc import Iterable
from datetime import date, datetime

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime

from campit.cmp_camp.derived import get_age
from campit.cmp_camp.gate_search import get_rows
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_health.flags import get_flags
from campit.depart import Departures
from campit.photos import embed_photos
from campit.sealed import sealed_request

SESSION, REGISTRATION = "Cmp Session", "Cmp Registration"
# So many times of a day stand side by side before the table of the cabins goes on below.
TIMES_IN_A_ROW = 6


@sealed_request
def get_camp_roster(doctype: str, name: str) -> dict:
	"""{week, cabin_label, cabins: [{cabin, staff, campers}]} of the camp week *name*. Those without a cabin stand last."""
	frappe.only_for(("Camp Manager", "Camp Health"))
	roster = read_roster(open_week(doctype, name))
	show_photos(camper for cabin in roster["cabins"] for camper in cabin["campers"])
	return roster


@sealed_request
def get_camp_schedule(doctype: str, name: str) -> dict:
	"""{week, days: [{day, lines, tables}]}. Nobody's name is in it, so whoever reads the camp week prints it."""
	week = open_week(doctype, name)
	frappe.has_permission(SESSION, "read", doc=name, throw=True)
	return {"week": week, "days": read_days(week)}


@sealed_request
def get_camp_pickup_sheet(doctype: str, name: str) -> dict:
	"""{week, at, campers, on_their_own}: with whom each child of the camp week *name* may leave, as Depart says it now."""
	frappe.only_for("Camp Manager")
	sheet = read_pickup_sheet(open_week(doctype, name))
	show_photos(get_pickup_photos(sheet))
	return sheet


@sealed_request
def get_camp_packet(doctype: str, name: str) -> dict:
	"""{week, roster, staff, pickup, days}: what the camp needs on paper when the network fails."""
	frappe.only_for("Camp Manager")
	week = open_week(doctype, name)
	roster, sheet = read_roster(week), read_pickup_sheet(week)
	show_photos(
		[*(camper for cabin in roster["cabins"] for camper in cabin["campers"]), *get_pickup_photos(sheet)]
	)
	staff = get_places(week, is_staff=1)
	return {"week": week, "roster": roster, "staff": staff, "pickup": sheet, "days": read_days(week)}


def open_week(doctype: str, name: str) -> frappe._dict:
	"""The camp week that is printed, after the role was checked."""
	fields = ["name", "title", "session_type", "start_date", "end_date"]
	week = frappe.db.get_value(SESSION, name, fields, as_dict=True) if doctype == SESSION else None
	if not week:
		frappe.throw(_("Open the camp week, and print it from there."))
	return week


def read_roster(week: frappe._dict) -> dict:
	staff, campers = get_places(week, is_staff=1), get_places(week, is_staff=0)
	flags = get_flags([camper.person for camper in campers], week.start_date)
	for camper in campers:
		camper.update(age=get_age(camper.pop("birth_date")), flags=flags[camper.person])
	names = {camper.cabin for camper in campers}
	return {
		"week": week,
		"cabin_label": frappe.get_cached_doc("Cmp Settings").cabin_label or _("Cabin"),
		"cabins": [
			{
				"cabin": cabin,
				"staff": [person for person in staff if cabin and person.cabin == cabin],
				"campers": [camper for camper in campers if camper.cabin == cabin],
			}
			for cabin in sorted(names, key=lambda cabin: (not cabin, cabin or ""))
		],
	}


def get_places(week: frappe._dict, is_staff: int) -> list[frappe._dict]:
	"""Who has a confirmed place in *week*, by name."""
	return frappe.get_all(
		REGISTRATION,
		filters={"event": week.name, "status": CONFIRMED, "is_staff": is_staff},
		fields=[
			"attendee as person",
			"attendee_name as name",
			"selection",
			"cabin",
			"bed_label",
			"swim_level",
			"attendee.birth_date as birth_date",
			"attendee.photo as photo",
			"attendee.photo_permission as photo_permission",
		],
		order_by="attendee_name, name",
	)


def read_pickup_sheet(week: frappe._dict) -> dict:
	"""By last name, because the gate looks for the family that stands there."""
	rows = get_rows([week], {"status": CONFIRMED})
	departures = Departures(rows, [week])
	children = [row for row in rows if not departures.leaves_alone(row)]
	return {
		"week": week,
		"at": now_datetime(),
		"campers": [
			{
				"name": row.attendee_name,
				"photo": row.photo,
				"cabin": row.cabin,
				"travels_with": get_travel_group(departures, row),
				"stops": departures.get_stops(row),
				"adults": list(departures.get_adults(row).values()),
			}
			for row in sorted(children, key=lambda row: (row.last_name or "", row.attendee_name))
		],
		"on_their_own": sum(not row.is_staff for row in rows) - sum(not row.is_staff for row in children),
	}


def get_travel_group(departures: Departures, row: frappe._dict) -> str | None:
	"""The church or group with which the camper of *row* goes home. Never for a child with a red stop."""
	group = departures.groups.get(row.group_reservation)
	is_with_group = group and group.travels_together and not departures.get_stops(row)
	return group.organization_name if is_with_group else None


def get_pickup_photos(sheet: dict) -> Iterable[dict]:
	for camper in sheet["campers"]:
		yield from (camper, *camper["stops"], *camper["adults"])


def show_photos(rows: Iterable[dict]) -> None:
	"""Put the picture itself in place of the address of each photo."""
	rows = list(rows)
	pictures = embed_photos(row["photo"] for row in rows)
	for row in rows:
		row["photo"] = pictures.get(row["photo"])


def read_days(week: frappe._dict) -> list[dict]:
	"""Each day of *week* that has a schedule: {day, lines, tables}. `lines` are for everyone, for girls, for boys or for
	the staff, and `tables` say what each cabin does.
	"""
	rows = frappe.get_all(
		"Cmp Session Schedule",
		filters={"parenttype": SESSION, "parent": week.name},
		fields=["start", "end", "description", "place", "notes", "audience", "is_header", "cabin"],
		order_by="start, idx",
	)
	days: dict[date, list] = {}
	for row in rows:
		days.setdefault(getdate(row.start), []).append(row)
	return [
		{
			"day": day,
			"lines": [row for row in rows if not row.cabin],
			"tables": get_tables([row for row in rows if row.cabin]),
		}
		for day, rows in days.items()
	]


def get_tables(rows: list[frappe._dict]) -> list[dict]:
	"""What the cabins of *rows* do on one day, a column for each time and a row for each cabin: [{times, cabins: [{cabin,
	cells}]}]. A cell has the lines of that cabin at that time.
	"""
	times: list[tuple[datetime, datetime | None]] = list(dict.fromkeys((row.start, row.end) for row in rows))
	cells: dict[tuple, list] = {}
	for row in rows:
		cells.setdefault((row.cabin, row.start, row.end), []).append(row)
	tables = []
	for first in range(0, len(times), TIMES_IN_A_ROW):
		shown = times[first : first + TIMES_IN_A_ROW]
		cabins = sorted({row.cabin for row in rows if (row.start, row.end) in shown})
		tables.append(
			{
				"times": [{"start": start, "end": end} for start, end in shown],
				"cabins": [
					{"cabin": cabin, "cells": [cells.get((cabin, *moment), []) for moment in shown]}
					for cabin in cabins
				],
			}
		)
	return tables
