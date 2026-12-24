# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Someone outside the household who may collect its children."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.household import members
from campit.cmp_camp.pickup import check_phone, report_pickup
from campit.photos import refuse_public_photo


class CmpAuthorizedPickup(Document):
	def validate(self):
		refuse_public_photo(self)
		self.person_name = (self.person_name or "").strip()
		if not self.person_name:
			frappe.throw(_("Enter the name."))
		check_phone(self.phone)
		roles = dict(
			frappe.get_all(
				"Cmp Household Member",
				filters={"parenttype": "Cmp Household", "parent": self.family},
				fields=["member", "household_role"],
				as_list=True,
			)
		)
		if self.camper and roles.get(self.camper) != CHILD:
			frappe.throw(_("Choose a child of this household."))
		if roles.get(self.person) == ADULT:
			frappe.throw(
				_("{0} is an adult of this household and may always collect its children.").format(
					frappe.bold(escape_html(self.person_name))
				)
			)
		if roles.get(self.person) == CHILD:
			frappe.throw(_("A child of this household cannot collect the others."))

	def on_update(self):
		report_pickup(self, [self.camper] if self.camper else members(self.family, [CHILD]))
