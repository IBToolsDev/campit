# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What flow_tests/test_lost_taps.py counts on the site, called with bench execute."""

import frappe

from campit.tests.flow_gate import find_rows
from campit.tests.flow_users import get_users

# What the staff app writes, with the field that says what became of it.
WRITTEN = {
	"Cmp Check In": "status",
	"Cmp Medication Dose": "status",
	"Cmp Medication": "status",
	"Cmp Health Visit": "status",
	"Cmp Incident": "severity",
	"Cmp Decision": "decision_type",
	"Cmp Message": "channel",
}


def get_written() -> dict[str, list[str]]:
	"""{doctype: the state of each record} that a flow user made. A tap that counted twice shows here."""
	made = {"owner": ("in", get_users())}
	written = {
		doctype: frappe.get_all(doctype, filters=made, pluck=state, order_by=f"{state} asc")
		for doctype, state in WRITTEN.items()
	}
	return {doctype: states for doctype, states in written.items() if states}


def wait_for_the_office(name: str) -> None:
	"""Nobody has confirmed the place of the camper *name* yet."""
	[row] = find_rows([name])
	frappe.db.set_value("Cmp Registration", row.name, "status", "Pending")
