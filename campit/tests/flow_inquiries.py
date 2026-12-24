# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp week, the form and the traces of flow_tests/test_inquire.py, made and removed with bench execute."""

import frappe

from campit.inquiries import QUESTIONS
from campit.tests import flow_sessions
from campit.tests.flow_camp import delete_where
from campit.tests.flow_users import check_site

FORM = "Flow Inquiry"
SENDER = "flow-group@example.com"
# One question that shows only after a tick, next to CampIT's own.
EXTRA = (
	{"label": "We bring our own cook", "fieldname": "has_cook", "question_type": "Check"},
	{
		"label": "Name of the cook",
		"fieldname": "cook",
		"question_type": "Data",
		"is_required": 1,
		"depends_on_field": "has_cook",
		"depends_on_value": "Yes",
	},
)


def make() -> None:
	remove()
	flow_sessions.make()
	form = {"doctype": "Cmp Question Set", "title": FORM, "kind": "Inquiry", "questions": QUESTIONS + EXTRA}
	form = frappe.get_doc(form).insert()
	# Before the forms of the site, because the page asks the oldest one.
	form.db_set("creation", "2000-01-01")


def get_response() -> dict[str, str]:
	"""{question: answer} of what the group sent, with its camp week."""
	response = frappe.get_doc("Cmp Form Response", {"email": SENDER})
	week = frappe.db.get_value("Cmp Session", response.event, "title")
	return {row.question: row.answer for row in response.answers} | {"week": week}


def remove() -> None:
	check_site()
	delete_where("Cmp Form Response", {"email": SENDER})
	delete_where("Cmp Question Set", {"title": FORM})
	flow_sessions.remove()
	# Each test asks from the same place, with the same address.
	frappe.cache.delete_keys("rl:campit.")
