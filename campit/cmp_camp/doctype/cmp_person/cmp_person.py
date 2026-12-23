# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from campit.cmp_camp.data_import import check_imported_person, join_households
from campit.cmp_camp.derived import get_derived_values
from campit.cmp_camp.household import role_of
from campit.photos import refuse_public_photo


class CmpPerson(Document):
	def validate(self):
		refuse_public_photo(self)
		if frappe.flags.in_import:
			check_imported_person(self)
		self.refuse_impossible_years()
		self.full_name = " ".join(filter(None, (self.first_name, self.last_name)))
		# An empty cell of an import has no default.
		self.gender = self.gender or "Unverified"
		self.update(get_derived_values(self, role_of(self.name)))

	def refuse_impossible_years(self):
		today = getdate()
		if self.birth_date and getdate(self.birth_date) > today:
			frappe.throw(_("The Birth Date is in the future."))
		if self.graduation_year and not 1900 <= self.graduation_year <= today.year + 20:
			frappe.throw(_("Enter the Graduation Year with four digits, such as {0}.").format(today.year))

	def on_update(self):
		self.move_household()
		join_households(self)

	def move_household(self):
		"""Follow a change of `family` on the household's page: leave the old household and join the new one.

		Someone who is in the new one already is a child of both, so only the main household changes. The right
		to change this person is the one that counts, not a right to the household.
		"""
		before = self.get_doc_before_save()
		old = before.family if before else None
		if self.family == old:
			return

		new = self.family and frappe.get_doc("Cmp Household", self.family, for_update=True)
		is_member = new and any(row.member == self.name for row in new.members)
		if old and not is_member:
			frappe.get_doc("Cmp Household", old, for_update=True).remove_member(self.name)
		if new and not is_member:
			new.append("members", {"member": self.name})
			new.save(ignore_permissions=True)
		# What the household just stored for this person.
		self.update(frappe.db.get_value("Cmp Person", self.name, ["family", "life_stage"], as_dict=True))
