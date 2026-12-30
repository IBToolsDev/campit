# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, escape_html

from campit.cmp_camp.data_import import refuse_second_household
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.history import PrivateHistory
from campit.cmp_camp.household import get_default_role, sync_people
from campit.cmp_camp.pickup import report_clashes
from campit.cmp_camp.recipients import Subject, get_email_problems
from campit.cmp_camp.seats import SharedDocument
from campit.cmp_money.account import allocate, lock_account
from campit.cmp_money.doctype.cmp_payment.cmp_payment import refresh_titles
from campit.payment_mode import is_paid
from campit.photos import refuse_public_photo


class CmpHousehold(PrivateHistory, SharedDocument):
	def onload(self):
		# For the office alone: the list can tell of a pickup restriction, as on a registration.
		if frappe.has_permission(self.doctype, "write", doc=self):
			self.set_onload("email_problems", get_email_problems([Subject(None, self.name)]))
		# Imported late, because it imports orders, which imports this module's neighbours.
		from campit.cmp_money import office_actions

		office_actions.add_account_onload(self, self.doctype, self.name)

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
		roles, old_roles = get_roles(self), get_roles(before) if before else {}
		sync_people({*roles, *old_roles}, self.name, is_moved=roles != old_roles)
		if new := roles.keys() - old_roles.keys():
			report_clashes(self.name, new)
		if before and self.has_value_changed("family_name"):
			refresh_titles(self.doctype, self.name)

	def on_trash(self):
		# Frappe refuses to delete a household that a person still links to.
		frappe.db.set_value("Cmp Person", {"family": self.name}, "family", None, update_modified=False)

	def after_delete(self):
		sync_people((row.member for row in self.members), self.name)

	def before_rename(self, old: str, new: str, merge: bool = False):
		if merge and is_paid():
			lock_account(self.doctype, new)

	def after_rename(self, old: str, new: str, merge: bool = False):
		"""A merge: take in the people of *old* who are not here yet. The others keep the role that they have here."""
		if not merge:
			return

		doubled = frappe.get_doc("Cmp Household", old)
		# Frappe has checked that the user may change both, and that is enough: no Camp role may delete a household.
		doubled.delete(ignore_permissions=True)
		here = {row.member for row in self.members}
		for row in doubled.members:
			if row.member not in here:
				# Not their relationship: it is to the other household's primary contact.
				values = {field: row.get(field) for field in ("member", "household_role", "is_guardian")}
				self.append("members", values)
		self.primary_contact = self.primary_contact or doubled.primary_contact
		# The pickup lists of both are one now. Somebody confirmed it only when each was confirmed.
		confirmed = (self.pickup_confirmed_on, doubled.pickup_confirmed_on)
		self.pickup_confirmed_on = min(confirmed) if all(confirmed) else None
		self.save(ignore_permissions=True)
		if is_paid():
			# Frappe has given it the registrations and the payments of *old*.
			refresh_titles(self.doctype, new)
			allocate(self.doctype, new)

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
		people = [row.member for row in self.members]
		# Another household may take in one of them at this moment. The second save waits here, and then finds the
		# rows of the first. The order keeps two saves from waiting for each other.
		frappe.db.get_values(
			"Cmp Person", {"name": ("in", people)}, "name", order_by="name asc", for_update=True
		)
		others = frappe.db.get_values(
			"Cmp Household Member",
			{"parenttype": "Cmp Household", "parent": ("!=", self.name), "member": ("in", people)},
			["member", "parent", "household_role"],
			as_dict=True,
			for_update=True,
		)
		for other in others:
			if other.member in self.adults or other.household_role != CHILD:
				household = frappe.db.get_value("Cmp Household", other.parent, "family_name", for_update=True)
				frappe.throw(
					_(
						"{0} is in the household {1} already. Only a child can be in two households. To move an adult, change Household on their own page."
					).format(get_name(other.member), frappe.bold(escape_html(household)))
				)


def get_roles(household: Document) -> dict[str, tuple[str, int]]:
	return {row.member: (row.household_role, cint(row.is_guardian)) for row in household.members}


def get_name(person: str) -> str:
	return frappe.bold(escape_html(frappe.db.get_value("Cmp Person", person, "full_name")))
