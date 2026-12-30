# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Message tab of the staff app (/camp/staff/message): an urgent message to the families of everyone at camp, and a
message to the staff of a camp week. For a Camp Manager.

A Cmp Message has one channel, so an urgent message is two of them with one text, an email and a text, each with a job
of its own (`delivery.queue`). `recipients.get_readers` decides who reads it, so somebody whom a pickup restriction
keeps from a child gets nothing about the child, and stands in no answer of this file.
"""

import re
from typing import NamedTuple

import frappe
from frappe import _
from frappe.core.utils import html_to_plain_text
from frappe.model.document import Document
from frappe.utils import add_to_date, escape_html, get_fullname, now_datetime

from campit.cmp_camp import delivery
from campit.cmp_camp.audiences import AT_CAMP, STAFF, get_at_camp
from campit.cmp_camp.delivery import EMAIL_CHANNEL, SENDING, SENT, TEXT_CHANNEL
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import (
	CAMP_SAFETY,
	CAMP_UPDATES,
)
from campit.cmp_camp.doctype.cmp_message.cmp_message import get_names, get_reason
from campit.cmp_camp.on_site import get_on_site
from campit.cmp_camp.recipients import (
	FAILED,
	SHARED,
	Subject,
	get_details,
	get_key,
	get_readers,
	leave_out_shared,
)
from campit.cmp_staff.duty import DIRECTOR, check_duty
from campit.orders import check_key, insert_once, retry_when_busy
from campit.public_pages import get_contact
from campit.sealed import sealed_request
from campit.web_app import get_camp

MESSAGE = "Cmp Message"
CHANNELS = (EMAIL_CHANNEL, TEXT_CHANNEL)
# How the `send_key` of the text ends. The email has the key of the browser itself.
OF_THE_TEXT = "-text"
# For so many hours the tab leads to the result of an urgent message.
SHOWN_FOR = 24
# What became of the message for a family: nobody got it, an adult of it got nothing, or everyone in one way or in both.
NOBODY, NOT_EVERYONE = "nobody", "not_everyone"
BY_EMAIL, BY_TEXT, BY_BOTH = "email", "text", "both"


class Way(NamedTuple):
	"""Whom an email or a text reaches, or will reach while it is on its way, and {person: why it misses them}."""

	reached: set[str]
	missed: dict[str, str]
	# How many copies there are, how many of them have not left yet, and how many people still wait for one.
	copies: int
	unsent: int
	waiting: int


# When the camp has set up no email account or no text service, or nobody agreed to texts.
NO_WAY = Way(set(), {}, 0, 0, 0)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_reach() -> dict:
	"""Whom an urgent message reaches now: `describe`, with what keeps emails or texts from going out, and the subject
	and the message to begin with.
	"""
	check_duty(DIRECTOR)
	problems = {channel: delivery.get_sending_problem(channel) for channel in CHANNELS}
	ways = {
		channel: NO_WAY if problem else get_way(make_urgent(channel)) for channel, problem in problems.items()
	}
	return {
		**describe(get_at_camp(), ways),
		"problems": [problem for problem in problems.values() if problem],
		"subject": _("Urgent message from {0}").format(get_camp()["name"]),
		"message": "\n".join(get_first_words()),
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def send_urgent(subject: str, message: str, send_key: str) -> str:
	"""Email and text the families of everyone at camp, now. Returns the name of the message for `get_result`. The same
	*send_key* sends once.
	"""
	check_duty(DIRECTOR)
	check_key(send_key)
	if sent := find_sent(send_key):
		return sent
	message = message.strip()
	if get_first_words()[0].strip() in [line.strip() for line in message.splitlines()]:
		frappe.throw(_("Write what has happened."))

	stored = []
	for channel, key in ((EMAIL_CHANNEL, send_key), (TEXT_CHANNEL, send_key + OF_THE_TEXT)):
		urgent = make_urgent(channel, **get_words(channel, subject, message))
		if delivery.get_sending_problem(channel) or not urgent.get_reach().waiting:
			continue
		if not store(urgent, key):
			return find_sent(send_key, for_update=True)
		stored.append(urgent.name)
	if not stored:
		frappe.throw(_("No email and no text reaches a family now. Please call them."))
	return stored[0]


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_sent() -> list[dict]:
	"""The urgent messages of the last hours, the newest first: {message, subject, sent_at, sent_by}."""
	check_duty(DIRECTOR)
	recent = {"is_urgent": 1, "creation": (">", add_to_date(now_datetime(), hours=-SHOWN_FOR))}
	fields = ["name", "subject", "creation", "owner", "send_key"]
	# The email of each pair was made first.
	pairs = {}
	for row in frappe.get_all(MESSAGE, filters=recent, fields=fields, order_by="creation, name"):
		pairs.setdefault(row.send_key.removesuffix(OF_THE_TEXT), row)
	return [
		{
			"message": row.name,
			"subject": row.subject,
			"sent_at": row.creation,
			"sent_by": get_fullname(row.owner),
		}
		for row in reversed(pairs.values())
	]


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_result(message: str) -> dict:
	"""What became of the urgent message *message*, of its email and its text: `describe` for those who were at camp
	then and still are, and {subject, message, sent_at, sent_by, is_on_its_way, gone, all, can_send_again}. Of `all`
	emails and texts, `gone` have left.
	"""
	check_duty(DIRECTOR)
	messages = get_pair(message)
	ways = {channel: get_way(messages[channel]) if channel in messages else NO_WAY for channel in CHANNELS}
	first = next(iter(messages.values()))
	copies, unsent = (sum(getattr(way, count) for way in ways.values()) for count in ("copies", "unsent"))
	waiting = sum(way.waiting for way in ways.values())
	is_sending = any(one.status == SENDING for one in messages.values())
	return {
		**describe(first.get_subjects(), ways),
		"subject": first.subject,
		"message": first.text_message if first.is_text else html_to_plain_text(first.message),
		"sent_at": first.creation,
		"sent_by": get_fullname(first.owner),
		"is_on_its_way": is_sending or unsent > 0,
		"gone": copies - unsent,
		"all": copies + waiting,
		"can_send_again": waiting > 0 and not is_sending,
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def send_again(message: str) -> None:
	"""Go on with an urgent message that stopped, for example when the text service was down. Whoever has a copy gets
	no second one.
	"""
	check_duty(DIRECTOR)
	for urgent in get_pair(message).values():
		if urgent.status == SENT and urgent.get_reach().waiting:
			urgent.send()


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_staff_reach(session: str | None = None) -> dict:
	"""{session, staff, ways: {channel: {count, problem, missed: [{name, reason}]}}} of the staff of the camp week
	*session*, or of the first one that runs now and has staff.
	"""
	session = session or get_first_staffed()
	check_week(session)
	ways = {}
	for channel in CHANNELS:
		message = make_staff_message(channel, session)
		reach = message.get_reach()
		ways[channel] = {
			"count": len(reach.waiting),
			"problem": delivery.get_sending_problem(channel),
			"missed": [
				{"name": who["label"], "reason": get_reason(reason, message)}
				for reason, people in reach.left_out.items()
				for who in get_names(people)
			],
		}
	return {"session": session, "staff": len(message.get_subjects()), "ways": ways}


def get_first_staffed() -> str:
	names = [week.name for week in check_duty(DIRECTOR)]
	return next((name for name in names if make_staff_message(EMAIL_CHANNEL, name).get_subjects()), names[0])


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def message_staff(session: str, subject: str, message: str, channel: str, send_key: str) -> str:
	"""Write to the staff of the camp week *session* by *channel*, Email or Text Message. Returns the name of the
	message. The same *send_key* sends once.
	"""
	check_week(session)
	if channel not in CHANNELS:
		frappe.throw(_("Choose Email or Text Message."))
	check_key(send_key)
	if problem := delivery.get_sending_problem(channel):
		frappe.throw(problem)
	words = get_words(channel, subject, message.strip())
	staff_message = make_staff_message(channel, session, **words)
	if not staff_message.get_reach().waiting:
		frappe.throw(_("Nobody gets this message."))
	if store(staff_message, send_key):
		return staff_message.name
	return frappe.db.get_value(MESSAGE, {"send_key": send_key}, "name", for_update=True)


def check_week(session: str) -> None:
	if session not in [week.name for week in check_duty(DIRECTOR)]:
		frappe.throw(_("This camp week is not running now."), frappe.PermissionError)


def get_first_words() -> tuple[str, ...]:
	"""The lines that the message begins with: what a parent asks first, and where to call."""
	phone = get_contact()["phone"]
	where = (_("Where to call: {0}").format(phone),) if phone else ()
	return _("What has happened:") + " ", *where


def get_words(channel: str, subject: str, message: str) -> dict[str, str]:
	"""The fields of a Cmp Message for what somebody typed, which is text and no HTML."""
	if not message or (channel == EMAIL_CHANNEL and not subject.strip()):
		frappe.throw(_("Write a subject and a message."))
	if channel == TEXT_CHANNEL:
		# A text shows only a number.
		return {"text_message": "{{ camp_name }}: " + message}
	paragraphs = re.split(r"\n\s*\n", message)
	html = "".join(f"<p>{escape_html(part)}</p>".replace("\n", "<br>") for part in paragraphs)
	return {"subject": subject.strip(), "message": html}


def make_urgent(channel: str, **words) -> Document:
	return make_message(channel, purpose=CAMP_SAFETY, send_to=AT_CAMP, is_urgent=1, **words)


def make_staff_message(channel: str, session: str, **words) -> Document:
	return make_message(channel, purpose=CAMP_UPDATES, send_to=STAFF, event=session, **words)


def make_message(channel: str, **values) -> Document:
	"""A Cmp Message that is on its way once `store` has kept it."""
	return frappe.get_doc({"doctype": MESSAGE, "channel": channel, "status": SENDING, **values})


def store(message: Document, send_key: str) -> bool:
	"""Keep *message* and send it after this request. False when one with *send_key* was there already."""
	message.flags.set_by_code = True
	if not insert_once(message, send_key):
		return False
	delivery.queue(message.name, bool(message.is_urgent))
	return True


def find_sent(send_key: str, for_update: bool = False) -> str | None:
	"""The urgent message with *send_key*: the email, or the text when there was no email."""
	keys = {"send_key": ("in", (send_key, send_key + OF_THE_TEXT)), "is_urgent": 1}
	return frappe.db.get_value(MESSAGE, keys, "name", order_by="creation asc", for_update=for_update)


def get_pair(message: str) -> dict[str, Document]:
	"""{channel: the message} of the urgent message *message* and the one that left with it, the email first."""
	key = frappe.db.get_value(MESSAGE, {"name": message, "is_urgent": 1}, "send_key")
	if not key:
		frappe.throw(_("We can't find this message."), frappe.PermissionError)
	key = key.removesuffix(OF_THE_TEXT)
	pair = {"send_key": ("in", (key, key + OF_THE_TEXT)), "is_urgent": 1}
	names = frappe.get_all(MESSAGE, filters=pair, order_by="creation, name", pluck="name")
	return {one.channel: one for one in (frappe.get_doc(MESSAGE, name) for name in names)}


def get_way(message: Document) -> Way:
	reach, unsent = message.get_reach(), get_unsent(message)
	reached = {*reach.got_it, *reach.left_out.get(SHARED, ())}
	missed = {
		person: get_reason(reason, message)
		for reason, people in reach.left_out.items()
		for person in people
		if reason != SHARED and isinstance(person, str)
		# Nearly nobody agreed to texts, and the missing number shows by itself.
		if not message.is_text or reason == FAILED
	}
	waiting = {recipient.person for recipient in reach.waiting}
	if message.status == SENDING:
		reached |= waiting
	else:
		# Frappe tries again later, and nobody knows whether that works.
		addresses = get_details(reached)
		late = {person for person in reached if get_key(addresses[person].primary_email) in unsent}
		reached -= late
		words = _("The text has not gone out yet") if message.is_text else _("The email has not gone out yet")
		missed.update(dict.fromkeys(late | waiting, words))
	return Way(reached, missed, len(message.get_copies()), len(unsent), len(waiting))


def get_unsent(message: Document) -> set[str]:
	"""The addresses of the emails of *message* that wait in Frappe's queue."""
	copies = {row.name: row.recipients for row in message.get_copy_rows() if not message.is_text}
	waiting = {
		"communication": ("in", list(copies)),
		"status": ("in", ("Not Sent", "Sending", "Partially Sent")),
	}
	found = frappe.get_all("Email Queue", filters=waiting, pluck="communication") if copies else []
	return {get_key(copies[name]) for name in found}


def describe(subjects: list[Subject], ways: dict[str, Way]) -> dict:
	"""How many families a message about *subjects* reaches: {families, email, text, both, nobody}, and `to_call`: each
	one that did not get it both ways, as `describe_family` gives it, first those with a camper for whom nobody got it.
	"""
	readers = get_readers(subjects)
	adults = describe_adults(readers, ways)
	families = [describe_family(family, readers, adults, ways) for family in get_families(subjects)]
	order = (NOBODY, NOT_EVERYONE, BY_EMAIL, BY_TEXT)
	return {
		"families": len(families),
		"email": sum(family["email"] for family in families),
		"text": sum(family["text"] for family in families),
		"both": sum(family["email"] and family["text"] for family in families),
		"nobody": sum(family["reached_by"] == NOBODY for family in families),
		"to_call": [family for kind in order for family in families if family["reached_by"] == kind],
	}


def get_families(subjects: list[Subject]) -> list[list[dict]]:
	"""The campers of each family that has one of *subjects* at camp: {subject, name, cabin}. A family is the household
	that registered them, or an adult camper alone.
	"""
	subjects = {subject.person: subject for subject in subjects}
	here = [row.registration for row in get_on_site() if row.person in subjects]
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"name": ("in", here)},
		fields=["attendee", "attendee_name", "household", "cabin"],
		order_by="attendee_name, name",
	)
	families = {}
	for row in rows:
		camper = {"subject": subjects[row.attendee], "name": row.attendee_name, "cabin": row.cabin}
		families.setdefault(row.household or row.attendee, []).append(camper)
	return list(families.values())


def describe_adults(readers: dict[Subject, list[str]], ways: dict[str, Way]) -> dict[str, dict]:
	"""{person: {name, phone, reasons, is_reached}} of everyone who reads. The phone is missing when somebody has the
	same one whom a pickup restriction keeps from the child.
	"""
	people = get_details(person for found in readers.values() for person in found)
	own = leave_out_shared(readers, people, "primary_phone")
	shared = {person for subject, found in readers.items() for person in found if person not in own[subject]}
	return {
		person: {
			"name": row.full_name,
			"phone": None if person in shared else row.primary_phone,
			"reasons": [way.missed[person] for way in ways.values() if person in way.missed],
			"is_reached": any(person in way.reached for way in ways.values()),
		}
		for person, row in people.items()
	}


def describe_family(
	family: list[dict], readers: dict[Subject, list[str]], adults: dict[str, dict], ways: dict[str, Way]
) -> dict:
	"""{email, text, reached_by, campers: [{name, cabin}], adults} of *family*. When nobody got it for some of the
	campers, only those campers with their adults.
	"""
	by_email, by_text = (
		[camper for camper in family if not ways[channel].reached.isdisjoint(readers[camper["subject"]])]
		for channel in CHANNELS
	)
	lost = [camper for camper in family if camper not in by_email and camper not in by_text]
	about = lost or family
	own = [adults[person] for person in dict.fromkeys(one for c in about for one in readers[c["subject"]])]
	if lost:
		reached_by = NOBODY
	elif not all(adult["is_reached"] for adult in own):
		reached_by = NOT_EVERYONE
	elif by_email and by_text:
		reached_by = BY_BOTH
	else:
		reached_by = BY_EMAIL if by_email else BY_TEXT
	return {
		"email": bool(by_email),
		"text": bool(by_text),
		"reached_by": reached_by,
		"campers": [{"name": camper["name"], "cabin": camper["cabin"]} for camper in about],
		"adults": own,
	}
