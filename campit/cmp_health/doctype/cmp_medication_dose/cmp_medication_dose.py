# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document

GIVEN, MISSED, REFUSED, HELD, NOT_NEEDED = "Given", "Missed", "Refused", "Held", "Not Needed"

# Frappe's list of linked records would count it for everyone who can open the person.
exclude_from_linked_with = True


class CmpMedicationDose(Document):
	"""One dose that the nurse gave or did not give, or a correction of one. Nothing changes a row: a correction is a
	new one. Only campit/cmp_health/doses.py writes them.
	"""

	def validate(self):
		if not (self.is_new() and self.flags.set_by_code):
			refuse_by_hand()

	def on_trash(self):
		# Delete Health Records. No request of a browser can say this.
		if not self.flags.ignore_permissions:
			refuse_by_hand()


def refuse_by_hand() -> None:
	frappe.throw(
		_("A dose stays as it was written down. Correct it in the camp app, under Med Pass."),
		frappe.PermissionError,
	)
