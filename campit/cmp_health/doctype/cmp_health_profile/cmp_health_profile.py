# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.utils import get_datetime, getdate, now_datetime, nowdate

from campit.cmp_camp.pickup import check_phone, find_restrictions, tell_managers
from campit.cmp_camp.recipients import Subject
from campit.cmp_health.doctype.cmp_medication.cmp_medication import get_camp_answers, get_medications
from campit.photos import refuse_public_files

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
CONTACTS = (
	("emergency_contact_name", "emergency_contact_phone"),
	("emergency_contact_2_name", "emergency_contact_2_phone"),
)
INSURANCE = ("insurance_company", "insurance_policy_number")
# What the family types once for several children. The fields of a group belong together: a phone number says nothing
# without its name.
SHARED_GROUPS = (INSURANCE, ("physician_name", "physician_phone"), *CONTACTS)
SHARED_FIELDS = tuple(field for group in SHARED_GROUPS for field in group)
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

# Frappe's list of linked records would count it for everyone who can open the person.
exclude_from_linked_with = True


class CmpHealthProfile(Document):
	"""The health form of one person, for all camp weeks.

	Code that saves a change of the family sets `flags.from_family`. Only `set_review` changes REVIEW_FIELDS.
	"""

	def onload(self):
		self.set_onload("changes", self.get_changes())
		answers = get_camp_answers(self.person)
		rows = get_medications(self.person, ["name", "medication_name", "dose"])
		self.set_onload("medications", [{**row, "camp": answers.get(row.name)} for row in rows])
		if self.review_status == FOLLOW_UP:
			self.set_onload("email_problems", self.get_email_problems())

	def get_email_problems(self) -> list[str]:
		"""Whether the question of the nurse reaches somebody. Not whom: who is missing in a list of names says something
		about them that is not hers to know.
		"""
		from campit.cmp_health.review import get_recipients

		if get_recipients(self.subjects):
			return []
		return [_("No email about your question reaches the family. Please call them.")]

	def validate(self):
		refuse_public_files(self, *DOCUMENTS)
		self.restore_review_fields()
		self.tidy_answers()
		for _name, phone in CONTACTS:
			check_phone(self.get(phone))
		if self.confirmed_by_family_on and getdate(self.confirmed_by_family_on) > getdate():
			frappe.throw(_("The day on which the form was finished is in the future."))
		if self.takes_medications == NO and get_medications(self.person):
			frappe.throw(_("There are medicines in this health form. Remove them before you answer No."))
		self.keep_review_true()

	def on_update(self):
		if any(self.has_value_changed(field) for contact in CONTACTS for field in contact):
			check_contacts(self.person)

	def set_review(self, values: dict, user: str) -> None:
		"""Let the next save keep *values*, some of REVIEW_FIELDS, as what *user* decided now."""
		self.update({**values, "reviewed_by": user, "reviewed_on": now_datetime()})
		if self.review_status == REVIEWED:
			self.reviewed_facts = frappe.as_json({field: self.get(field) for field in WARNINGS})
		self.flags.in_review = True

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
		if self.flags.from_family:
			self.review_status = NOT_REVIEWED
		elif self.reviewed_facts and not self.flags.in_review:
			changed = {field: self.get(field) for field in WARNINGS if self.has_value_changed(field)}
			self.reviewed_facts = frappe.as_json({**self.get_reviewed(), **changed})

	def get_reviewed(self) -> dict:
		"""{field: value} of WARNINGS at the last review, or nothing when there was none."""
		return frappe.parse_json(self.reviewed_facts or "{}")

	def get_changes(self) -> list[dict]:
		"""[{label, before, now}] of the warnings that differ from the last review; nothing before the first one."""
		reviewed = self.get_reviewed()
		return [
			{
				"label": self.meta.get_translated_label(field),
				"before": reviewed[field],
				"now": self.get(field),
			}
			for field in WARNINGS
			if reviewed and reviewed[field] != (self.get(field) or None)
		]

	@property
	def subjects(self) -> list[Subject]:
		"""For `recipients.get_readers`: the readers in each household of a child, or an adult themselves. Someone of adult
		age who serves at camp is an adult, whatever their household calls them."""
		# Imported late, because it imports orders, which imports the module of the sample data, and that this one.
		from campit.cmp_camp.staff import get_staff_registrations

		places = get_staff_registrations({"attendee": self.person, "event.end_date": (">=", nowdate())})
		return [Subject(self.person, None, is_staff=bool(places))]

	@property
	def version(self) -> str | None:
		"""The last change, as the web app and the review send it back. None before the first save."""
		return None if self.is_new() else get_version(self.modified)

	def check_is_seen(self, modified: str | None, is_stored: bool) -> None:
		"""Refuse a change by someone who read this form before its last change, at *modified*.

		A second try passes: *is_stored* says that the change is made already, and the same user made it.
		"""
		if self.version == (get_version(modified) if modified else None):
			return
		if not (is_stored and self.modified_by == frappe.session.user):
			frappe.throw(_(CHANGED_MEANWHILE))


def check_contacts(person: str) -> None:
	"""Tell the Camp Managers when the health form of *person* names someone who must not collect them.

	They cannot open the form, so the notice says who can change it. The family gets no word about it.
	"""
	fields = [field for contact in CONTACTS for field in contact]
	contacts = frappe.db.get_value("Cmp Health Profile", {"person": person}, fields, as_dict=True) or {}
	found = {
		restriction
		for name, phone in CONTACTS
		if contacts.get(name)
		for restriction in find_restrictions(person, None, contacts[name], contacts[phone])
	}
	for restriction in found:
		sentence = _("The health form names this person as an emergency contact. Ask the nurse to change it.")
		tell_managers(restriction, sentence)


def get_version(modified) -> str:
	return get_datetime(modified).isoformat(sep=" ", timespec="microseconds")
