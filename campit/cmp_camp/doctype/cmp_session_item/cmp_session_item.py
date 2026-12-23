# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.model.document import Document

from campit.cmp_camp.seats import ITEM, get_taken


class CmpSessionItem(Document):
	"""One extra of a session, or of a registration."""

	@property
	def quantity_signed_up(self) -> int | None:
		"""How many of this extra of a session the registrations hold."""
		if self.parenttype != "Cmp Session" or self.get("__islocal"):
			return None
		session = frappe.get_cached_doc("Cmp Session", self.parent)
		return get_taken([session])[session.name][ITEM, self.item]
