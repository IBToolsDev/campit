# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Delivering a Cmp Message in the background, a part at a time.

Each part is stored together with the copies that say who got it. So a job that dies loses nothing and sends
nothing twice: the next one goes on with the people who have no copy. The people are looked up again for each
part, because someone can unsubscribe while a long message is on its way.

The emails of a message wait for the next run of Frappe's queue. An urgent message (campit/urgent.py) goes before the
other jobs, and its emails leave with the job.
"""

from smtplib import SMTPRecipientsRefused

import frappe
from frappe import _
from frappe.core.doctype.sms_settings.sms_settings import check_sms_permission, send_sms
from frappe.model.document import Document
from frappe.utils import add_to_date, now_datetime
from requests.exceptions import HTTPError
from rq.timeouts import JobTimeoutException

from campit.cmp_camp.consent import is_always_allowed
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import EMAIL
from campit.cmp_camp.placeholders import get_person_values, get_values, render
from campit.cmp_camp.recipients import Recipient
from campit.cmp_camp.sending import keep_copy, queue_email, send_email, send_now, show_amount
from campit.public_pages import can_send_email

EMAIL_CHANNEL, TEXT_CHANNEL = "Email", "Text Message"
DRAFT, SCHEDULED, SENDING, SENT = "Draft", "Scheduled", "Sending", "Sent"

EMAILS_AT_ONCE = 100
# The first emails of an urgent message leave before the last ones are written.
URGENT_AT_ONCE = 10
# How many seconds an urgent message to a big camp may take.
URGENT_TIMEOUT = 60 * 60
# After so many minutes without a new copy, the job that was sending is dead. An urgent one is looked at sooner.
STALLED_AFTER = 15
URGENT_STALLED_AFTER = 3
# The gateway says that it does not take this number or this text. The next number can still work.
REFUSED_STATUSES = (400, 422)
UNSUBSCRIBE = "/camp/unsubscribe"


def store() -> None:
	"""Keep what a job did so far: a copy that went out must not go out again when the job dies."""
	frappe.db.commit()  # nosemgrep: frappe-manual-commit (only jobs come here)


def get_sending_problem(channel: str) -> str | None:
	"""Why this user can't send on *channel* now, in words, or None."""
	if channel == EMAIL_CHANNEL:
		if can_send_email():
			return None
		return _("This site has no email account to send from. Ask your system manager to add one.")
	if not (frappe.get_hooks("send_sms") or frappe.db.get_single_value("SMS Settings", "sms_gateway_url")):
		return _("This site can't send texts yet. Ask your system manager to fill in SMS Settings.")
	try:
		check_sms_permission()
	except frappe.PermissionError:
		frappe.clear_last_message()
		return _("You may not send texts. Ask your system manager to add your role to SMS Settings.")
	return None


def send_once(send_key: str, **values) -> str | None:
	"""For a job: send the message *values*, unless one with *send_key* exists. Returns its name, or None.

	*send_key* says what the message is and for when, such as "forms-CHSE-0001-2027-W14". It is taken before
	the work, so a job that runs twice, even twice at once, sends one message.
	"""
	message = frappe.get_doc({"doctype": "Cmp Message", **values, "send_key": send_key, "status": SENDING})
	message.flags.set_by_code = True
	try:
		message.insert(ignore_permissions=True)
	except frappe.UniqueValidationError:
		frappe.clear_last_message()
		return None
	store()
	queue(message.name)
	return message.name


def queue(message: str, is_urgent: bool = False) -> None:
	way = {"queue": "short", "at_front": True, "timeout": URGENT_TIMEOUT} if is_urgent else {"queue": "long"}
	frappe.enqueue(
		deliver,
		**way,
		job_id=f"campit_message_{message}",
		deduplicate=True,
		enqueue_after_commit=True,
		message=message,
	)


def send_due_messages() -> None:
	"""Every 5 minutes: start the messages whose time has come, and go on with those whose job died."""
	channels = [channel for channel in (EMAIL_CHANNEL, TEXT_CHANNEL) if not get_sending_problem(channel)]
	due = {"status": SCHEDULED, "channel": ("in", channels), "send_after": ("<=", now_datetime())}
	for name in frappe.get_all("Cmp Message", filters=due, pluck="name", order_by="send_after asc"):
		store()
		message = frappe.get_doc("Cmp Message", name, for_update=True)
		if message.status != SCHEDULED:
			continue
		if problem := message.get_sending_problem():
			give_back(message, problem)
			continue
		message.save_by_code(status=SENDING)
		queue(name)
	store()

	for is_urgent, minutes in ((True, URGENT_STALLED_AFTER), (False, STALLED_AFTER)):
		long_ago = add_to_date(now_datetime(), minutes=-minutes)
		stalled = {"status": SENDING, "is_urgent": int(is_urgent), "modified": ("<", long_ago)}
		for name in frappe.get_all("Cmp Message", filters=stalled, pluck="name"):
			queue(name, is_urgent)


def deliver(message: str) -> None:
	"""Background job: send *message* to everyone who waits for a copy."""
	is_urgent = bool(frappe.db.get_value("Cmp Message", message, "is_urgent"))
	try:
		while copies := deliver_part(message):
			# When the email service does not answer, the queue of Frappe goes on with it.
			is_urgent = is_urgent and send_now_if_possible(copies)
	except JobTimeoutException:
		# The job of `send_due_messages` goes on with it.
		raise
	except Exception as error:
		stop(message, error)


def deliver_part(name: str) -> list[str]:
	"""Send the next part of the message and store it. Returns its copies, and none when nobody waits any more."""
	# After the lock, and not before it, comes the first plain read: it sees what another job stored.
	store()
	message = frappe.get_doc("Cmp Message", name, for_update=True)
	if message.status != SENDING:
		return []
	waiting = message.get_reach().waiting
	if not waiting:
		message.finish(SENT)
		store()
		return []

	if message.is_text:
		copies = [send_text_copy(message, waiting[0])]
	else:
		size = URGENT_AT_ONCE if message.is_urgent else EMAILS_AT_ONCE
		copies = send_email_copies(message, waiting[:size])
	message.db_set("recipients", message.count_copies())
	store()
	return copies


def send_now_if_possible(copies: list[str]) -> bool:
	"""Send the queued emails of these *copies* in this job. False when the email service does not answer."""
	filters = {"communication": ("in", copies)}
	for name in frappe.get_all("Email Queue", filters=filters, pluck="name", order_by="creation, name"):
		try:
			# With the lock, because the queue of Frappe can run at the same time.
			frappe.get_doc("Email Queue", name, for_update=True).send()
		except SMTPRecipientsRefused:
			# This one address. Frappe keeps why, and tries again.
			continue
		except JobTimeoutException:
			raise
		except Exception:
			frappe.log_error(f"Campit email {name}")
			return False
	return True


def stop(name: str, error: Exception) -> None:
	frappe.db.rollback()
	frappe.log_error(f"Campit message {name}")
	give_back(frappe.get_doc("Cmp Message", name, for_update=True), str(error))
	store()


def give_back(message: Document, reason: str) -> None:
	"""Give a message that can't go on back to the office. Once someone has a copy, nobody changes it any more, and
	nobody ever changes an urgent one.
	"""
	message.finish(SENT if message.is_urgent or message.count_copies() else DRAFT)
	message.add_comment("Comment", _("Sending stopped: {0}").format(frappe.utils.escape_html(reason)))


def send_email_copies(message: Document, recipients: list[Recipient]) -> list[str]:
	attachments = message.get_attachments()
	names = get_person_values([recipient.person for recipient in recipients])
	others = message.get_values()
	copies = []
	for recipient in recipients:
		values = {**names[recipient.person], **others.get(recipient.person, {})}
		copy = send_email(
			recipient,
			render(message.subject, values),
			render(message.message, values, is_html=True),
			[(message.doctype, message.name)],
			template=message.email_template,
			attachments=attachments,
			**get_unsubscribe_options(message.purpose, recipient.person),
		)
		copies.append(copy)
	return copies


def get_unsubscribe_options(purpose: str, person: str) -> dict:
	"""The link that turns off *purpose* for *person*, and none for a purpose that nobody turns off."""
	if is_always_allowed(EMAIL, purpose):
		return {}
	return {
		"add_unsubscribe_link": 1,
		"unsubscribe_method": UNSUBSCRIBE,
		"unsubscribe_params": {"person": person, "purpose": purpose},
		"unsubscribe_message": _("Unsubscribe from {0}").format(_(purpose)),
	}


def send_text_copy(message: Document, recipient: Recipient) -> str:
	"""Text one person. The copy is stored before the gateway is asked, so that nobody gets a text twice, and no
	lock waits for its answer.
	"""
	text = render(message.text_message, get_person_values([recipient.person])[recipient.person])
	copy = keep_copy(
		recipient,
		[(message.doctype, message.name)],
		communication_medium="SMS",
		subject=message.subject,
		content=text,
		phone_no=recipient.address,
		delivery_status="Sending",
	)
	store()
	try:
		is_sent = send_text(recipient.address, text)
	except Exception:
		# The gateway is down or does not know us. This person waits, like all the others.
		frappe.delete_doc("Communication", copy, force=True, ignore_permissions=True, delete_permanently=True)
		store()
		raise
	frappe.db.set_value("Communication", copy, "delivery_status", "Sent" if is_sent else "Error")
	return copy


def send_text(number: str, text: str) -> bool:
	"""Text *number* with Frappe's SMS Settings. False when the gateway refuses the number or the text."""
	try:
		send_sms([number], text, success_msg=False)
	except HTTPError as error:
		if error.response is None or error.response.status_code not in REFUSED_STATUSES:
			raise
		return False
	return True


def send_test(message: Document) -> str:
	"""Send *message* to the user alone, now, so that a problem shows. Returns the address or the number."""
	user = frappe.db.get_value(
		"User",
		frappe.session.user,
		["email", "mobile_no", "first_name", "last_name", "full_name"],
		as_dict=True,
	)
	values = get_values(user)
	values.update(dict.fromkeys(message.extra_placeholders, show_amount(100)))
	if message.is_text:
		if not user.mobile_no:
			frappe.throw(_("First add your mobile number under My Settings."))
		if not send_text(user.mobile_no, render(message.text_message, values)):
			frappe.throw(_("The text service does not take {0}.").format(user.mobile_no))
		return user.mobile_no

	queued = queue_email(
		user.email,
		_("Test: {0}").format(render(message.subject, values)),
		render(message.message, values, is_html=True),
		(message.doctype, message.name),
		attachments=message.get_attachments(),
	)
	if queued and queued.status == "Sent":
		# campit/setup/demo.py marks an email so that it never goes out.
		frappe.throw(_("This site sends no email to a demo or sample login."))
	send_now(queued)
	return user.email
