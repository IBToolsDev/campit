# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document

PENDING, ACCEPTED = "Pending", "Accepted"
TIMES = ("at_breakfast", "at_lunch", "at_dinner", "at_bedtime")


class CmpMedication(Document):
	"""A medicine that someone takes at camp. One that a family adds belongs to the person and to no camp week,
	and waits as Pending until the nurse has it in hand."""

	def validate(self):
		if not self.is_prn:
			self.prn_instructions = None
			# Midnight is a time too.
			if not any(self.get(time) for time in TIMES) and self.other_time in (None, ""):
				frappe.throw(_("Choose when this medicine is given."))
