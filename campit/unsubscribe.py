# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The link at the end of a message, which stops the emails about one purpose (www/camp_unsubscribe).

Frappe signs the link, so nobody can make one for somebody else. Mail scanners open every link of an email, and
some mail apps load it before anyone looks. So opening it changes nothing, and only the button on the page does.
It writes a consent of Campit, never Frappe's Email Unsubscribe: that would stop the emails of every app.
"""

import hmac
from typing import NamedTuple
from urllib.parse import parse_qsl

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils.verified_command import get_signed_params

from campit.cmp_camp.consent import ABOUT_INVITATIONS, leave_out_refusals, people_to_invite, record
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	EMAIL,
	UNSUBSCRIBE_LINK,
	WITHDRAWN,
)
from campit.public_pages import CALLS_FROM_ONE_PLACE, HOUR


class Link(NamedTuple):
	email: str
	purpose: str
	description: str
	people: set[str]


def read_link(query: str) -> Link | None:
	"""What the *query* of an address asks for, or None when this site did not sign it or the purpose is gone.

	The people are the reader of the message and everyone else with their email address, who read along.
	"""
	params = query.partition("&_signature=")[0]
	if not hmac.compare_digest(get_signed_params(params).encode(), query.encode()):
		return None
	values = dict(parse_qsl(params))
	if not {"email", "person", "purpose"} <= set(values):
		return None
	description = frappe.db.get_value("Cmp Communication Purpose", {"name": values["purpose"]}, "description")
	if description is None:
		return None
	readers = {"name": values["person"], "primary_email": values["email"]}
	people = frappe.get_all("Cmp Person", or_filters=readers, pluck="name")
	return Link(values["email"], values["purpose"], description, set(people))


def get_allowed(link: Link) -> set[str]:
	"""Whose no is still to be written down: also of people who never said yes, and of those whom a later yes to the
	other purpose brings an invitation to the next season all the same.
	"""
	invited = people_to_invite(link.people) if link.purpose in ABOUT_INVITATIONS else set()
	return leave_out_refusals(link.people, EMAIL, link.purpose) | invited


# nosemgrep: guest-whitelisted-method (the link of an email, which is signed)
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=CALLS_FROM_ONE_PLACE, seconds=HOUR)
def unsubscribe(query: str) -> None:
	"""Stop the emails about the purpose of a signed link, whose *query* is what follows the ? in its address.

	A second call changes nothing.
	"""
	link = read_link(query)
	if not link:
		frappe.throw(
			_("This link has a mistake in it. Open it again from the email."), frappe.PermissionError
		)
	for person in get_allowed(link):
		record(person, EMAIL, link.purpose, WITHDRAWN, UNSUBSCRIBE_LINK)
