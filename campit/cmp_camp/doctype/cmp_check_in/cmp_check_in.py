# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""One stay at camp: who is here since when, and with whom they left. It alone says who is on site.

Only campit/arrive.py and campit/depart.py write it. A release on the form, in an import or through the API would go
around the list of the adults who may take the child.
"""

import frappe
from frappe import _
from frappe.model.document import Document

ON_SITE, RELEASED, UNDONE = "On Site", "Released", "Undone"
# Frappe's list of linked records would count it for everyone who can open the camper, such as Camp Finance.
exclude_from_linked_with = True


class CmpCheckIn(Document):
	def validate(self):
		if not self.flags.set_by_code:
			refuse_by_hand()

	def on_trash(self):
		# Delete All Data. No request of a browser can say this, and Frappe lets Administrator do everything else.
		if not self.flags.ignore_permissions:
			refuse_by_hand()

	def save_by_code(self, **values) -> None:
		"""Store *values*. The caller has checked the job of the user and holds the lock (campit/arrive.py)."""
		self.update(values)
		self.flags.set_by_code = True
		try:
			self.save(ignore_permissions=True)
		finally:
			self.flags.set_by_code = False


def refuse_by_hand() -> None:
	frappe.throw(
		_("Check in and release people in the camp app, under Arrive and Depart."), frappe.PermissionError
	)
