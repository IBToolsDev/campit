# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Mark each registration in a staff selection as staff, and let it stand for the staff member themselves."""

import frappe

from campit.cmp_camp.doctype.cmp_registration.cmp_registration import refresh_titles
from campit.cmp_camp.household import speaks_for_themselves


def execute() -> None:
	Registration = frappe.qb.DocType("Cmp Registration")
	Selection = frappe.qb.DocType("Cmp Session Selection")
	rows = (
		frappe.qb.from_(Registration)
		.join(Selection)
		.on((Selection.parent == Registration.event) & (Selection.selection == Registration.selection))
		.select(Registration.name, Registration.attendee)
		.where((Selection.parenttype == "Cmp Session") & (Selection.is_staff == 1))
		.where(Registration.is_staff == 0)
	).run(as_dict=True)
	for row in rows:
		values = {"is_staff": 1}
		if speaks_for_themselves(row.attendee):
			values["person"] = row.attendee
		frappe.db.set_value("Cmp Registration", row.name, values, update_modified=False)
		refresh_titles(name=row.name)
