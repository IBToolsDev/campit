# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the camp office's reports share: which camp weeks, which registrations, and link titles.

Every read goes through `get_list`, so a report shows only what its reader may see.
"""

import frappe
from frappe.utils import add_months, getdate, nowdate

from campit.cmp_camp.derived import get_grade
from campit.cmp_camp.eligibility import SUMMER_MONTHS
from campit.cmp_camp.seats import CANCELLED


def get_sessions(session: str | None = None) -> dict[str, frappe._dict]:
	"""{name: camp week} of *session*, or else of each one that has not ended, the first to start first."""
	sessions = frappe.get_list(
		"Cmp Session",
		filters={"name": session} if session else {"end_date": (">=", nowdate())},
		fields=["name", "title", "start_date", "end_date"],
		order_by="start_date asc, name asc",
		limit=0,
	)
	return {row.name: row for row in sessions}


def get_registrations(
	sessions: dict, fields: list[str], status: str | tuple | None = None, **filters: int
) -> list:
	"""The registrations of *sessions* with *status*, or else each one that is not cancelled. A list or a count of
	campers has `is_staff=0` in *filters*.
	"""
	if not sessions:
		return []
	statuses = [status] if isinstance(status, str) else status
	return frappe.get_list(
		"Cmp Registration",
		filters={
			"event": ("in", list(sessions)),
			"status": ("in", statuses) if statuses else ("!=", CANCELLED),
			**filters,
		},
		fields=["name", "event", "attendee", "attendee_name", "selection", "status", *fields],
		order_by="attendee_name asc, name asc",
		limit=0,
	)


def get_people(registrations: list) -> dict[str, frappe._dict]:
	"""{name: person} of the campers of *registrations*."""
	if not registrations:
		return {}
	people = frappe.get_list(
		"Cmp Person",
		filters={"name": ("in", list({row.attendee for row in registrations}))},
		fields=["name", "gender", "birth_date", "graduation_year"],
		limit=0,
	)
	return {row.name: row for row in people}


def get_camp_grade(person: frappe._dict, session: frappe._dict) -> str | None:
	"""The grade that *person* counts in at *session*, as eligibility counts it."""
	return get_grade(person.graduation_year, add_months(getdate(session.start_date), SUMMER_MONTHS))


def set_link_titles(columns: list[dict], data: list[dict]) -> None:
	"""Give each row the title of what its Link columns name, for public/js/reports.js to show."""
	for column in columns:
		if column["fieldtype"] != "Link" or not data:
			continue
		title_field = frappe.get_meta(column["options"]).title_field
		names = list({row[column["fieldname"]] for row in data if row.get(column["fieldname"])})
		if not title_field or not names:
			continue
		titles = dict(
			frappe.get_list(
				column["options"],
				filters={"name": ("in", names)},
				fields=["name", title_field],
				as_list=True,
				limit=0,
			)
		)
		for row in data:
			if title := titles.get(row.get(column["fieldname"])):
				row[f"_{column['fieldname']}_link_title"] = title
