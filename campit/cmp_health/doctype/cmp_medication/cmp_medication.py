# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import nowdate

STATUSES = PENDING, ACCEPTED, REFUSED, STOPPED, RETURNED = (
	"Pending",
	"Accepted",
	"Refused",
	"Stopped",
	"Returned",
)
TIMES = ("at_breakfast", "at_lunch", "at_dinner", "at_bedtime")
# What only the camp app sets, on the copy for one camp week.
CAMP_FIELDS = (
	"registration",
	"event",
	"family_medication",
	"first_dose_on",
	"count_received",
	"count_per_dose",
	"count_left",
	"accepted_on",
	"accepted_by",
	"refusal_reason",
	"stopped_on",
	"stopped_by",
	"stop_reason",
	"returned_on",
	"count_returned",
	"send_key",
)

# Frappe's list of linked records would count it for everyone who can open the person.
exclude_from_linked_with = True


class CmpMedication(Document):
	"""A medicine that someone takes at camp.

	Without a registration it is what the family wrote down, for every camp week. When the nurse decides about it, the
	camp gets a copy for that registration, and only campit/cmp_health/medicines.py writes one. A copy stays as it is,
	because the doses belong to its words.

	Code that saves the health form of the person after this sets `flags.with_health_form`.
	"""

	def validate(self):
		if not self.flags.set_by_code:
			self.keep_with_family()
		if not self.is_prn:
			self.prn_instructions = None
			# Midnight is a time too.
			if not any(self.get(time) for time in TIMES) and self.other_time in (None, ""):
				frappe.throw(_("Choose when this medicine is given."))

	def keep_with_family(self) -> None:
		"""Refuse a copy that somebody types, imports or changes, and leave the row of the family without a camp week."""
		before = self.get_doc_before_save()
		if self.registration or (before and before.registration):
			frappe.throw(
				_(
					"The camp has this medicine for one camp week, so it stays as it is. Stop it in the camp app and add a new one there."
				)
			)
		self.update({**dict.fromkeys(CAMP_FIELDS), "status": PENDING})

	def after_insert(self):
		if not self.registration:
			profile = {"person": self.person}
			frappe.db.set_value(
				"Cmp Health Profile", profile, "takes_medications", "Yes", update_modified=False
			)

	def on_trash(self):
		# No request of a browser can say this, and Frappe lets Administrator do everything else.
		if self.registration and not self.flags.ignore_permissions:
			frappe.throw(
				_("The camp has this medicine for one camp week, so it stays."), frappe.PermissionError
			)

	def save_by_code(self, **values) -> None:
		"""Store *values* in the copy of the camp. The caller has checked the nurse and holds the lock."""
		self.update(values)
		self.flags.set_by_code = True
		try:
			self.save(ignore_permissions=True)
		finally:
			self.flags.set_by_code = False

	def on_update(self):
		"""Give the health form a new `modified`: a family that has it open reads this medicine again before they
		change it. Not for a copy of the camp, or each dose would tell the family that their form has changed.
		"""
		if self.registration or self.flags.with_health_form:
			return
		if name := frappe.db.get_value("Cmp Health Profile", {"person": self.person}, "name"):
			frappe.get_doc("Cmp Health Profile", name).db_set("person", self.person, notify=True)


def get_medications(person: str, fields: list[str] | None = None) -> list[frappe._dict]:
	"""The medicines that the family of *person* wrote down, for every camp week."""
	return frappe.get_all(
		"Cmp Medication",
		filters={"person": person, "registration": ("is", "not set")},
		fields=fields or ["name"],
		order_by="creation, name",
	)


def get_camp_answers(person: str) -> dict[str, frappe._dict]:
	"""{medicine of the family: what the camp decided about it}, for the camp weeks of *person* that are not over:
	{status, title of the camp week}, the last answer. Never why, and never a dose.

	A medicine that nobody gave back after last summer must not keep the family from changing it this summer.
	"""
	rows = frappe.get_all(
		"Cmp Medication",
		filters={
			"person": person,
			"family_medication": ("is", "set"),
			"event.end_date": (">=", nowdate()),
		},
		fields=["family_medication", "status", "event.title as title"],
		order_by="creation, name",
	)
	answers = {}
	for row in rows:
		before = answers.get(row.family_medication)
		# While one camp week has it, the family changes nothing, whatever another one said.
		if not before or before.status != ACCEPTED:
			answers[row.family_medication] = frappe._dict(status=row.status, title=row.title)
	return answers
