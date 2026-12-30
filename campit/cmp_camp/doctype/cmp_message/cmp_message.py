# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""An email or a text to the families of a camp week, a cabin, a group, a household or a season, or of everyone at
camp.

Only code sets the status, the time and the count, and only campit/urgent.py makes an urgent message. Once the office
has pressed Send, nobody changes the message: some already read it. It can still go to people who came to its audience
later (campit/cmp_camp/delivery.py).
"""

import re
import textwrap
from datetime import date
from html import unescape

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, format_date, get_datetime, getdate, now_datetime, strip_html

from campit.cmp_camp import delivery, recipients
from campit.cmp_camp.audiences import (
	AT_CAMP,
	AUDIENCE_FIELDS,
	MAY_BE_EVERY,
	RETURNING,
	SEASON,
	THANKS_KEY,
	UNPAID,
	can_register,
	get_at_camp,
	get_everyone,
	get_owing,
	get_returning,
	get_subjects,
	get_thank_yous,
	get_thanked_day,
)
from campit.cmp_camp.delivery import DRAFT, SCHEDULED, SENDING, SENT, TEXT_CHANNEL
from campit.cmp_camp.derived import ADULT, get_season
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import EMAIL, SMS
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import CAMP_PROMOTIONS
from campit.cmp_camp.household import OTHER_ADULT
from campit.cmp_camp.placeholders import check_placeholders
from campit.cmp_camp.recipients import Copy, Reach, Subject
from campit.cmp_camp.seasons import get_coming_season, get_day_inside, get_name, get_starts, has_week_to_come
from campit.cmp_camp.sending import show_amount
from campit.payment_mode import require_paid

PROTECTED_FIELDS = ("status", "sent_on", "recipients", "send_key", "is_urgent")
# What Household Members means. Nobody writes to a child.
READING_ROLES = {"Adults": [ADULT], "Adults and Other Adults": [ADULT, OTHER_ADULT]}
TITLE_LENGTH = 60
# Why a camper of last season is not invited, beside the reasons of recipients.py.
NO_WEEK_FITS = "no camp week fits"
# How many names the form shows for each reason.
MOST_NAMES = 20
# The address and the name of the file of a picture in the text.
PRIVATE_PICTURE = re.compile(r'<img[^>]*src="(/private/files/[^"?]+)\?fid=(\w+)"')


class CmpMessage(Document):
	def validate(self):
		if not self.flags.set_by_code:
			self.refuse_after_sending()
		self.set_season()
		self.check_audience()
		if self.is_text:
			self.subject = textwrap.shorten(self.text_message or "", TITLE_LENGTH, placeholder="...")
		for field in self.content_fields:
			check_placeholders(
				self.get(field), self.meta.get_translated_label(field), self.extra_placeholders
			)

	def refuse_after_sending(self):
		"""Keep the fields that only code sets, and every field once the message is on its way."""
		before = self.get_doc_before_save()
		if before and before.status == SCHEDULED:
			frappe.throw(_("This message is waiting for its time. First choose Back to Draft."))
		if before and before.status != DRAFT:
			frappe.throw(_("This message was sent, so nobody can change it. You can duplicate it."))
		for field in PROTECTED_FIELDS:
			self.set(field, before.get(field) if before else self.meta.get_field(field).default)

	def set_season(self):
		"""Keep the season that the audience means, whatever day it is when the message goes out: this one for Everyone This
		Season, and for Returning Families the coming one. `season_start` is a day in it. What the browser sends does not
		count.
		"""
		before = self.get_doc_before_save()
		if before:
			self.season_start = before.season_start if before.send_to == self.send_to else None
		elif not self.flags.set_by_code:
			self.season_start = None

		if self.send_to == SEASON and not self.season_start:
			self.season_start = get_day_inside(getdate())
		if self.send_to == RETURNING:
			# A draft that is older than the first camp week of its season asks again.
			if not self.season_start or (self.status == DRAFT and not get_name(getdate(self.season_start))):
				self.season_start = get_day_inside(get_coming_season())
			self.purpose = CAMP_PROMOTIONS

	def check_audience(self):
		own_fields = AUDIENCE_FIELDS.get(self.send_to, ())
		for field in {field for fields in AUDIENCE_FIELDS.values() for field in fields}.difference(
			own_fields
		):
			self.set(field, None)
		if self.send_to == UNPAID:
			# Not for a job: it would stop at this message and leave the others unsent.
			if not self.flags.set_by_code:
				require_paid()
		if self.send_to in (UNPAID, AT_CAMP):
			# Only an Adult of a household hears what it owes, and On Site means no household but each home of a child.
			self.include_household = 0
		for field in own_fields if self.send_to not in MAY_BE_EVERY else ():
			if not self.get(field):
				frappe.throw(_("Choose the {0} to send to.").format(self.meta.get_translated_label(field)))
		if not self.include_household:
			self.household_roles = None

	@property
	def is_text(self) -> bool:
		return self.channel == TEXT_CHANNEL

	@property
	def content_fields(self) -> tuple[str, ...]:
		return ("text_message",) if self.is_text else ("subject", "message")

	@property
	def extra_placeholders(self) -> tuple[str, ...]:
		"""{{ amount }} is what the reader's household still has to pay. A text has none: its copy is kept whole."""
		return ("amount",) if self.send_to == UNPAID and not self.is_text else ()

	def get_values(self) -> dict[str, dict]:
		"""{person: the placeholders that this message has besides the names}."""
		if not self.extra_placeholders:
			return {}
		owed = {}
		for _household, person, balance in get_owing(self.household):
			owed[person] = owed.get(person, 0) + balance
		return {person: {"amount": show_amount(amount)} for person, amount in owed.items()}

	def get_subjects(self) -> list[Subject]:
		"""Whom it means now. An urgent one is about what happened, so it never means who came to camp afterwards."""
		if self.is_urgent:
			return get_at_camp(before=self.creation and get_datetime(self.creation))
		if days := self.get_thanked_days():
			return get_everyone(days)
		return get_subjects(
			self.send_to, *(self.get(field) for field in AUDIENCE_FIELDS.get(self.send_to, ()))
		)

	def get_thanked_days(self) -> tuple[date, date] | None:
		"""For a thank-you of Season Close, between which days its camp weeks began: up to the last one that it means, and
		after those of the one before it that went out. Such as after a retreat in October, and after the summer camp.
		"""
		if self.send_to != SEASON or not (self.send_key or "").startswith(THANKS_KEY):
			return None
		season = getdate(self.season_start)
		before = [
			add_days(get_thanked_day(other.send_key), 1)
			for other in get_thank_yous(season)
			if other.sent_on and other.send_key < self.send_key
		]
		return max(before, default=get_season(season)[0]), get_thanked_day(self.send_key)

	def get_reach(self) -> Reach:
		"""Who gets it now, who has it, and who is left out."""
		misfits = []
		if self.send_to == RETURNING:
			subjects, misfits = get_returning(getdate(self.season_start))
		else:
			subjects = self.get_subjects()
		reach = recipients.get_reach(
			subjects,
			SMS if self.is_text else EMAIL,
			self.purpose,
			READING_ROLES.get(self.household_roles),
			self.get_copies(),
			is_invitation=self.send_to == RETURNING,
		)
		if misfits:
			reach.left_out[NO_WEEK_FITS] = misfits
		return reach

	@property
	def audience_name(self) -> str | None:
		"""Send To with the season that it means: "Everyone This Season (2026)". None for the other audiences."""
		if not self.season_start or self.send_to not in (SEASON, RETURNING):
			return None
		season = getdate(self.season_start)
		name, days = get_name(season), self.get_thanked_days()
		if days and not all(days[0] <= start <= days[1] for start in get_starts(season)):
			first, last = (format_date(day) for day in days)
			return _("Everyone This Season ({0}), camp weeks that began from {1} to {2}").format(
				name, first, last
			)
		if not name and self.send_to == SEASON:
			return _(SEASON)
		return _("{0} ({1})").format(_(self.send_to), name or _("next season"))

	def get_season_problem(self) -> str | None:
		"""Why an invitation is early: families can't register yet."""
		if self.send_to != RETURNING or self.status == SENT or can_register(getdate(self.season_start)):
			return None
		if name := get_name(getdate(self.season_start)):
			return _("No camp week of {0} is open for registration yet.").format(name)
		return _("No camp week of next season is open for registration yet.")

	def get_sending_problem(self) -> str | None:
		"""Why nobody can send this message now, in words, or None. Such as an invitation of last year to camp weeks that
		have begun.
		"""
		if self.send_to == RETURNING:
			season = getdate(self.season_start)
			if (name := get_name(season)) and not has_week_to_come(season):
				return _(
					"The camp weeks of {0} have begun or are over. Make a new message to invite the families for the next season."
				).format(name)
		return delivery.get_sending_problem(self.channel)

	def get_copies(self) -> list[Copy]:
		"""What each person was sent."""
		failures = {"Error", "Expired"}
		if self.is_text and self.status == SENT:
			# A job died while it asked the gateway, and nobody knows whether this text arrived.
			failures.add("Sending")
		return [
			Copy(row.reference_name, row.phone_no or row.recipients, row.delivery_status in failures)
			for row in self.get_copy_rows()
		]

	def get_copy_rows(self) -> list[frappe._dict]:
		"""The Communications that link to this message: {name, reference_name, recipients, phone_no, delivery_status}."""
		if self.is_new():
			return []
		Communication = frappe.qb.DocType("Communication")
		Link = frappe.qb.DocType("Communication Link")
		return (
			frappe.qb.from_(Communication)
			.join(Link)
			.on((Link.parent == Communication.name) & (Link.parenttype == "Communication"))
			.select(
				Communication.name,
				Communication.reference_name,
				Communication.recipients,
				Communication.phone_no,
				Communication.delivery_status,
			)
			.where((Link.link_doctype == self.doctype) & (Link.link_name == self.name))
			.where(Communication.reference_doctype == "Cmp Person")
			.where(Communication.sent_or_received == "Sent")
		).run(as_dict=True)

	def count_copies(self) -> int:
		return sum(not copy.is_failed for copy in self.get_copies())

	def get_attachments(self) -> list[dict]:
		"""The files of this message. The pictures in its text are files too, and the reader sees those already."""
		files = frappe.get_all(
			"File",
			filters={"attached_to_doctype": self.doctype, "attached_to_name": self.name},
			fields=["name", "file_url"],
		)
		text = self.message or ""
		return [{"fid": file.name} for file in files if not file.file_url or file.file_url not in text]

	@frappe.whitelist(methods=["POST"])
	def send(self) -> None:
		"""Send it to everyone who has no copy yet, or keep it for the time in Send At. Sends messages."""
		load_for_change(self)
		if self.status not in (DRAFT, SENT):
			frappe.throw(_("This message is on its way already."))
		self.require_ready()
		if self.status == DRAFT and self.send_after and get_datetime(self.send_after) > now_datetime():
			self.save_by_code(status=SCHEDULED)
			return
		if not self.get_reach().waiting:
			frappe.throw(_("Nobody gets this message. Look at Who Gets It."))
		self.save_by_code(status=SENDING)
		delivery.queue(self.name, bool(self.is_urgent))

	@frappe.whitelist(methods=["POST"])
	def back_to_draft(self) -> None:
		"""Take a message that waits for its time back, so that the office can change it."""
		load_for_change(self)
		if self.status != SCHEDULED:
			frappe.throw(_("This message is not waiting for a time any more."))
		self.save_by_code(status=DRAFT)

	@frappe.whitelist(methods=["POST"])
	def send_test(self) -> str:
		"""Send it as it is stored to the user alone. Returns the address or the number. Sends one message."""
		load_for_change(self, for_update=False)
		stored = self.message
		self.require_ready()
		if self.message != stored:
			self.save_by_code()
		return delivery.send_test(self)

	def require_ready(self):
		for field in self.content_fields:
			text = self.get(field) or ""
			if not unescape(strip_html(text)).strip() and "<img" not in text:
				frappe.throw(_("{0} is empty.").format(self.meta.get_translated_label(field)))
		if problem := self.get_sending_problem():
			frappe.throw(problem)
		if not self.is_text:
			self.publish_pictures()

	def publish_pictures(self):
		"""Let the readers see the pictures in the text, which Frappe keeps as private files."""
		for old_url, name in set(PRIVATE_PICTURE.findall(self.message or "")):
			file = frappe.get_doc("File", name)
			file.check_permission("read")
			file.is_private = 0
			file.save(ignore_permissions=True)
			self.message = self.message.replace(old_url, file.file_url)

	def finish(self, status: str):
		"""After the last copy, or when no other one can go out: Sent, or Draft when nobody has one."""
		self.status = status
		self.save_by_code(sent_on=now_datetime() if status == SENT else None, recipients=self.count_copies())

	def save_by_code(self, **values):
		"""Save *values*, protected fields too. The caller has checked the right to do this."""
		self.update(values)
		self.flags.set_by_code = True
		try:
			self.save(ignore_permissions=True)
		finally:
			self.flags.set_by_code = False


def load_for_change(message: CmpMessage, for_update: bool = True) -> None:
	"""Load *message* as it is stored now, for a user who may change it, and lock it for this request."""
	frappe.get_doc(message.doctype, message.name).check_permission("write")
	message.flags.for_update = for_update
	message.reload()


@frappe.whitelist(methods=["GET"])
def get_summary(message: str) -> dict:
	"""What the form of *message* shows before it is sent: how many people get it, who, and who is left out. *audience*
	names its season, and *too_early* says why Send asks once more.
	"""
	message = frappe.get_doc("Cmp Message", message)
	message.check_permission("read")
	reach = message.get_reach()
	names = get_names([recipient.person for recipient in reach.waiting[:MOST_NAMES]])
	return {
		"audience": message.audience_name,
		"too_early": message.get_season_problem(),
		"count": len(reach.waiting),
		"people": names,
		"got_it": len(reach.got_it),
		"left_out": [
			{
				"reason": get_reason(reason, message),
				"count": len(who),
				"people": get_names(who[:MOST_NAMES]),
			}
			for reason, who in reach.left_out.items()
		],
		"problem": message.get_sending_problem(),
	}


def get_names(who: list[str | Subject]) -> list[dict]:
	"""[{doctype, name, label}] of people, or of subjects, which can be a household."""
	places = []
	for one in who:
		subject = one if isinstance(one, Subject) else Subject(one, None)
		places.append(
			("Cmp Person", subject.person) if subject.person else ("Cmp Household", subject.household)
		)
	titles = {}
	for doctype, field in (("Cmp Person", "full_name"), ("Cmp Household", "family_name")):
		names = [name for of_doctype, name in places if of_doctype == doctype]
		rows = frappe.get_all(doctype, filters={"name": ("in", names)}, fields=["name", field], as_list=True)
		titles.update({(doctype, name): title for name, title in rows})
	return [
		{"doctype": doctype, "name": name, "label": titles.get((doctype, name)) or name}
		for doctype, name in places
	]


def get_reason(reason: str, message: CmpMessage) -> str:
	purpose, is_text = _(message.purpose), message.is_text
	return {
		recipients.NO_READER: _("No guardian in the household"),
		recipients.NO_ADDRESS: _("No phone number") if is_text else _("No email address"),
		recipients.REFUSED: _("Said no to such emails, or somebody with the same address did"),
		recipients.NOT_ALLOWED: (
			_("Did not agree to {0} by text") if is_text else _("Did not agree to {0} by email")
		).format(purpose),
		NO_WEEK_FITS: _("No camp week fits"),
		recipients.BLOCKED: _("Email blocked by a site-wide unsubscribe"),
		recipients.SHARED: _("Same phone number as someone who gets it")
		if is_text
		else _("Same email address as someone who gets it"),
		recipients.FAILED: _("The text did not go out") if is_text else _("The email did not go out"),
	}[reason]
