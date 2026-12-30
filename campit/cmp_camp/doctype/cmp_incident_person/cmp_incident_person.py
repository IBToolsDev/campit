# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document

from campit.cmp_camp.doctype.cmp_incident.cmp_incident import find_readable


class CmpIncidentPerson(Document):
	"""Someone in an incident: a person of Campit, or a name that the reporter typed."""

	def load_from_db(self) -> Document:
		self.name = find_readable(self.doctype, self.name)
		return super().load_from_db()

	def validate(self):
		"""Frappe calls this only when someone saves the row alone, past the incident that would refuse a change."""
		frappe.throw(_("A person can only be saved together with the incident."))
