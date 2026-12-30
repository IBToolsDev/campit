# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Sending an email in the look of the camp, and the emails about registrations, which have words of their own for
the staff.

Each person gets a copy of their own, which stays as a Communication on their timeline and on the timeline of
what it is about. It never goes to the owner of a record: that is the office user who typed it in.

The code that changes a registration queues `send_order` or `send_change`, which runs in the background once the
change is stored. So neither one ever undoes a registration, and it reads the registration as it is by then.
Nobody asks for consent before these emails: they answer what the family just did.
"""

import re
from email.utils import formataddr

import frappe
from frappe import _
from frappe.core.utils import html_to_plain_text
from frappe.email.doctype.email_account.email_account import EmailAccount
from frappe.utils import comma_and, escape_html, flt, format_datetime, get_url, now_datetime
from markupsafe import Markup

from campit.cmp_camp import email_templates
from campit.cmp_camp.consent import is_globally_unsubscribed
from campit.cmp_camp.household import get_account_household
from campit.cmp_camp.placeholders import get_person_values, render
from campit.cmp_camp.recipients import (
	Recipient,
	get_details,
	get_email_problems,
	get_readers,
	get_subject,
	leave_out_shared,
)
from campit.cmp_camp.seats import CANCELLED, CONFIRMED, PENDING, WAITLISTED
from campit.cmp_money.account import HOUSEHOLD, get_balance, get_share
from campit.cmp_money.amounts import format_money, round_money
from campit.office_notices import tell_of_waiting_registrations
from campit.payment_mode import is_online, is_paid
from campit.public_pages import APP
from campit.public_sessions import PICTURE_TYPES, get_dates, get_times
from campit.web_app import get_camp

# The kinds of `send_change` after which the family does not come. Another change in between has its own email.
ENDS = ("Cancelled", "Declined", "Paid Too Late")
LINK = re.compile(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL)
# An amount of money in an email, which `hide_amounts` takes out of the copy that the camp keeps.
AMOUNT = re.compile(r'(<span class="camp-money">)[^<]*(</span>)')


def send_order(order_key: str) -> None:
	"""Tell the guardians, or the staff member, what one order gave: the registrations with *order_key*.

	One that waits for its payment is left out. Once the payment is there, this runs again.
	"""
	rows = get_registrations(order_key=order_key)
	send_registrations([row for row in rows if not is_waiting_for_payment(row)])
	tell_of_waiting_registrations(order_key=order_key)


def send_change(registration: str, kind: str) -> None:
	"""Tell the guardians, or the staff member, that *registration* changed.

	*kind* is Promoted, Cancelled, Declined, Approved, Reinstated, Moved or Paid Too Late.
	"""
	rows = get_registrations(name=registration)
	if not rows or (rows[0].status == CANCELLED) != (kind in ENDS):
		return
	if kind == "Promoted":
		tell_of_waiting_registrations(name=registration)
	if kind == "Approved":
		send_registrations(rows)
	elif (
		kind == "Promoted"
		and not rows[0].is_staff
		and (rows[0].status == CONFIRMED or is_waiting_for_payment(rows[0]))
	):
		send_registrations(rows, email_templates.PROMOTED)
	else:
		send_registrations(rows, email_templates.CHANGED, kind)


def send_again(registration: str) -> list[str]:
	"""Send the confirmation of *registration* once more, with the others of its order. Returns the addresses.

	The caller checks the right.
	"""
	order_key, status = frappe.db.get_value("Cmp Registration", registration, ["order_key", "status"])
	if status == CANCELLED:
		frappe.throw(_("This registration is cancelled."))
	rows = get_registrations(**({"order_key": order_key} if order_key else {"name": registration}))
	addresses = send_registrations(rows)
	if not addresses:
		problems = get_email_problems([get_subject(row) for row in rows])
		frappe.throw(
			"<br>".join(escape_html(problem) for problem in problems), title=_("Nobody gets this email")
		)
	return addresses


def get_registrations(**filters: str) -> list[frappe._dict]:
	"""The registrations that *filters* find, the first camp week first. A cancelled one only when asked by name."""
	if "name" not in filters:
		filters["status"] = ("!=", CANCELLED)
	fields = [
		"name",
		"event",
		"attendee",
		"attendee_name",
		"person",
		"household",
		"selection",
		"is_staff",
		"status",
		"hold_expires_on",
		"sponsor_amount",
		"amount_due",
		"cancellation_fee",
		"amount_paid",
	]
	rows = frappe.get_all("Cmp Registration", filters=filters, fields=fields, order_by="attendee_name, name")
	fields = ["name", "title", "start_date", "end_date", "start_time", "end_time", "confirmation_text"]
	weeks = frappe.get_all(
		"Cmp Session",
		filters={"name": ("in", [row.event for row in rows])},
		fields=fields,
		order_by="start_date, title",
	)
	order = {week.name: (number, week) for number, week in enumerate(weeks)}
	for row in rows:
		row.week = order[row.event][1]
	return sorted(rows, key=lambda row: order[row.event][0])


def is_waiting_for_payment(row: frappe._dict) -> bool:
	return row.status == PENDING and bool(row.hold_expires_on)


def send_registrations(
	rows: list[frappe._dict], template: str | None = None, kind: str | None = None
) -> list[str]:
	"""Send one email about all of *rows* to each address that reads about them, and with a *kind* of `send_change`
	what changed. Returns the addresses.
	"""
	is_staff = all(row.is_staff for row in rows)
	if not template:
		is_waiting = {row.status for row in rows} == {WAITLISTED}
		template = email_templates.WAITLISTED if is_waiting else email_templates.CONFIRMED
		if is_staff:
			template = email_templates.STAFF_PLACED
	subject, message = email_templates.get_template(template)
	copies = get_copies(rows)
	names = get_person_values([recipient.person for recipient in copies])
	for recipient, about in copies.items():
		change = get_change(about[0], kind) if kind else ""
		if is_staff:
			change = get_staff_news(about, kind, recipient.person)
		values = {
			**names[recipient.person],
			"campers": comma_and(list(dict.fromkeys(row.attendee_name for row in about)), add_quotes=False),
			"camp_weeks": get_titles(about),
			"registrations": Markup(render_registrations(about, recipient.person)),
			"change": change,
		}
		send_email(
			recipient,
			render(subject, values),
			render(message, values, is_html=True),
			[("Cmp Registration", row.name) for row in about],
			template=template,
		)
	return [recipient.address for recipient in copies]


def get_copies(
	rows: list[frappe._dict], readers: dict[str, list[str]] | None = None
) -> dict[Recipient, list[frappe._dict]]:
	"""{recipient: the rows that they read about}. Two people with one address get one copy, about both.

	*readers* is {name of a row: who reads about it}, or else everyone of `get_readers` does.
	"""
	if readers is None:
		found = get_readers(get_subject(row) for row in rows)
		readers = {row.name: found[get_subject(row)] for row in rows}
	people = get_details(person for found in readers.values() for person in found)
	reached = leave_out_shared({get_subject(row): list(people) for row in rows}, people, "primary_email")
	recipients, copies = {}, {}
	for row in rows:
		for person in readers[row.name]:
			address = people[person].primary_email
			if person not in reached[get_subject(row)] or not address or is_globally_unsubscribed(address):
				continue
			recipient = recipients.setdefault(address.lower(), Recipient(person, address))
			about = copies.setdefault(recipient, [])
			if row not in about:
				about.append(row)
	return copies


def get_change(row: frappe._dict, kind: str) -> str:
	sentences = {
		"Cancelled": _("The registration of {0} for {1} is cancelled."),
		"Declined": _("We are sorry: the camp can't take {0} in {1}."),
		"Paid Too Late": _(
			"Your payment for {0} came, but {1} has no free place any more. The camp writes to you about your money."
		),
		"Moved": _("{0} is in another camp week now: {1}."),
		# Into a camp week where the camp approves each one.
		"Promoted": _("{0} is no longer on the waitlist for {1}. The camp looks at the registration now."),
		"Reinstated": _("{0} is registered for {1} again."),
		("Reinstated", WAITLISTED): _("{0} is on the waitlist for {1} again."),
		("Reinstated", PENDING): _("The camp looks at the registration of {0} for {1} again."),
	}
	# Who waits for a payment has the place. The email says until when.
	status = CONFIRMED if is_waiting_for_payment(row) else row.status
	sentence = sentences.get((kind, status)) or sentences[kind]
	return sentence.format(row.attendee_name, row.week.title)


def get_staff_news(rows: list[frappe._dict], kind: str | None, reader: str) -> str:
	"""What *reader* gets to know about the places of one staff member in the camp weeks of *rows*. Only they, or the
	guardian of a junior counselor, read it.
	"""
	name, weeks = rows[0].attendee_name, get_titles(rows)
	is_own = reader == rows[0].attendee
	if kind in ENDS:
		if is_own:
			return _("You are no longer on the staff of {0}.").format(weeks)
		return _("{0} is no longer on the staff of {1}.").format(name, weeks)
	if kind == "Moved":
		if is_own:
			return _("You are on the staff of another camp week now: {0}.").format(weeks)
		return _("{0} is on the staff of another camp week now: {1}.").format(name, weeks)
	if is_own:
		return _("You are on the staff of {0}.").format(weeks)
	return _("{0} is on the staff of {1}.").format(name, weeks)


def get_titles(rows: list[frappe._dict]) -> str:
	return comma_and(list(dict.fromkeys(row.week.title for row in rows)), add_quotes=False)


def render_registrations(rows: list[frappe._dict], reader: str) -> str:
	"""The camp weeks of *rows* with their campers, as HTML for *reader*. Never an answer, a note or a reason:
	those can be private.
	"""
	weeks = {}
	for row in rows:
		weeks.setdefault(row.event, []).append(row)
	# nosemgrep: frappe-ssti (a template of Campit)
	return frappe.render_template(
		"campit/templates/emails/camp_registrations.html",
		{
			"weeks": [describe_week(week) for week in weeks.values()],
			"money": get_money_notes(rows, reader),
			"link": get_url(APP, allow_header_override=False),
			"link_text": _("See your camp weeks")
			if all(row.is_staff for row in rows)
			else _("See your registrations"),
		},
	)


def get_money_notes(rows: list[frappe._dict], reader: str) -> list[Markup]:
	"""What the emails about *rows* say about money. Amounts are for who sees the account, and staff pay nothing."""
	rows = [row for row in rows if not row.is_staff]
	if not (rows and is_paid()):
		return []
	notes = []
	held = [row.hold_expires_on for row in rows if is_waiting_for_payment(row)]
	if held:
		sentence = Markup(_("Your place is held until {0}. Please pay before then."))
		notes.append(sentence.format(format_datetime(min(held))))

	household = get_account_household(reader)
	rows = [row for row in rows if household and row.household == household]
	if any(row.status == CANCELLED for row in rows):
		return get_notes_of_the_end(rows, household)
	paid = round_money(sum(flt(row.amount_paid) for row in rows))
	still = round_money(sum(max(get_share(row, HOUSEHOLD) - flt(row.amount_paid), 0) for row in rows))
	if paid:
		notes.append(Markup(_("Paid: {0}")).format(show_amount(paid)))
	if still:
		notes.append(Markup(_("Still to pay: {0}")).format(show_amount(still)))
		notes.append(get_how_to_pay())
	return notes


def get_notes_of_the_end(rows: list[frappe._dict], household: str) -> list[Markup]:
	"""What the camp keeps of the cancelled *rows*, and what is credit now, in the words of the camp app."""
	notes = []
	if kept := round_money(sum(flt(row.amount_paid) for row in rows)):
		notes.append(Markup(_("The camp keeps {0} of what you paid.")).format(show_amount(kept)))
	if credit := get_balance(HOUSEHOLD, household).credit:
		sentence = Markup(
			_(
				"You have a credit of {0}. It counts when you register again. To get it back, please call the camp."
			)
		)
		notes.append(sentence.format(show_amount(credit)))
	return notes


def get_how_to_pay() -> Markup:
	"""One sentence about how a family pays, which names a card only where the camp takes one."""
	if not is_online():
		return Markup.escape(_("You can pay at camp."))
	link = Markup('<a href="{}">{}</a>').format(get_url("/camp/account"), _("Your account"))
	return Markup(_("You can pay here: {0}")).format(link)


def show_amount(amount: float) -> Markup:
	"""*amount* for an email: the reader sees it, and the copy that the camp keeps does not."""
	return Markup('<span class="camp-money">{}</span>').format(format_money(amount))


def hide_amounts(message: str) -> str:
	"""*message* for the timeline, which Camp Health reads too: the money of a family is private."""
	return AMOUNT.sub(r"\1***\2", message)


def describe_week(rows: list[frappe._dict]) -> dict:
	week = rows[0].week
	# The times and the note of a camp week are for campers, and staff do not read either.
	statuses = {row.status for row in rows if not (row.is_staff or is_waiting_for_payment(row))}
	return {
		"title": week.title,
		"dates": get_dates(week.start_date, week.end_date),
		"times": get_times(week) if statuses else [],
		"campers": [
			{
				"name": row.attendee_name,
				"details": get_details_of(row),
				"status": "" if row.is_staff and row.status == CONFIRMED else _(row.status),
			}
			for row in rows
		],
		"notes": [
			note
			for note, is_shown in (
				(_("Pending: the camp looks at this first, and then writes to you."), PENDING in statuses),
				(_("Waitlisted: the camp writes to you when a place is free."), WAITLISTED in statuses),
				((week.confirmation_text or "").strip(), CONFIRMED in statuses),
			)
			if note and is_shown
		],
	}


def get_details_of(row: frappe._dict) -> list[str]:
	"""The selection and the extras of a registration, such as "Camper" and "Before care"."""
	extras = frappe.get_all(
		"Cmp Session Item",
		filters={"parent": row.name, "parenttype": "Cmp Registration"},
		fields=["item", "my_quantity"],
		order_by="idx",
	)
	return [
		*([row.selection] if row.selection else []),
		*(f"{extra.item} x {extra.my_quantity}" if extra.my_quantity > 1 else extra.item for extra in extras),
	]


def send_email(
	recipient: Recipient,
	subject: str,
	message: str,
	about: list[tuple[str, str]],
	template: str | None = None,
	is_private: bool = False,
	**options,
) -> str:
	"""Queue *message*, which is HTML, for *recipient*, and keep it on their timeline and on those of *about*.

	*about* holds (doctype, name) pairs, and *options* go to `frappe.sendmail`. With *is_private* only *about* keeps
	it: more people open the page of a person. Returns the Communication.
	"""
	own = dict(zip(("reference_doctype", "reference_name"), about[0], strict=True)) if is_private else {}
	copy = keep_copy(
		recipient,
		about,
		**own,
		communication_medium="Email",
		subject=subject,
		content=hide_amounts(message),
		recipients=recipient.address,
		email_template=template,
	)
	if not queue_email(recipient.address, subject, message, about[0], communication=copy, **options):
		frappe.throw(_("This site sends no email right now. Ask your system manager."))
	return copy


def queue_email(address: str, subject: str, message: str, about: tuple[str, str] | None = None, **options):
	"""Put *message* into the look of the camp and into Frappe's queue. Without *options* it has no unsubscribe link.

	Returns the Email Queue record, or None when Frappe sends nothing to *address*.
	"""
	doctype, name = about or (None, None)
	camp = get_camp()
	# Gmail and Outlook show no SVG, and Campit's own logo is one.
	logo = get_url(camp["logo"]) if camp["logo"].lower().endswith(PICTURE_TYPES) else None
	options = {
		"add_unsubscribe_link": 0,
		# The Communication keeps it.
		"redact_message_after_send": bool(options.get("communication")),
		**options,
	}
	return frappe.sendmail(
		recipients=[address],
		sender=get_sender(),
		subject=subject,
		template="camp_message",
		args={"camp": camp, "logo": logo, "message": message, "text": get_text(message)},
		wrapper="campit/templates/emails/camp_frame.html",
		add_css=False,
		reference_doctype=doctype,
		reference_name=name,
		**options,
	)


def send_now(queued) -> None:
	"""Send an email that Frappe queued in this request, so that a problem shows to the user who waits."""
	if queued:
		# Not sendmail's own `now`: that sends after this request, when an error no longer reaches the user.
		queued.send()
	# Frappe says nothing when the email of the site is paused, or when the user has unsubscribed.
	if not queued or frappe.db.get_value("Email Queue", queued.name, "status") != "Sent":
		frappe.throw(_("This site sends you no email right now. Ask your system manager."))


def get_text(message: str) -> str:
	"""The plain text of *message*, with the address of each link behind its words, unless these are the address."""

	def spell_out(link: re.Match) -> str:
		address, words = link[1], link[2]
		if address.startswith("/"):
			# Frappe adds the site only to the links of the HTML.
			address = get_url(address, allow_header_override=False)
		return words if words == address else f"{words} ({address})"

	return html_to_plain_text(LINK.sub(spell_out, message))


def get_sender() -> str:
	"""The camp's name, with the address of its own email account or else of the site's."""
	own = frappe.get_cached_doc("Cmp Settings").email_account
	address = own and frappe.get_cached_value("Email Account", own, "email_id")
	account = EmailAccount.find_outgoing(match_by_email=address, _raise_error=True)
	return formataddr((get_camp()["name"], account.email_id))


def keep_copy(recipient: Recipient, about: list[tuple[str, str]], **values) -> str:
	"""Keep what one person gets as a Communication on their timeline, linked to each record of *about*."""
	communication = frappe.get_doc(
		{
			"doctype": "Communication",
			"communication_type": "Communication",
			"sent_or_received": "Sent",
			"communication_date": now_datetime(),
			"sender": get_sender() if values["communication_medium"] == "Email" else None,
			"reference_doctype": "Cmp Person",
			"reference_name": recipient.person,
			**values,
		}
	)
	for doctype, name in about:
		communication.add_link(doctype, name)
	# Frappe would add the signature of the user.
	communication.flags.skip_add_signature = True
	communication.insert(ignore_permissions=True)
	# Frappe links the Contact of the same address too, and through it the records of another app, whose users
	# may not read about campers.
	others = {
		"parent": communication.name,
		"link_doctype": ("not in", list({doctype for doctype, _name in about})),
	}
	frappe.db.delete("Communication Link", others)
	return communication.name
