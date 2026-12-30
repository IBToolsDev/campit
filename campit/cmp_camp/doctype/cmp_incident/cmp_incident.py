# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""An injury, an illness, a danger or bad behavior at camp, as someone on duty reported it.

A confidential one is for Camp Safeguarding alone. The query condition and `has_permission` say so to every way of
Frappe that asks for the record. Four more would tell of it by themselves: a number in a series, so the name is a hash;
the message to everyone who has the list open; the list of linked records; and the list of files, which goes by the
doctype, so a confidential one takes no file.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from campit.cmp_camp.alarms import tell_safeguarding

# Frappe's list of linked records would count it for everyone who can open a person in it.
exclude_from_linked_with = True

INCIDENT = "Cmp Incident"
OPEN = "Open"
SAFEGUARDING_ROLE = "Camp Safeguarding"
REVIEWER_ROLES = {"Camp Manager", SAFEGUARDING_ROLE}
# All that changes after the review. Who reads it is no part of what happened.
CHANGES_LATER = {"status", "is_confidential"}


class CmpIncident(Document):
	def load_from_db(self) -> Document:
		self.name = find_readable(INCIDENT, self.name)
		return super().load_from_db()

	def before_insert(self):
		self.reported_by = frappe.session.user
		self.first_narrative = self.narrative

	def validate(self):
		before = self.get_doc_before_save()
		if any(not (row.person or (row.person_name or "").strip()) for row in self.persons):
			frappe.throw(_("Choose each person, or type their name."))
		self.check_status(before)
		self.check_readers(before)
		if self.is_confidential or (before and before.is_confidential):
			self.flags.notify_update = False

	def check_status(self, before: Document | None):
		old = before.status if before else OPEN
		if self.status != old:
			if REVIEWER_ROLES.isdisjoint(frappe.get_roles()):
				frappe.throw(
					_("Only a Camp Manager or the person for child safety reviews an incident."),
					frappe.PermissionError,
				)
			if before and self.status == OPEN:
				frappe.throw(_("This incident was reviewed. Add a comment for what you learned later."))
		if old != OPEN and any(self.is_changed(field) for field in self.meta.fields):
			frappe.throw(_("This incident was reviewed. Add a comment for what you learned later."))

	def is_changed(self, field) -> bool:
		if field.fieldname in CHANGES_LATER:
			return False
		if field.fieldtype == "Table":
			return not self.is_child_table_same(field.fieldname)
		return self.has_value_changed(field.fieldname)

	def check_readers(self, before: Document | None):
		if before and before.is_confidential and not self.is_confidential and not reads_confidential():
			frappe.throw(_("Only Camp Safeguarding takes Confidential away."), frappe.PermissionError)
		files = {"attached_to_doctype": INCIDENT, "attached_to_name": self.name}
		if self.is_confidential and before and frappe.db.exists("File", files):
			frappe.throw(
				_("Delete the files of this incident first. Others can see them in the list of all files.")
			)

	def on_update(self):
		if self.is_confidential and self.has_value_changed("is_confidential"):
			tell_safeguarding()


def reads_confidential(user: str | None = None) -> bool:
	return SAFEGUARDING_ROLE in frappe.get_roles(user)


def get_permission_query_conditions(user: str | None = None) -> str | None:
	return None if reads_confidential(user) else f"`tab{INCIDENT}`.`is_confidential` = 0"


def has_permission(doc: Document, ptype: str = "read", user: str | None = None) -> bool:
	"""Whoever writes one may say that it is confidential, and then no longer reads it. A nurse changes only what she
	reported herself.
	"""
	# The stored one decides, because the browser sends the other.
	fields = ["is_confidential", "reported_by"]
	stored = frappe.db.get_value(INCIDENT, doc.name, fields, as_dict=True) if doc.name else None
	if ptype == "create" or not stored:
		return True
	if stored.is_confidential:
		return reads_confidential(user)
	if ptype != "write" or not REVIEWER_ROLES.isdisjoint(frappe.get_roles(user)):
		return True
	return stored.reported_by == (user or frappe.session.user)


def find_readable(doctype: str, name: str | dict | list) -> str:
	"""*name*, or the first one that the user reads when *name* is a filter.

	`frappe.client.get` takes a filter from the browser and answers "not found" or "not allowed". So everyone who reads
	an incident could guess, word by word, what a confidential one says.
	"""
	if isinstance(name, str | int):
		return name
	found = frappe.get_list(doctype, filters=name, parent_doctype=INCIDENT, pluck="name", limit=1)
	return found[0] if found else ""


def refuse_file(file: Document, method: str | None = None) -> None:
	"""validate of a File: a confidential incident takes none."""
	if file.attached_to_doctype != INCIDENT or not file.attached_to_name:
		return
	if frappe.db.get_value(INCIDENT, file.attached_to_name, "is_confidential"):
		frappe.throw(
			_(
				"A confidential report takes no file. Write in words what it shows, and keep it in a safe place."
			)
		)
