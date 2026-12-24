# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What campers decided about faith: how many in each camp week, or each one with its follow-up. The notes of the counselor
stand on the decision itself and in no list.
"""

from collections import Counter

import frappe
from frappe import _

from campit.cmp_camp.reports import set_link_titles
from campit.decisions import DECISION, require_decisions

LIST = "List"


def execute(filters: dict | None = None):
	require_decisions()
	filters = filters or {}
	decisions = frappe.get_list(
		DECISION,
		filters={"event": filters["session"]} if filters.get("session") else {},
		fields=["name", "person", "event", "decision_type", "decided_on", "counselor", "follow_up_status"],
		order_by="decided_on desc, creation desc",
		limit=0,
	)
	is_list = filters.get("show") == LIST
	kinds = frappe.get_meta(DECISION).get_options("decision_type").split("\n")
	columns = get_list_columns() if is_list else get_number_columns(kinds)
	data = get_list_rows(decisions) if is_list else get_numbers(decisions, kinds)
	set_link_titles(columns, data)
	# Only numbers have a total.
	return columns, data, None, None, None, is_list


def get_number_columns(kinds: list[str]) -> list[dict]:
	return [
		{
			"fieldname": "event",
			"label": _("Camp Week"),
			"fieldtype": "Link",
			"options": "Cmp Session",
			"width": 200,
		},
		*(
			{"fieldname": frappe.scrub(kind), "label": _(kind), "fieldtype": "Int", "width": 150}
			for kind in kinds
		),
		{"fieldname": "decisions", "label": _("All"), "fieldtype": "Int", "width": 80},
	]


def get_numbers(decisions: list, kinds: list[str]) -> list[dict]:
	"""One row for each camp week with a decision, the newest first."""
	counts = Counter((row.event, row.decision_type) for row in decisions)
	return [
		{
			"event": event,
			**{frappe.scrub(kind): counts[event, kind] for kind in kinds},
			"decisions": sum(counts[event, kind] for kind in kinds),
		}
		for event in dict.fromkeys(row.event for row in decisions)
	]


def get_list_columns() -> list[dict]:
	columns = [
		("person", _("Name"), "Link", "Cmp Person", 180),
		("decision_type", _("Decision"), "Data", None, 160),
		("decided_on", _("Date"), "Date", None, 110),
		("event", _("Camp Week"), "Link", "Cmp Session", 180),
		("counselor", _("Counselor"), "Link", "Cmp Person", 160),
		("follow_up_status", _("Follow-Up"), "Data", None, 120),
		("decision", _("Details"), "Link", DECISION, 130),
	]
	keys = ("fieldname", "label", "fieldtype", "options", "width")
	return [dict(zip(keys, column, strict=True)) for column in columns]


def get_list_rows(decisions: list) -> list[dict]:
	return [
		{
			"person": row.person,
			"decision_type": _(row.decision_type),
			"decided_on": row.decided_on,
			"event": row.event,
			"counselor": row.counselor,
			"follow_up_status": _(row.follow_up_status),
			"decision": row.name,
		}
		for row in decisions
	]
