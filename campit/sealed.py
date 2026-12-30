# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The doctypes that hold children's health and safety data, and who may hold a permission row on each.

A sealed doctype grants no share, export, import, print, email or delete right and has no System Manager row. It
keeps Track Views on and Track Changes off (a Version row copies the data to every System Manager), has no
global search field, no web view, no Web Form and no place on a dashboard, and its module has
`exclude_from_linked_with`, because Frappe counts linked records for people who cannot open them.
campit/tests/test_sealed_hygiene.py checks each of these for each sealed doctype that exists.

Frappe copies the whole request into its Error Log when a server error happens, and every System Manager reads
it. So each method that takes or returns such data has `@sealed_request`, and `empty_error_log` empties the row
when Frappe's own methods fail, such as the save of a form. What families and the office write stays out of it in
the same two ways: answers, notes, and why somebody asks for help, cancels, gets money back or is an exception.
"""

import re
import traceback
from collections.abc import Callable
from functools import wraps
from pathlib import Path

import frappe
from frappe import _
from frappe.desk.query_report import get_reference_report
from frappe.model.document import Document
from frappe.utils import get_fullname

SEALED_DOCTYPES: dict[str, tuple[str, ...]] = {
	"Cmp Health Profile": ("Camp Health",),
	"Cmp Medication": ("Camp Health",),
	"Cmp Medication Dose": ("Camp Health",),
	"Cmp Health Visit": ("Camp Health",),
	"Cmp Incident": ("Camp Manager", "Camp Health", "Camp Safeguarding"),
	"Cmp Incident Person": ("Camp Manager", "Camp Health", "Camp Safeguarding"),
	"Cmp Pickup Restriction": ("Camp Manager",),
	"Cmp Background Check": ("Camp Manager",),
}

# What an error about sealed data, an answer, a note or a reason has in its text: the doctype, its file, code that
# reads the data, the staff app, the name of a field, or a row that such code holds, such as an item of readiness.py.
# The answers to a form, of an applicant and of a referee are in a Cmp Form Response, and Cmp Decision is as quiet:
# neither is sealed itself.
SEALED_MARKS = (
	*SEALED_DOCTYPES,
	*(frappe.scrub(doctype) for doctype in SEALED_DOCTYPES),
	"campit/sealed.py",
	"campit/cmp_camp/pickup.py",
	"campit/cmp_camp/cabins.py",
	"campit/cmp_camp/season_close.py",
	"campit/cmp_health/",
	"campit/health_form.py",
	"campit/cmp_staff/",
	"campit/cmp_camp/readiness.py",
	"'kind': 'Check'",
	"campit/cmp_camp/required_forms.py",
	"campit/cmp_camp/hiring.py",
	"campit/form_page.py",
	"campit/forms_page.py",
	"campit/references.py",
	"campit/staff_applications.py",
	"campit/staff_app.py",
	"campit/arrive.py",
	"campit/depart.py",
	"campit/cmp_camp/on_site.py",
	"campit/cmp_camp/kitchen.py",
	"campit/cmp_camp/prints.py",
	"campit/cmp_camp/stays.py",
	"campit/cmp_camp/gate_search.py",
	"campit/cabin_life.py",
	"campit/incidents.py",
	"campit/decisions.py",
	"campit/today.py",
	"campit/urgent.py",
	"Cmp Check In",
	"cmp_check_in",
	"Cmp Decision",
	"cmp_decision",
	"Cmp Form Response",
	"cmp_form_response",
	"restricted_person",
	"campit/orders.py",
	"campit/office.py",
	"campit/inquiries.py",
	"campit/uploads.py",
	"campit/register_again.py",
	"campit/cmp_camp/questions.py",
	"campit/cmp_camp/last_answers.py",
	"Cmp Registration",
	"cmp_registration",
	"Cmp Answer",
	"Cmp Authorized Pickup",
	"Cmp Payment Refund",
	"aid_reason",
	"cabin_notes",
	"roommate_request",
)

# These are not sealed, because the office exports and prints them, but no email that Frappe writes tells about one: who
# took a child home and why somebody made an exception, and what a camper decided.
QUIET_DOCTYPES = (*SEALED_DOCTYPES, "Cmp Check In", "Cmp Decision")
# Nobody gets a scheduled email with these. A Comment can be about one of them.
NEVER_EMAILED = (*QUIET_DOCTYPES, "Comment")

# What a traceback says without a value: each place, and the type of the error.
PLACE = re.compile(r'File ".*", line \d+, in \w+|^[\w.]+(?:Error|Exception)(?=:|$)', re.MULTILINE)
# How each title that Campit writes itself begins. It names a record and holds no value.
OWN_TITLE = "Campit "

# What a method refuses by itself, and what `orders.retry_when_busy` tries again.
EXPECTED_ERRORS = (
	frappe.ValidationError,
	frappe.PermissionError,
	frappe.QueryDeadlockError,
	frappe.QueryTimeoutError,
)


class SealedError(Exception):
	"""A server error whose cause Frappe must not write down."""

	http_status_code = 500
	skip_error_log = True


def sealed_request(function: Callable) -> Callable:
	"""Put a fixed sentence in place of an unexpected error of *function*, whose text can hold private data.

	The file log of Campit keeps where it happened. It goes under `orders.retry_when_busy`.
	"""

	@wraps(function)
	def run(*args, **kwargs):
		try:
			return function(*args, **kwargs)
		except EXPECTED_ERRORS:
			raise
		except Exception as error:
			place = traceback.extract_tb(error.__traceback__)[-1]
			frappe.logger("campit").error(
				f"{function.__name__}: {type(error).__name__} in {Path(place.filename).name}, line {place.lineno}"
			)
		frappe.throw(_("Something went wrong at the camp's website. Please try again."), SealedError)

	return run


def empty_error_log(log: Document, method: str | None = None) -> None:
	"""Take the request, the values and the title out of a new row of Error Log that is about private data."""
	text = f"{log.method} {log.error} {log.metadata}"
	if not any(mark in text for mark in SEALED_MARKS):
		return
	if not (log.method or "").startswith(OWN_TITLE):
		log.method = "An error with private data"
	log.error = "\n".join(PLACE.findall(log.error or ""))
	log.metadata = None


def empty_notice(notice: Document, method: str | None = None) -> None:
	"""before_insert of a Notification Log: Frappe emails a comment to whomever it mentions, with the title of what it is
	about, and an assignment with its description.
	"""
	if notice.document_type not in QUIET_DOCTYPES or notice.type not in ("Mention", "Assignment"):
		return
	notice.title = _("{0} asks you to open a page in Campit.").format(get_fullname(notice.from_user))
	notice.subject = notice.title
	notice.description = notice.email_content = None


def keep_comment(comment: Document, method: str | None = None) -> None:
	"""validate of a Comment. What Campit notes about one of its records is a log, such as with whom a child had left
	before somebody undid it, and so is whatever stands on a sealed record.
	"""
	before = comment.get_doc_before_save()
	if not before or not (before.reference_doctype or "").startswith("Cmp "):
		return
	if before.comment_type == "Info" or before.reference_doctype in SEALED_DOCTYPES:
		frappe.throw(_("A note stays as it was written. Add a new one."), frappe.PermissionError)


class CheckedReportEmail:
	"""Added to Auto Email Report, which sends a report on a schedule to any address. Of the data of Campit it takes only
	what whoever set it up may export, and nothing of NEVER_EMAILED. Reports of other apps stay as they are.
	"""

	def validate(self):
		super().validate()
		self.refuse_kept_data()

	def get_report_content(self):
		# Someone can change the report after they set up the email.
		self.refuse_kept_data()
		return super().get_report_content()

	def refuse_kept_data(self) -> None:
		report = frappe.get_doc("Report", self.report)
		for doctype in {report.ref_doctype, get_reference_report(report).ref_doctype}:
			if doctype in NEVER_EMAILED:
				frappe.throw(
					_(
						"Campit sends no email with this report, because it can hold health, safety or other private data."
					),
					frappe.PermissionError,
				)
			if doctype.startswith("Cmp ") and not frappe.has_permission(
				doctype, "export", user=self.modified_by
			):
				frappe.throw(
					_("You need the right to export this data before Campit sends it by email."),
					frappe.PermissionError,
				)
