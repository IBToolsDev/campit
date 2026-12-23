# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, escape_html

from campit.cmp_camp.data_import import refuse_second_household
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.household import get_default_role, sync_people
from campit.photos import refuse_public_photo


class CmpHousehold(Document):
	def validate(self):
		refuse_public_photo(self)
		if frappe.flags.in_import:
			refuse_second_household(self)
		self.refuse_repeated_people()
		for row in self.members:
			if not row.household_role:
				is_contact = row.member == self.primary_contact
				row.household_role = ADULT if is_contact else get_default_role(row.member)
			# An empty cell of an import has no default.
			row.is_guardian = int(
				row.household_role == ADULT and (row.is_guardian is None or cint(row.is_guardian))
			)
		if self.primary_contact and self.primary_contact not in self.adults:
			frappe.throw(_("The Primary Contact must be an adult of this household."))
		self.refuse_adults_of_another_household()
		self.member_count = len(self.members)

	def on_update(self):
		before = self.get_doc_before_save()
		sync_people({row.member for row in (*self.members, *(before.members if before else ()))})

	def on_trash(self):
		# Frappe refuses to delete a household that a person still links to.
		frappe.db.set_value("Cmp Person", {"family": self.name}, "family", None, update_modified=False)

	def after_delete(self):
		sync_people(row.member for row in self.members)

	@property
	def adults(self) -> list[str]:
		return [row.member for row in self.members if row.household_role != CHILD]

	def remove_member(self, person: str) -> None:
		"""Take *person* off this household and save it. The caller checks the right to change the person."""
		for row in [row for row in self.members if row.member == person]:
			self.remove(row)
		if self.primary_contact == person:
			self.primary_contact = None
		self.save(ignore_permissions=True)

	def refuse_repeated_people(self):
		people = [row.member for row in self.members]
		for row in self.members:
			if people.count(row.member) > 1:
				frappe.throw(_("{0} is in this household twice.").format(get_name(row.member)))

	def refuse_adults_of_another_household(self):
		"""Only a Child can be in two households, and is a Child in both."""
		others = frappe.get_all(
			"Cmp Household Member",
			filters={
				"parenttype": "Cmp Household",
				"parent": ("!=", self.name),
				"member": ("in", [row.member for row in self.members]),
			},
			fields=["member", "parent", "household_role"],
		)
		for other in others:
			if other.member in self.adults or other.household_role != CHILD:
				household = frappe.db.get_value("Cmp Household", other.parent, "family_name")
				frappe.throw(
					_(
						"{0} is in the household {1} already. Only a child can be in two households. To move an adult, change Household on their own page."
					).format(get_name(other.member), frappe.bold(escape_html(household)))
				)


def get_name(person: str) -> str:
	return frappe.bold(escape_html(frappe.db.get_value("Cmp Person", person, "full_name")))
