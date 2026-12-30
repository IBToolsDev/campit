# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whether the camp may write to a person on a channel, for a purpose.

Cmp Communication Consent keeps each yes and each no, and the last one counts. Someone who never said anything
gets emails, calls and letters about their camp weeks and about safety. All else needs a yes first: texts, as
the law asks, and offers. An email about safety always goes out. The one offer that needs no yes is the email that
invites a family to the season after the one in which they were at camp (`people_to_invite`).

A confirmation of what the person just did is no such message, so nobody asks here before it.
"""

import re
from collections.abc import Iterable

import frappe
from frappe import _
from frappe.utils import cstr

from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	CAMP_APP,
	EMAIL,
	GIVEN,
	PUSH,
	SMS,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import (
	CAMP_PROMOTIONS,
	CAMP_SAFETY,
	CAMP_UPDATES,
)
from campit.web_app import get_camp

# What a person who registers someone expects to hear from the camp.
EXPECTED = (CAMP_UPDATES, CAMP_SAFETY)
# A no to one of them is a no to the invitation to the next season.
ABOUT_INVITATIONS = (CAMP_UPDATES, CAMP_PROMOTIONS)


def allowed(person: str, channel: str, purpose: str) -> bool:
	"""True when the camp may write to *person* on *channel* for *purpose*."""
	return person in allowed_people([person], channel, purpose)


def allowed_people(people: Iterable[str], channel: str, purpose: str) -> set[str]:
	"""Those of *people* to whom the camp may write on *channel* for *purpose*. Two queries at most."""
	people = set(people)
	if not people or is_always_allowed(channel, purpose):
		return people

	answers = get_last_answers(people, channel, purpose)
	if channel == SMS:
		phones = dict(
			frappe.get_all(
				"Cmp Person",
				filters={"name": ("in", list(answers))},
				fields=["name", "primary_phone"],
				as_list=True,
			)
		)
		# A yes is for one number: the old one may be somebody else's now.
		return {
			person
			for person, answer in answers.items()
			if answer.status == GIVEN and is_same_number(answer.phone, phones[person])
		}
	yes = {person for person, answer in answers.items() if answer.status == GIVEN}
	return yes if channel == PUSH or purpose not in EXPECTED else yes | (people - set(answers))


def people_to_invite(people: Iterable[str]) -> set[str]:
	"""Those of *people*, who were at camp last season or read about someone who was, whom the camp may invite to the next
	one by email. That needs no yes, only no no.

	Of somebody's own last answers to Camp Updates, which had the thank-you of last season, and to Camp Promotions, the
	newer one counts, but only a yes to Camp Promotions undoes a no to them. A no closes the address for everyone who
	reads there, and a later yes opens it for who said it.
	"""
	people = set(people)
	has_address = ["primary_email", "is", "set"]
	filters = [["name", "in", list(people)], has_address]
	addresses = frappe.get_all("Cmp Person", filters=filters, pluck="primary_email")
	filters, fields = [["primary_email", "in", addresses], has_address], ["name", "primary_email"]
	readers = {}
	mailboxes = {person: {person} for person in people}
	for person, address in frappe.get_all("Cmp Person", filters=filters, fields=fields, as_list=True):
		mailboxes[person] = readers.setdefault(address.lower(), set())
		mailboxes[person].add(person)

	last = get_last_answers(set(mailboxes), EMAIL, CAMP_PROMOTIONS)
	for person, answer in get_last_answers(set(mailboxes), EMAIL, CAMP_UPDATES).items():
		offers = last.get(person)
		if not offers or (offers.status != WITHDRAWN and get_moment(answer) > get_moment(offers)):
			last[person] = answer

	invited = set(mailboxes)
	for person in sorted(last, key=lambda person: get_moment(last[person])):
		if last[person].status == WITHDRAWN:
			invited -= mailboxes[person]
		else:
			invited.add(person)
	return people & invited


def get_moment(answer: frappe._dict) -> tuple:
	return answer.recorded_on, answer.creation, answer.name


def leave_out_refusals(people: Iterable[str], channel: str, purpose: str) -> set[str]:
	"""Those of *people* who have not said no to *purpose* on *channel*, also those who never said anything."""
	people = set(people)
	answers = get_last_answers(people, channel, purpose)
	return {person for person in people if person not in answers or answers[person].status != WITHDRAWN}


def is_always_allowed(channel: str, purpose: str) -> bool:
	return channel == EMAIL and purpose == CAMP_SAFETY


def get_last_answers(people: set[str], channel: str, purpose: str) -> dict[str, frappe._dict]:
	"""{person: the consent that counts} of those of *people* who said something about *purpose* or about
	every purpose. A yes to every purpose does not undo a no to this one.
	"""
	rows = frappe.get_all(
		"Cmp Communication Consent",
		filters={"person": ("in", list(people)), "channel": channel},
		fields=["name", "creation", "person", "purpose", "status", "phone", "recorded_on"],
		order_by="recorded_on, creation, name",
	)
	last = {}
	for row in rows:
		before = last.get(row.person)
		is_kept_no = before and before.purpose and before.status == WITHDRAWN
		if row.purpose == purpose or not (row.purpose or is_kept_no):
			last[row.person] = row
	return last


def is_globally_unsubscribed(email: str | None) -> bool:
	return bool(email) and bool(get_globally_unsubscribed([email]))


def get_globally_unsubscribed(emails: Iterable[str]) -> set[str]:
	"""Those of *emails*, in lower case, to which Frappe sends no email at all, whatever they said to the camp."""
	filters = {"email": ("in", list(emails)), "global_unsubscribe": 1}
	return {email.lower() for email in frappe.get_all("Email Unsubscribe", filters=filters, pluck="email")}


def is_same_number(one: str | None, other: str | None) -> bool:
	"""True for the same digits, in whatever way they are written."""
	digits = [re.sub(r"\D", "", cstr(number)) for number in (one, other)]
	return bool(digits[0]) and digits[0] == digits[1]


def record(
	person: str, channel: str, purpose: str | None, status: str, method: str, notes: str | None = None
) -> None:
	"""Keep the answer that *person* gave now. The caller checks that it is theirs."""
	frappe.get_doc(
		{
			"doctype": "Cmp Communication Consent",
			"person": person,
			"channel": channel,
			"purpose": purpose,
			"status": status,
			"method": method,
			"notes": notes,
		}
	).insert(ignore_permissions=True)


def allow_texts(person: str, is_allowed: bool = True) -> None:
	"""Keep the answer of *person* to "Text me about camp", which is about news and safety. A yes keeps the words
	that they read, as its proof.
	"""
	status, notes = (GIVEN, get_text_terms()) if is_allowed else (WITHDRAWN, None)
	for purpose in EXPECTED:
		record(person, SMS, purpose, status, CAMP_APP, notes)


def get_text_terms() -> str:
	"""What a person reads before they say yes to texts: who sends them, about what, what they cost and how to
	stop them, as the law and the phone companies ask.
	"""
	return _(
		"With this on, {0} may text you about your camp weeks and in an emergency. How many texts you get depends on what happens at camp. Message and data rates may apply. You can register without this. To stop, turn it off under Family in the camp app, or tell the camp."
	).format(get_camp()["name"])
