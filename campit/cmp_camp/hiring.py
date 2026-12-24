# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The stages of an application to serve at camp, and what a move from one to another does.

The board, the list, the form and the API all save the application. So its controller (cmp_form_response.py) asks
`check_stage` before the save and `follow_stage` after it. The newest application of a person decides about their
access. Being Hired gives no right over a child: for that somebody also needs a place in a camp week and the
staff checks.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import (
	add_to_date,
	comma_and,
	escape_html,
	get_link_to_form,
	get_url,
	now_datetime,
	nowdate,
)

from campit.accounts import get_address
from campit.cmp_camp import email_templates
from campit.cmp_camp.consent import is_globally_unsubscribed
from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import APPLICATION, REFERENCE
from campit.cmp_camp.household import get_forgotten_users
from campit.cmp_camp.pickup import RESTRICTION, get_active_restrictions, get_details, get_names, is_meant
from campit.cmp_camp.placeholders import get_person_values, render
from campit.cmp_camp.recipients import Recipient
from campit.cmp_camp.sending import send_email
from campit.cmp_camp.staff import get_staff_registrations
from campit.cmp_staff.clearance import CHECK
from campit.cmp_staff.doctype.cmp_background_check.cmp_background_check import NOT_CLEARED
from campit.public_pages import can_send_email
from campit.roles import STAFF_PROFILE, grant_camp_access, take_camp_access

RESPONSE = "Cmp Form Response"
APPLIED, INTERVIEW, OFFERED = "Applied", "Interview", "Offered"
HIRED, NOT_HIRED, WITHDRAWN = "Hired", "Not Hired", "Withdrawn"
# The camp has not decided yet.
OPEN_STAGES = (APPLIED, INTERVIEW, OFFERED)
# The status of a reference that the referee has not answered yet.
REQUESTED = "Requested"
STAFF_PAGE = "/camp/serve"
# So many minutes a card can lie on the wrong column before the person gets the email.
WELCOME_AFTER = 10
# Whoever reads the warnings about an applicant may read both.
WARNING_DOCTYPES = (RESTRICTION, CHECK)


def check_stage(application: Document, before: str | None) -> None:
	"""Refuse a move of *application* from the stage *before* that the camp must not make."""
	if not application.flags.set_by_code:
		frappe.only_for("Camp Manager")
	if not (before and application.stage and application.person):
		frappe.throw(_("Only an application that someone sent in the camp app has a stage."))

	# Each move of an application of this person waits here, so that the newest one is the newest.
	user = frappe.db.get_value("Cmp Person", application.person, "user", for_update=True)
	newest = get_newest(application.person)
	if newest.name != application.name and (before == WITHDRAWN or application.stage == HIRED):
		link = get_link_to_form(RESPONSE, newest.name)
		frappe.throw(_("This person has sent a newer application. Use that one: {0}.").format(link))
	if application.stage == HIRED and not user:
		person = get_link_to_form("Cmp Person", application.person, escape_html(application.full_name))
		frappe.throw(
			_("{0} has no account. Open the person, choose the account in Login, and try again.").format(
				person
			)
		)


def follow_stage(application: Document, before: str) -> None:
	"""Give the access of the staff to whoever is Hired, and take it from whoever is not any more."""
	user = frappe.db.get_value("Cmp Person", application.person, "user")
	if application.stage == HIRED:
		grant_camp_access(user, STAFF_PROFILE)
		send_welcome(application, user)
		point_to_warnings(application)
		return

	if before == HIRED:
		take_back_welcome(application.name)
	# Someone from last summer can have the access, too.
	is_over = before == HIRED or application.stage == NOT_HIRED
	if is_over and get_newest(application.person).stage != HIRED:
		end_access(application, user)


def follow_login(person: Document, before: str | None) -> None:
	"""Let the access of the staff go with the Login of *person*, which was the account *before*.

	Of someone who was never Hired the camp has not given it, so an account keeps what a System Manager gave it.
	"""
	hired = {"person": person.name, "kind": APPLICATION, "stage": HIRED}
	if before and frappe.db.exists(RESPONSE, hired):
		take_access(before, f"{person.full_name} ({get_address(before)})")
	settle_access(person)


def settle_access(person: Document) -> None:
	"""Give the access of the staff to the account of *person*, or take it, as the newest application says."""
	newest = get_newest(person.name)
	if not (person.user and newest):
		return
	if newest.stage == HIRED:
		grant_camp_access(person.user, STAFF_PROFILE)
	elif newest.stage == NOT_HIRED:
		take_access(person.user, person.full_name)


def follow_deletion(application: Document) -> None:
	"""Take the access of the staff from whoever was Hired with *application*, which is deleted now."""
	if application.stage != HIRED:
		return
	newest = get_newest(application.person)
	if not newest or newest.stage != HIRED:
		end_access(application, frappe.db.get_value("Cmp Person", application.person, "user"))


def forget_answers(request: Document, method: str | None = None) -> None:
	"""on_change of Frappe's request to delete personal data: blank what this person wrote in an application, and what
	the referees wrote about them. An open application counts as withdrawn, which ends the emails to the referees too.
	So does a request to this person to be a referee of someone else.

	Of whoever is Hired the camp keeps all of it, because it may have to show why it let them serve.
	"""
	if request.status != "Deleted":
		return
	# Frappe has put the name of the request in place of the address.
	asked = {"email": request.name, "kind": REFERENCE, "status": REQUESTED}
	frappe.db.set_value(RESPONSE, asked, {"key_hash": None, "requested_on": None}, update_modified=False)
	users = get_forgotten_users(request)
	filters = {"person.user": ("in", users), "kind": APPLICATION, "stage": ("!=", HIRED)}
	applications = frappe.get_all(RESPONSE, filters=filters, pluck="name")
	if not applications:
		return
	references = frappe.get_all(RESPONSE, filters={"application": ("in", applications)}, pluck="name")
	names = [*applications, *references]
	for doctype, about, values in (
		(RESPONSE, {"name": ("in", applications), "stage": ("in", OPEN_STAGES)}, {"stage": WITHDRAWN}),
		(RESPONSE, {"name": ("in", references)}, {"relationship": None}),
		("Cmp Answer", {"parenttype": RESPONSE, "parent": ("in", names)}, {"answer": None}),
	):
		frappe.db.set_value(doctype, about, values, update_modified=False)
	files = {"attached_to_doctype": RESPONSE, "attached_to_name": ("in", names)}
	for file in frappe.get_all("File", filters=files, pluck="name"):
		frappe.delete_doc("File", file, ignore_permissions=True, delete_permanently=True)


def get_newest(person: str, for_update: bool = True) -> frappe._dict | None:
	"""The newest application of *person*, of whatever season: its name and stage. It counts also when it is Withdrawn.

	A locking read, because a plain one answers from before the wait for the person. A GET must not lock.
	"""
	newest = frappe.db.get_values(
		RESPONSE,
		{"person": person, "kind": APPLICATION},
		["name", "stage"],
		order_by="creation desc, name desc",
		limit=1,
		for_update=for_update,
		as_dict=True,
	)
	return newest[0] if newest else None


def has_applied_or_serves(person: str, for_update: bool = True) -> bool:
	"""True when the camp has an application of *person*, or a place on the staff of a camp week that is not over. Also a
	cancelled one, because the office can take that back.

	Whoever changes something has locked the person, for whom `staff.add_staff` and `send_application` wait too. The
	first two reads are then locking ones, as in `get_newest`.
	"""
	if get_newest(person, for_update):
		return True
	places = {"attendee": person, "is_staff": 1}
	weeks = frappe.db.get_values("Cmp Registration", places, "event", for_update=for_update, pluck=True)
	return bool(frappe.db.exists("Cmp Session", {"name": ("in", weeks), "end_date": (">=", nowdate())}))


def take_access(user: str, name: str) -> None:
	"""Take the access of the staff from *user*, or tell the office, which knows them as *name*, why it stays."""
	if kept := take_camp_access(user, STAFF_PROFILE):
		frappe.msgprint(
			_(
				"{0} still has the role {1}, because another role profile gives it. Ask a System Manager to change the role profiles of this account."
			).format(frappe.bold(escape_html(name)), comma_and(sorted(kept), add_quotes=False)),
			title=_("The access is not taken away"),
			indicator="orange",
		)


def end_access(application: Document, user: str | None) -> None:
	"""Take the access of the staff from *user*, and tell the office what it has to do itself."""
	name = frappe.bold(escape_html(application.full_name))
	if user:
		take_access(user, application.full_name)
	if places := get_staff_registrations(
		{"attendee": application.person, "event.end_date": (">=", nowdate())}
	):
		links = [
			get_link_to_form("Cmp Registration", place.name, escape_html(place.session_title))
			for place in places
		]
		frappe.msgprint(
			_(
				"{0} is still on the staff of: {1}. If they do not serve there, cancel each registration."
			).format(name, ", ".join(links)),
			title=_("Still in a camp week"),
			indicator="orange",
		)


def send_welcome(application: Document, user: str) -> None:
	"""Tell someone who is Hired what comes next, but not at once: a card can land on the wrong column."""
	address = get_address(user)
	if not can_send_email() or is_globally_unsubscribed(address):
		frappe.msgprint(
			_("{0} gets no email, because this site cannot write to them. Please tell them yourself.").format(
				frappe.bold(escape_html(application.full_name))
			),
			indicator="orange",
		)
		return
	subject, message = email_templates.get_template(email_templates.STAFF_WELCOME)
	person = application.person
	link = get_url(STAFF_PAGE, allow_header_override=False)
	values = {**get_person_values([person])[person], "staff_link": link}
	send_email(
		Recipient(person, address),
		render(subject, values),
		render(message, values, is_html=True),
		[(RESPONSE, application.name)],
		template=email_templates.STAFF_WELCOME,
		send_after=add_to_date(now_datetime(), minutes=WELCOME_AFTER),
	)


def take_back_welcome(application: str) -> None:
	"""Delete the welcome that still waits, with its copy on the timeline."""
	waiting = {"reference_doctype": RESPONSE, "reference_name": application, "status": "Not Sent"}
	for email in frappe.db.get_values(
		"Email Queue", waiting, ["name", "communication"], for_update=True, as_dict=True
	):
		# Frappe lets only the Administrator delete one.
		frappe.db.delete("Email Queue Recipient", {"parent": email.name})
		frappe.db.delete("Email Queue", {"name": email.name})
		frappe.delete_doc(
			"Communication", email.communication, ignore_permissions=True, delete_permanently=True
		)


def get_referees(application: str) -> list[frappe._dict]:
	"""Whom the applicant named, and how far each one is. Never an answer."""
	filters = {"application": application, "kind": REFERENCE}
	fields = ["name", "full_name", "email", "relationship", "status", "requested_on", "reminded_on"]
	return frappe.get_all(RESPONSE, filters=filters, fields=fields, order_by="creation, name")


def can_read_warnings() -> bool:
	return all(frappe.has_permission(doctype, "read") for doctype in WARNING_DOCTYPES)


def point_to_warnings(application: Document) -> None:
	"""Tell whoever hires someone on the board, which shows no warning, to open the application."""
	if can_read_warnings() and any(get_warnings(application).values()):
		frappe.msgprint(
			_("There is a warning on the application of {0}. Open it and read the red lines.").format(
				get_link_to_form(RESPONSE, application.name, escape_html(application.full_name))
			),
			title=_("Look at this application"),
			indicator="red",
		)


def get_warnings(application: Document) -> dict[str, list]:
	"""What a Camp Manager has to know before they hire someone: the pickup restrictions that mean the applicant, and
	the people of this name, the applicant too, who have a Not Cleared check or were Not Hired. Someone can come back
	with a second account.

	The caller asks `can_read_warnings` first. Nobody else learns that there is a warning.
	"""
	names = get_names(get_details([application.person]).get(application.person), application.full_name)
	people = {}
	for doctype, filters in (
		(CHECK, {"status": NOT_CLEARED}),
		(RESPONSE, {"stage": NOT_HIRED, "name": ("!=", application.name)}),
	):
		for person in frappe.get_all(doctype, filters=filters, pluck="person", distinct=True):
			people.setdefault(person, []).append(doctype)
	return {
		"restrictions": [
			row.name for row in get_active_restrictions() if is_meant(row, application.person, names)
		],
		"people": [
			{
				"person": person.name,
				"full_name": person.full_name,
				"is_not_cleared": CHECK in people[person.name],
				"is_not_hired": RESPONSE in people[person.name],
			}
			for person in get_details(people).values()
			if names & get_names(person)
		],
	}
