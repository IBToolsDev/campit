# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Someone who must not collect a child. What it changes for them is in campit/cmp_camp/pickup.py."""

import frappe
from frappe import _
from frappe.model.document import Document

from campit.photos import refuse_public_files

# Frappe's list of linked records would count it for everyone who can open the child.
exclude_from_linked_with = True


class CmpPickupRestriction(Document):
	def validate(self):
		refuse_public_files(self, "photo", "court_order")
		self.restricted_name = (self.restricted_name or "").strip()
		if not (self.restricted_person or self.restricted_name):
			frappe.throw(_("Choose the Restricted Person, or type their name."))
		if self.restricted_person == self.child:
			frappe.throw(_("The Restricted Person cannot be the child."))
		if self.has_value_changed("restricted_name") or self.namesake == self.restricted_person:
			self.namesake = None
