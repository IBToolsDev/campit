# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.utils import get_datetime, getdate

YES, NO = "Yes", "No"
NOT_REVIEWED, REVIEWED, FOLLOW_UP = "Not Reviewed", "Reviewed", "Needs Follow-Up"

# Each question that must be answered, and what is asked after a Yes. Empty is no answer, and never a No.
DETAILS = {
	"has_allergies": ("allergies", "food_allergies", "allergy_severity", "needs_epinephrine"),
	"has_special_diet": ("diet",),
	"has_conditions": ("conditions",),
	"has_activity_limits": ("activity_limits",),
	"takes_medications": (),
}
# What the family types once for several children.
SHARED_FIELDS = (
	"insurance_company",
	"insurance_policy_number",
	"physician_name",
	"physician_phone",
	"emergency_contact_name",
	"emergency_contact_phone",
	"emergency_contact_2_name",
	"emergency_contact_2_phone",
)
# All that a family fills in. A field that is not in here belongs to the nurse.
FAMILY_FIELDS = (
	*(field for question, details in DETAILS.items() for field in (question, *details)),
	"medical_notes",
	"immunizations_up_to_date",
	"otc_permission",
	*SHARED_FIELDS,
)
DOCUMENTS = ("immunization_record", "insurance_card")
# What staff are warned of (campit/cmp_health/flags.py), so a change after the review must stand out.
WARNINGS = (
	"allergies",
	"food_allergies",
	"allergy_severity",
	"needs_epinephrine",
	"diet",
	"activity_limits",
)
# Only the review sets these (campit/cmp_health/review.py).
REVIEW_FIELDS = (
	"review_status",
	"reviewed_by",
	"reviewed_on",
	"review_question",
	"reviewed_facts",
	"staff_note",
	"staff_activity_limits",
)
CHANGED_MEANWHILE = N_("Someone changed this form in the meantime. Please look at it again.")


class CmpHealthProfile(Document):
	"""The health form of one person, for all camp weeks.

	Code that saves for the family sets `flags.from_family`, and the review sets `flags.in_review`.
	"""

	def validate(self):
		self.restore_review_fields()
		self.tidy_answers()
		if self.confirmed_by_family_on and getdate(self.confirmed_by_family_on) > getdate():
			frappe.throw(_("The day on which the form was finished is in the future."))
		self.keep_review_true()

	def restore_review_fields(self):
		if self.flags.in_review:
			return
		before = self.get_doc_before_save()
		for field in REVIEW_FIELDS:
			self.set(field, before.get(field) if before else self.meta.get_field(field).default)

	def tidy_answers(self):
		"""Empty what stands behind a No. Something that is typed there without an answer is a Yes."""
		for field in FAMILY_FIELDS:
			self.set(field, self.get(field) or None)
		for question, details in DETAILS.items():
			if self.get(question) == NO:
				self.update(dict.fromkeys(details))
			elif any(self.get(field) for field in details):
				self.set(question, YES)

	def keep_review_true(self):
		"""A change by the family waits for the nurse again. What the nurse changes, she has seen."""
		if self.is_new() or self.flags.in_review:
			return
		if self.flags.from_family:
			if any(self.has_value_changed(field) for field in (*FAMILY_FIELDS, *DOCUMENTS)):
				self.review_status = NOT_REVIEWED
		elif self.reviewed_facts:
			changed = {field: self.get(field) for field in WARNINGS if self.has_value_changed(field)}
			self.reviewed_facts = frappe.as_json({**self.get_reviewed(), **changed})

	def get_reviewed(self) -> dict:
		"""{field: value} of WARNINGS at the last review, or nothing when there was none."""
		return frappe.parse_json(self.reviewed_facts or "{}")

	@property
	def version(self) -> str:
		"""The last change, as the web app and the review send it back."""
		return get_version(self.modified)

	def check_is_seen(self, modified: str | None, is_stored: bool) -> None:
		"""Refuse a change by someone who read this form before its last change, at *modified*.

		A second try passes: *is_stored* says that the change is made already, and the same user made it.
		"""
		seen = None if self.is_new() else self.version
		if seen == (get_version(modified) if modified else None):
			return
		if not (is_stored and self.modified_by == frappe.session.user):
			frappe.throw(_(CHANGED_MEANWHILE))


def get_version(modified) -> str:
	return get_datetime(modified).isoformat(sep=" ", timespec="microseconds")
