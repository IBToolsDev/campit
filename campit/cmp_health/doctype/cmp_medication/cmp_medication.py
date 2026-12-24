# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document

PENDING, ACCEPTED = "Pending", "Accepted"
TIMES = ("at_breakfast", "at_lunch", "at_dinner", "at_bedtime")

# Frappe's list of linked records would count it for everyone who can open the person.
exclude_from_linked_with = True


class CmpMedication(Document):
	"""A medicine that someone takes at camp. One that a family adds belongs to the person and to no camp week,
	and waits as Pending until the nurse has it in hand."""

	def validate(self):
		if not self.is_prn:
			self.prn_instructions = None
			# Midnight is a time too.
			if not any(self.get(time) for time in TIMES) and self.other_time in (None, ""):
				frappe.throw(_("Choose when this medicine is given."))

	def after_insert(self):
		profile = {"person": self.person}
		frappe.db.set_value("Cmp Health Profile", profile, "takes_medications", "Yes", update_modified=False)


def get_medications(person: str, fields: list[str] | None = None) -> list[frappe._dict]:
	"""The medicines that *person* takes at camp or will take: not a refused, stopped or returned one."""
	filters = {"person": person, "status": ("in", (PENDING, ACCEPTED))}
	return frappe.get_all(
		"Cmp Medication", filters=filters, fields=fields or ["name"], order_by="creation, name"
	)
