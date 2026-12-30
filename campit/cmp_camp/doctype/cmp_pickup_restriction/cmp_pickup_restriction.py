# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Someone who must not collect a child. What it changes for them is in campit/cmp_camp/pickup.py.

When a household holds both, the office decides who leaves it: the other adults there would go on reading about
the child, registering and collecting them.
"""

from typing import Literal

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from campit.cmp_camp.household import get_guardians, get_guardians_for
from campit.cmp_camp.pickup import (
	PICKUP,
	find_clashes,
	get_active_restrictions,
	get_homes,
	is_restricted,
	report_alike_adults,
	report_meetings,
	report_pickup,
	report_second_records,
	report_workers,
	tell_managers,
)
from campit.cmp_camp.recipients import get_readers, get_subject
from campit.cmp_camp.seats import CANCELLED
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import check_contacts
from campit.orders import retry_when_busy
from campit.photos import refuse_public_files
from campit.sealed import sealed_request

# Frappe's list of linked records would count it for everyone who can open the child.
exclude_from_linked_with = True

# What the office says about someone in a household with the child: they leave, the child leaves, or they are
# somebody else with the same name.
PERSON_LEAVES, CHILD_LEAVES, SOMEBODY_ELSE = "person", "child", "namesake"


class CmpPickupRestriction(Document):
	def onload(self):
		self.set_onload("clashes", self.get_clashes())

	def validate(self):
		refuse_public_files(self, "photo", "court_order")
		self.set_name_of_person()
		if not (self.restricted_person or self.restricted_name):
			frappe.throw(_("Choose the Restricted Person, or type their name."))
		if self.restricted_person == self.child:
			frappe.throw(_("The Restricted Person cannot be the child."))
		if self.has_value_changed("restricted_name") or self.namesake == self.restricted_person:
			self.namesake = None

	def set_name_of_person(self):
		"""The name of another Restricted Person takes the place of the old one. A name that the office typed stays,
		because families know the person by it.
		"""
		self.restricted_name = (self.restricted_name or "").strip()
		before = self.get_doc_before_save()
		is_someone_else = (
			before
			and before.restricted_person not in (None, "", self.restricted_person)
			and before.restricted_name == self.restricted_name
		)
		if self.restricted_person and (is_someone_else or not self.restricted_name):
			self.restricted_name = frappe.db.get_value("Cmp Person", self.restricted_person, "full_name")

	def on_update(self):
		if not self.is_active:
			return
		# First, because everything locks a household before its registrations.
		if self.means_someone_new():
			self.open_pickup_lists()
		move_registrations(self.child)
		pickups = frappe.get_all(
			PICKUP,
			filters={"family": ("in", get_homes(self.child)), "camper": ("in", ("", None, self.child))},
			fields=["name", "person", "person_name", "phone"],
		)
		for pickup in pickups:
			report_pickup(pickup, [self.child])
		report_alike_adults(self.child)
		check_contacts(self.child)
		coming = {"attendee": self.child, "status": ("!=", CANCELLED), "event.end_date": (">=", nowdate())}
		report_meetings(self.child, frappe.get_all("Cmp Registration", filters=coming, pluck="event"))
		report_workers(self.child)
		report_second_records(self.child)

	def means_someone_new(self) -> bool:
		"""True when this save makes the restriction, brings it back, or lets it mean another person or child."""
		before = self.get_doc_before_save()
		return (
			not before
			or bool(before.valid_until and getdate(before.valid_until) < getdate())
			or any(
				self.has_value_changed(field) for field in ("child", "restricted_person", "restricted_name")
			)
		)

	def open_pickup_lists(self):
		"""Ask for each pickup list again on which the restricted person had a say, as a guardian or by what they
		wrote. Another guardian confirms it, and the Camp Managers read whom the restricted person put there.
		"""
		for home in get_homes(self.child):
			people = [clash.person for clash in find_clashes(home) if clash.restriction == self.name]
			had_say = not set(people).isdisjoint(get_guardians(home))
			if self.restricted_person:
				people.append(self.restricted_person)
			filters = {"name": ("in", people), "user": ("is", "set")}
			users = ("in", frappe.get_all("Cmp Person", filters=filters, pluck="user"))
			pickups = frappe.get_all(
				PICKUP,
				filters={"family": home, "camper": ("in", ("", None, self.child))},
				or_filters={"owner": users, "modified_by": users},
				fields=["person", "person_name", "phone"],
				order_by="person_name",
			)
			for pickup in pickups:
				# The other notice names those who must not collect the child either.
				if not is_restricted(self.child, pickup.person, pickup.person_name, pickup.phone):
					sentence = _(
						"{0} must not collect {1}, and wrote {2} on the pickup list. Ask another guardian whether {2} still may."
					)
					tell_managers(
						self.name, sentence, self.restricted_name, self.child_name, pickup.person_name
					)
			if had_say or pickups:
				household = frappe.get_doc("Cmp Household", home, for_update=True)
				household.pickup_confirmed_on = None
				household.save(ignore_permissions=True)

	@property
	def is_active(self) -> bool:
		return any(row.name == self.name for row in get_active_restrictions(self.child))

	def get_clashes(self) -> list[dict]:
		"""Who is in a household with the child, with what the office needs to know to choose who leaves."""
		homes = get_homes(self.child)
		return [
			{
				**clash,
				"household": home,
				"family_name": frappe.db.get_value("Cmp Household", home, "family_name"),
				"is_linked": clash.person == self.restricted_person,
				"is_only_guardian": not get_guardians_for(self.child, home),
				"has_other_home": any(
					get_guardians_for(self.child, other) for other in homes if other != home
				),
			}
			for home in homes
			for clash in find_clashes(home)
			if clash.restriction == self.name
		]

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def settle(self, answers: list[dict]) -> None:
		"""Do what the office chose for the people of `get_clashes`: *answers* are {household, person, choice}, and
		each choice is PERSON_LEAVES, CHILD_LEAVES or SOMEBODY_ELSE.
		"""
		restriction = frappe.get_doc(self.doctype, self.name, for_update=True)
		restriction.check_permission("write")
		clashes = {(clash["household"], clash["person"]): clash for clash in restriction.get_clashes()}
		for answer in answers:
			# Without a clash, a second tap or someone else was faster.
			if clash := clashes.get((answer.get("household"), answer.get("person"))):
				restriction.settle_one(clash, answer.get("choice"))
		move_registrations(restriction.child)

	def settle_one(self, clash: dict, choice: Literal["person", "child", "namesake"]):
		if choice not in (PERSON_LEAVES, CHILD_LEAVES, SOMEBODY_ELSE):
			frappe.throw(_("Choose who leaves the household."))
		if choice == SOMEBODY_ELSE:
			if clash["is_linked"]:
				frappe.throw(_("This is the Restricted Person."))
			self.namesake = clash["person"]
		elif not self.restricted_person:
			self.restricted_person = clash["person"]
		self.save()

		if choice == CHILD_LEAVES and not clash["has_other_home"]:
			frappe.throw(_("First put the child into the household of another guardian."))
		if choice != SOMEBODY_ELSE:
			household = frappe.get_doc("Cmp Household", clash["household"], for_update=True)
			household.remove_member(self.child if choice == CHILD_LEAVES else clash["person"])


def move_registrations(child: str) -> None:
	"""Bring the registrations of *child* whose camp week is not over to a household of the child, and to a guardian
	whom nothing keeps from them.
	"""
	homes = get_homes(child)
	safe_homes = [home for home in homes if get_guardians_for(child, home)]
	filters = {"attendee": child, "event.end_date": (">=", nowdate())}
	for name in frappe.get_all("Cmp Registration", filters=filters, pluck="name", order_by="name"):
		registration = frappe.get_doc("Cmp Registration", name, for_update=True)
		is_moved = safe_homes and registration.household not in homes
		if is_moved:
			registration.household = safe_homes[0]
		elif not is_restricted(child, registration.person, None, None):
			continue
		if registration.person != child:
			[readers] = get_readers([get_subject(registration)]).values()
			registration.person = next(iter(readers), child)
		registration.save(ignore_permissions=True)
