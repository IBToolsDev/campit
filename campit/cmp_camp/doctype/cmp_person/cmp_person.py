# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.utils import escape_html, getdate

from campit.accounts import get_address
from campit.cmp_camp.data_import import check_imported_person, join_households
from campit.cmp_camp.derived import CHILD, get_derived_values
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import refresh_titles
from campit.cmp_camp.hiring import follow_login, settle_access
from campit.cmp_camp.household import role_of
from campit.cmp_camp.pickup import (
	RESTRICTION,
	get_active_restrictions,
	get_homes,
	keep_restricted,
	report_clashes,
	report_second_records,
	report_workers,
)
from campit.cmp_camp.readiness import refresh_people
from campit.cmp_camp.seats import SharedDocument
from campit.cmp_camp.stays import join_stays
from campit.cmp_health import records
from campit.photos import refuse_public_photo
from campit.roles import GATE_ROLE

NAME_FIELDS = ("first_name", "middle_name", "last_name", "nickname")


class CmpPerson(SharedDocument):
	def onload(self):
		if frappe.has_permission(RESTRICTION, "read"):
			names = [row.name for row in get_active_restrictions(self.name)]
			self.set_onload("pickup_restrictions", names)
		if "Camp Manager" in frappe.get_roles():
			has_gate = {"parenttype": "User", "parent": self.user, "role": GATE_ROLE}
			self.set_onload("has_gate", bool(self.user and frappe.db.exists("Has Role", has_gate)))

	def validate(self):
		refuse_public_photo(self)
		if frappe.flags.in_import:
			check_imported_person(self)
		self.refuse_impossible_years()
		self.warn_of_login_that_comes_back()
		self.full_name = " ".join(part for part in (self.first_name, self.last_name) if part)
		# With a space, two people with one address would look like two addresses.
		self.primary_email = (self.primary_email or "").strip() or None
		# An empty cell of an import has no default.
		self.gender = self.gender or "Unverified"
		self.update(get_derived_values(self, role_of(self.name)))

	def refuse_impossible_years(self):
		today = getdate()
		if self.birth_date and getdate(self.birth_date) > today:
			frappe.throw(_("The Birth Date is in the future."))
		if self.graduation_year and not 1900 <= self.graduation_year <= today.year + 20:
			frappe.throw(_("Enter the Graduation Year with four digits, such as {0}.").format(today.year))

	def warn_of_login_that_comes_back(self):
		"""The camp app links an account to the one adult who has its address (campit/accounts.py)."""
		before = self.get_doc_before_save()
		login = before and before.user
		address = login and not self.user and get_address(login)
		if address and (self.primary_email or "").lower() == address.lower():
			frappe.msgprint(
				_(
					"{0} is still the Email of this person, so the account links itself again when it opens the camp app. To end the access, change Email too, or ask a System Manager to turn the account off. To take away only the say over the children, untick Guardian on the page of the household."
				).format(address)
			)

	def on_update(self):
		self.move_household()
		join_households(self)
		if self.user and self.has_value_changed("user"):
			report_workers(user=self.user)
		before = self.get_doc_before_save()
		if not before or any(self.has_value_changed(field) for field in (*NAME_FIELDS, "birth_date")):
			report_second_records(self.name)
		if not before:
			return
		if any(self.has_value_changed(field) for field in NAME_FIELDS):
			keep_restricted(before, self)
		if any(self.has_value_changed(field) for field in ("full_name", "primary_email", "primary_phone")):
			self.refresh_names()
		if self.has_value_changed("birth_date") or self.has_value_changed("life_stage"):
			refresh_people(self.name)
		if self.has_value_changed("user"):
			follow_login(self, before.user)

	def refresh_names(self):
		"""Write the full name where another record shows it, and the address and phone where they registered."""
		refresh_titles(attendee=self.name)
		refresh_titles(person=self.name)
		filters = {"child": self.name}
		frappe.db.set_value(RESTRICTION, filters, "child_name", self.full_name, update_modified=False)
		filters = {"person": self.name}
		frappe.db.set_value(
			"Cmp Background Check", filters, "person_name", self.full_name, update_modified=False
		)
		records.refresh_names(self.name)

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

	def before_rename(self, old: str, new: str, merge: bool = False):
		if merge:
			self.refuse_two_logins(old, new)
			records.refuse_two_profiles(old, new)
			self.prepare_rows(old, new)

	def refuse_two_logins(self, old: str, new: str):
		people = frappe.get_all(
			"Cmp Person",
			filters={"name": ("in", (old, new)), "user": ("is", "set")},
			fields=["full_name", "user"],
			order_by="name",
		)
		if len(people) == 2:
			names = [f"{frappe.bold(escape_html(person.full_name))} ({person.user})" for person in people]
			frappe.throw(
				_(
					"{0} and {1} both have a login, and one person can only keep one. Ask the family which one they use. Clear the field Login of the other person, and then merge again."
				).format(*names)
			)

	def prepare_rows(self, old: str, new: str):
		"""Refuse a merge that puts an adult in two households, and note which rows of *old* it leaves over.

		Someone who is in a household twice keeps the role of *new*, the person who stays.
		"""
		rows = frappe.get_all(
			"Cmp Household Member",
			filters={"parenttype": "Cmp Household", "member": ("in", (old, new))},
			fields=["name", "parent", "member", "household_role"],
		)
		if len({row.parent for row in rows}) > 1 and any(row.household_role != CHILD for row in rows):
			frappe.throw(
				_(
					"These two people are in different households, and an adult can only be in one. First merge the two households, and then the two people."
				)
			)
		homes = {row.parent for row in rows if row.member == new}
		# Frappe hands this to after_rename, where the rows of both have the same name.
		self._local = [row.name for row in rows if row.member == old and row.parent in homes]

	def after_rename(self, old: str, new: str, merge: bool = False):
		if not merge:
			return

		doubled = frappe.get_doc("Cmp Person", old)
		# Frappe has checked that the user may change both, and that is enough: no Camp role may delete a person.
		doubled.delete(ignore_permissions=True)
		if doubled.user:
			self.user = doubled.user
			self.save(ignore_permissions=True)
		for home in dict.fromkeys(get_homes(new)):
			household = frappe.get_doc("Cmp Household", home, for_update=True)
			household.members = [row for row in household.members if row.name not in self._local]
			household.save(ignore_permissions=True)
			report_clashes(home, {new})
		keep_restricted(doubled, self)
		join_stays(new)
		self.refresh_names()
		# The forms, the staff checks and the applications of both are theirs now.
		refresh_people(new)
		settle_access(self)
