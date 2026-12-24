# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who is told at once when something happens at camp: the Camp Managers when it is urgent, and Camp Safeguarding about
a confidential report. No message says what happened or to whom.

Each message is a job of its own, so that a text that fails stops no email. The jobs run as Administrator, because
Frappe lets a counselor send no text. RQ Job shows what a job gets, so that is a reader and a word.
"""

from collections.abc import Callable

import frappe
from frappe import N_, _
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.utils import escape_html, get_url
from frappe.utils.user import get_users_with_role

from campit.accounts import get_address
from campit.cmp_camp.delivery import TEXT_CHANNEL, get_sending_problem, send_text
from campit.cmp_camp.sending import queue_email

# The subject, the sentence, and the page behind it with the words of its link.
NEWS = {
	"urgent": (
		N_("Something urgent has happened at camp"),
		N_("Something urgent has happened at camp. Please open Today."),
		"/camp/staff/today",
		N_("Open Today"),
	),
	"report": (
		N_("A new report waits for you"),
		N_("A new report waits for you in Campit. Please open Incidents."),
		"/desk/cmp-incident?status=Open",
		N_("Open Incidents"),
	),
	"no_reader": (
		"",
		N_(
			"There is a confidential report, and nobody has the role Camp Safeguarding. Ask your system manager to give it to someone."
		),
		"",
		"",
	),
}


def tell_managers() -> None:
	"""After a commit: tell every Camp Manager that something urgent has happened."""
	tell("Camp Manager", "urgent", send_notice, send_email, send_mobile_text)


def tell_safeguarding() -> None:
	"""After a commit: tell Camp Safeguarding of a new report, or the Camp Managers that nobody can read it."""
	if not tell("Camp Safeguarding", "report", send_notice, send_email):
		tell("Camp Manager", "no_reader", send_notice)


def tell(role: str, news: str, *ways: Callable) -> bool:
	"""Queue *news* in each of *ways* for every active user with *role*. False when there is none."""
	readers = get_users_with_role(role)
	for reader in readers:
		for way in ways:
			frappe.enqueue(
				way, queue="short", at_front=True, enqueue_after_commit=True, reader=reader, news=news
			)
	return bool(readers)


def send_notice(reader: str, news: str) -> None:
	"""Background job: a notice in the app."""
	frappe.set_user("Administrator")  # nosemgrep: frappe-setuser (a job of its own)
	_subject, sentence, link, _words = NEWS[news]
	log = {"type": "Alert", "title": _(sentence), "document_type": "Cmp Incident", "link": link}
	make_notification_logs(frappe._dict(log, from_user=frappe.session.user), [reader])


def send_email(reader: str, news: str) -> None:
	"""Background job: an email that goes out now, and not with the next run of the queue."""
	frappe.set_user("Administrator")  # nosemgrep: frappe-setuser (a job of its own)
	subject, sentence, link, words = NEWS[news]
	address = get_url(link, allow_header_override=False)
	message = f'<p>{escape_html(_(sentence))}</p><p><a href="{address}">{escape_html(_(words))}</a></p>'
	if queued := queue_email(get_address(reader), _(subject), message):
		queued.send()


def send_mobile_text(reader: str, news: str) -> None:
	"""Background job: a text to the mobile number of the user, when they have one and the camp sends texts."""
	frappe.set_user("Administrator")  # nosemgrep: frappe-setuser (a job of its own)
	number = frappe.db.get_value("User", reader, "mobile_no")
	if number and not get_sending_problem(TEXT_CHANNEL):
		send_text(number, _(NEWS[news][1]))
