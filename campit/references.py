# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""References: the camp writes to those whom an applicant names, and they answer without an account.

A reference is a Cmp Form Response that is stored before it is answered. The key in the email opens the page
/camp/reference/<key>, and Campit keeps only its hash. Opening the page changes nothing, because mail programs open
the links of an email. Only a Camp Manager reads an answer. The applicant learns no more than that there is one.

So nothing in here gives a key, an answer or a name to a log, a job or an error.
"""

import re
from hashlib import sha256

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, add_to_date, format_date, get_url, getdate, now_datetime, nowdate

from campit.accounts import get_address, get_tidy_email, get_tidy_name
from campit.cmp_camp import email_templates
from campit.cmp_camp.consent import is_globally_unsubscribed
from campit.cmp_camp.delivery import EMAIL_CHANNEL, get_sending_problem, store
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import REFERENCE
from campit.cmp_camp.hiring import OPEN_STAGES, REQUESTED, RESPONSE, WITHDRAWN
from campit.cmp_camp.household import members
from campit.cmp_camp.pickup import get_homes
from campit.cmp_camp.placeholders import get_values, render
from campit.cmp_camp.sending import queue_email
from campit.inquiries import LONGEST_ANSWERS
from campit.office_notices import tell_of_new_reference
from campit.orders import retry_when_busy
from campit.public_pages import CALLS_FROM_ONE_PLACE, HOUR, can_send_email
from campit.sealed import sealed_request

PAGE = "/camp/reference"
KEY = re.compile(r"[0-9a-f]{40}")
KEY_DAYS = 30
# A referee who has not answered gets one more email after so many days.
REMINDER_DAYS = 7
# What the page of a key shows: the questions, the thanks, or that the link has ended.
OPEN, ANSWERED, ENDED = "open", "answered", "ended"


def request_reference(application: Document, form: str, referee: dict) -> None:
	"""Keep that *referee* should answer *form* about the person of *application*, and write to them.

	*referee* has first_name, last_name, email and relationship, as `staff_applications.read_referees` gives them.
	"""
	reference = frappe.get_doc(
		{
			"doctype": RESPONSE,
			"question_set": form,
			"kind": REFERENCE,
			"status": REQUESTED,
			"application": application.name,
			**referee,
		}
	)
	send_request(reference, application)


def send_request(reference: Document, application: Document, **values) -> None:
	"""Store *reference* with *values* and a new key, which ends the one before, and send the key to the referee.

	When nobody can write to the address, Requested On stays empty, and the office sees that no email went out.
	"""
	address = values.get("email") or reference.email
	key = now = None
	if can_send_email() and not is_globally_unsubscribed(address):
		key, now = frappe.generate_hash(length=40), now_datetime()
	reference.save_by_code(key_hash=key and get_hash(key), requested_on=now, **values)
	if not key:
		return

	subject, message = email_templates.get_template(email_templates.REFERENCE_REQUEST)
	names = {field: reference.get(field) for field in ("first_name", "last_name", "full_name")}
	filled = {
		**get_values(names),
		"applicant": get_tidy_name(application.full_name),
		"reference_link": get_url(f"{PAGE}/{key}", allow_header_override=False),
		"last_day": format_date(add_days(now, KEY_DAYS), "medium"),
	}
	queue_email(
		address,
		render(subject, filled),
		render(message, filled, is_html=True),
		(RESPONSE, reference.name),
		# A System Manager reads the queue, and the link opens the page.
		redact_message_after_send=True,
	)


def get_hash(key: str) -> str:
	return sha256(key.encode()).hexdigest()


def find_reference(key: str, for_update: bool = False) -> frappe._dict:
	"""{state, name, form, applicant} of the reference that *key* opens. Someone with a key that has ended gets only
	the state, whatever the reason.
	"""
	ended = frappe._dict(state=ENDED)
	if not KEY.fullmatch(key):
		return ended
	reference = frappe.db.get_value(
		RESPONSE,
		{"key_hash": get_hash(key), "kind": REFERENCE},
		["name", "status", "question_set", "application", "requested_on"],
		as_dict=True,
		for_update=for_update,
	)
	if not reference:
		return ended
	if reference.status != REQUESTED:
		return frappe._dict(state=ANSWERED)
	application = frappe.db.get_value(
		RESPONSE, reference.application, ["stage", "full_name"], as_dict=True, for_update=for_update
	)
	if application.stage == WITHDRAWN or reference.requested_on < add_days(now_datetime(), -KEY_DAYS):
		return ended
	return frappe._dict(
		state=OPEN, name=reference.name, form=reference.question_set, applicant=application.full_name
	)


def get_ended_text() -> str:
	return _("This link has ended. Please open the newest email, or call the camp.")


@rate_limit(limit=CALLS_FROM_ONE_PLACE, seconds=HOUR)
@sealed_request
def open_reference(key: str) -> frappe._dict:
	"""What /camp/reference/<key> shows (www/camp_reference). It changes nothing."""
	return find_reference(key)


# nosemgrep: guest-whitelisted-method (a referee has no account and the key says who it is)
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=CALLS_FROM_ONE_PLACE, seconds=HOUR)
@retry_when_busy
@sealed_request
def answer_reference(key: str, answers: dict) -> None:
	"""Keep the *answers* of a referee, {answer name: answer}. A second call changes nothing, and says so to nobody."""
	found = find_reference(key, for_update=True)
	if found.state == ANSWERED:
		return
	if found.state == ENDED:
		frappe.throw(get_ended_text(), frappe.PermissionError)
	if len(frappe.as_json(answers)) > LONGEST_ANSWERS:
		frappe.throw(_("Please write less. You can tell us the rest when you call the camp."))

	reference = frappe.get_doc(RESPONSE, found.name, for_update=True)
	rows = [{"question": question, "answer": answer} for question, answer in answers.items()]
	reference.save_by_code(status="New", answers=rows)
	tell_of_new_reference()


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def ask_again(reference: str, email: str | None = None) -> None:
	"""Send the request to a referee again, also to another address. The key of the earlier email ends."""
	frappe.only_for("Camp Manager")
	doc = frappe.get_doc(RESPONSE, reference, for_update=True)
	doc.check_permission("write")
	if doc.kind != REFERENCE or doc.status != REQUESTED:
		frappe.throw(_("This referee has answered already."))
	application = frappe.get_doc(RESPONSE, doc.application)
	if application.stage == WITHDRAWN:
		frappe.throw(_("The applicant has withdrawn the application."))

	address = get_tidy_email(email or doc.email)
	others = {"application": application.name, "kind": REFERENCE, "name": ("!=", doc.name)}
	check_addresses(application.person, [*frappe.get_all(RESPONSE, others, pluck="email"), address])
	if problem := get_sending_problem(EMAIL_CHANNEL):
		frappe.throw(problem)
	if is_globally_unsubscribed(address):
		frappe.throw(_("{0} wants no email from this site. Ask for another address.").format(address))
	send_request(doc, application, email=address)
	doc.add_comment("Info", _("asked {0} again").format(address))


def check_addresses(person: str, addresses: list[str]) -> None:
	"""Refuse the *addresses* of the referees of *person* when one is their own or of their family, or comes twice."""
	keys = [get_address_key(address) for address in addresses]
	if len(set(keys)) < len(keys):
		frappe.throw(_("Each referee needs an email address of their own."))
	family = {person, *(member for home in get_homes(person) for member in members(home))}
	rows = frappe.get_all("Cmp Person", {"name": ("in", family)}, ["primary_email", "user"])
	own = {row.primary_email for row in rows} | {get_address(row.user) for row in rows if row.user}
	if not {get_address_key(address) for address in own if address}.isdisjoint(keys):
		frappe.throw(_("Please name neither yourself nor someone in your family."))


def get_address_key(address: str) -> str:
	"""*address* without what someone can add to their own one, as in anna+camp@example.com."""
	name, _at, domain = address.strip().lower().partition("@")
	return f"{name.partition('+')[0]}@{domain}"


@sealed_request
def send_reference_reminders() -> None:
	"""Daily job: write once more to each referee who has not answered after a week, with a new key."""
	if not can_send_email() or not frappe.get_cached_doc("Cmp Settings").enable_staff_hiring:
		return
	waiting = {
		"kind": REFERENCE,
		"status": REQUESTED,
		"requested_on": ("<=", add_to_date(now_datetime(), days=-REMINDER_DAYS)),
		"reminded_on": ("is", "not set"),
	}
	for name in frappe.get_all(RESPONSE, filters=waiting, pluck="name", order_by="name"):
		try:
			remind(name)
			store()
		except Exception:
			frappe.db.rollback()
			# Error Log keeps only where it happened (`sealed.empty_error_log`).
			frappe.log_error("Campit reminder of a reference")


def remind(name: str) -> None:
	"""Ask the referee of the reference *name* again, unless another run, the referee or the office was faster."""
	reference = frappe.get_doc(RESPONSE, name, for_update=True)
	if reference.status != REQUESTED or reference.reminded_on or is_globally_unsubscribed(reference.email):
		return
	if getdate(reference.requested_on) > getdate(add_days(nowdate(), -REMINDER_DAYS)):
		return
	application = frappe.get_doc(RESPONSE, reference.application)
	if application.stage in OPEN_STAGES:
		send_request(reference, application, reminded_on=nowdate())
