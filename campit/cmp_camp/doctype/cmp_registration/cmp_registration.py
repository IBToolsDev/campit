# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""One camper or staff member in one camp week, and what moves them from one status to the next.

Pending waits for the office, and later for a payment. Waitlisted waits for a free place. A registration that
the camp declines is Cancelled too, with DECLINED as its reason.
"""

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.utils import cstr, now_datetime

from campit.cmp_camp.questions import attach_files, check_answers
from campit.cmp_camp.seats import CANCELLED, CONFIRMED, PENDING, lock_session

CAMP_APP, DESK = "Camp App", "Desk"
DECLINED = N_("Declined by the camp")
PASS_KEY_LENGTH = 20
# Only code sets these. A save from the form puts the stored value back.
PROTECTED_FIELDS = (
	"status",
	"hold_expires_on",
	"approved_by",
	"cancel_reason",
	"cancelled_on",
	"overridden_by",
	"source",
	"order_key",
	"pass_key",
	"forms_status",
	"missing_items",
	"swim_level",
	"swim_tested_on",
	"discount",
	"adjustment",
	"adjustment_reason",
	"amount_due",
	"amount_paid",
	"payment_status",
	"sponsor",
	"sponsor_amount",
	"aid_requested",
	"aid_amount_requested",
	"aid_reason",
	"aid_amount",
)
# These too, once the registration is stored.
FIXED_FIELDS = ("event", "attendee")


class CmpRegistration(Document):
	def validate(self):
		self.restore_protected_fields()
		self.set_names()
		if self.has_value_changed("override_reason"):
			self.overridden_by = frappe.session.user if self.override_reason else None
		if self.is_new():
			self.register()

	def after_insert(self):
		if self.answers:
			attach_files(self, frappe.db.get_value("Cmp Session", self.event, "question_set"))

	def restore_protected_fields(self):
		if self.flags.set_by_code:
			return
		before = self.get_doc_before_save()
		for fieldname in (*PROTECTED_FIELDS, *(FIXED_FIELDS if before else ())):
			self.set(fieldname, before.get(fieldname) if before else self.meta.get_field(fieldname).default)

	def set_names(self):
		"""Who registered, with their contact details of today, and the title: "Anna Smith, Junior Week"."""
		self.person = self.person or self.attendee
		fields = ["full_name", "primary_email", "primary_phone"]
		contact = frappe.db.get_value("Cmp Person", self.person, fields)
		self.registrant_name, self.email, self.phone = contact
		self.attendee_name = frappe.db.get_value("Cmp Person", self.attendee, "full_name")
		self.title = get_title(self.attendee_name, frappe.db.get_value("Cmp Session", self.event, "title"))

	def register(self):
		"""Check a new registration under the lock of its session, and decide its status."""
		session = lock_session(self.event)
		self.pass_key = frappe.generate_hash(length=PASS_KEY_LENGTH)
		self.set_answers(session.question_set)
		if self.source == DESK and session.sign_up_requires_approval:
			self.approved_by = frappe.session.user
		self.status = self.get_status(session)

	def set_answers(self, question_set: str | None):
		"""Check the answers. The office may leave all of them out: a phone call rarely has them."""
		answers = {row.question: row.answer for row in self.answers}
		is_asked = question_set and (answers or self.source != DESK)
		self.set("answers", check_answers(question_set, answers) if is_asked else [])

	def get_status(self, session: Document) -> str:
		if session.sign_up_requires_approval and not self.approved_by:
			return PENDING
		return CONFIRMED

	@frappe.whitelist(methods=["POST"])
	def approve(self) -> None:
		"""Say yes to a registration that waits for the office. Sends messages."""
		session = lock_for_change(self)
		self.refuse_unless_waiting_for_office()
		self.approved_by = frappe.session.user
		self.save_by_code(status=self.get_status(session))
		queue_change(self.name, "Approved")

	@frappe.whitelist(methods=["POST"])
	def decline(self, reason: str | None = None) -> None:
		"""Say no to a registration that waits for the office. Sends messages.

		*reason* is a note for the office, which the family does not see.
		"""
		lock_for_change(self)
		self.refuse_unless_waiting_for_office()
		self.release(DECLINED, "Declined")
		if reason:
			self.add_comment("Comment", _("Declined: {0}").format(reason))

	@frappe.whitelist(methods=["POST"])
	def cancel(self, reason: str = "") -> None:
		"""Cancel, and give the place to the waitlist. Sends messages. A second call changes nothing."""
		lock_for_change(self)
		if self.status == CANCELLED:
			return
		if not cstr(reason).strip():
			frappe.throw(_("Give a reason for the cancellation."))
		self.release(cstr(reason).strip(), "Cancelled")

	@frappe.whitelist(methods=["POST"])
	def reinstate(self) -> None:
		"""Take a cancelled registration back, with the status that a new one gets now. Sends messages."""
		session = lock_for_change(self)
		if self.status != CANCELLED:
			frappe.throw(_("This registration is not cancelled."))
		self.save_by_code(status=self.get_status(session), cancel_reason=None, cancelled_on=None)
		queue_change(self.name, "Reinstated")

	def refuse_unless_waiting_for_office(self):
		if self.status != PENDING or self.hold_expires_on:
			frappe.throw(_("This registration is not waiting for the office."))

	def release(self, reason: str, kind: str):
		"""Cancel under the lock of the session."""
		self.save_by_code(
			status=CANCELLED, cancel_reason=reason, cancelled_on=now_datetime(), hold_expires_on=None
		)
		queue_change(self.name, kind)

	def save_by_code(self, **values):
		"""Save *values*, protected fields too. The caller has checked the right to do this."""
		self.update(values)
		self.flags.set_by_code = True
		try:
			self.save(ignore_permissions=True)
		finally:
			self.flags.set_by_code = False


def lock_for_change(registration: CmpRegistration) -> Document:
	"""Load *registration* as it is stored now, under the lock of its session, and return the session.

	For someone who may change registrations. Code that has checked another right, such as that of a guardian,
	sets `flags.ignore_permissions` first, which a browser cannot.
	"""
	if not registration.flags.ignore_permissions:
		frappe.get_doc(registration.doctype, registration.name).check_permission("write")
	event = frappe.db.get_value(registration.doctype, registration.name, "event")
	session = lock_session(event)
	registration.flags.for_update = True
	registration.reload()
	if registration.event != event:
		frappe.throw(_("Someone else just moved this registration. Please open it again."))
	return session


def queue_change(registration: str, kind: str) -> None:
	frappe.enqueue(
		"campit.cmp_camp.sending.send_change", registration=registration, kind=kind, enqueue_after_commit=True
	)


def get_title(attendee_name: str, session_title: str) -> str:
	return f"{attendee_name}, {session_title}"


def refresh_titles(**filters: str) -> None:
	"""After a new name of a camper or a camp week: the names and titles of the registrations that *filters* find."""
	for registration in frappe.get_all(
		"Cmp Registration", filters=filters, fields=["name", "attendee", "event"]
	):
		attendee_name = frappe.db.get_value("Cmp Person", registration.attendee, "full_name")
		title = get_title(attendee_name, frappe.db.get_value("Cmp Session", registration.event, "title"))
		values = {"attendee_name": attendee_name, "title": title}
		frappe.db.set_value("Cmp Registration", registration.name, values, update_modified=False)
