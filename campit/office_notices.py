# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the camp managers read in the app when something waits for them: at most once a day of each kind."""

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils.user import get_users_with_role

from campit.cmp_camp.seats import PENDING


def tell_of_waiting_registrations(**filters: str) -> None:
	"""After a family registered: when one of the registrations that *filters* find waits for the office."""
	filters.update(status=PENDING, source="Camp App", hold_expires_on=("is", "not set"))
	if frappe.db.exists("Cmp Registration", filters):
		tell(
			"registrations_wait",
			_("Registrations wait for you. Look at each one, then approve or decline it."),
			"Cmp Registration",
			"/desk/cmp-registration?status=Pending",
		)


def tell_of_new_inquiry() -> None:
	tell(
		"inquiries_wait",
		_("A church or group asks for places. Open the request and answer them."),
		"Cmp Form Response",
		"/desk/cmp-form-response?kind=Inquiry&status=New",
	)


def tell_of_new_application() -> None:
	tell(
		"applications_wait",
		_("Someone applied to serve at camp. Open the application and read it."),
		"Cmp Form Response",
		"/desk/cmp-form-response?kind=Application&status=New",
	)


def tell_of_new_reference() -> None:
	tell(
		"references_wait",
		_("A referee answered. Open the reference and read it."),
		"Cmp Form Response",
		"/desk/cmp-form-response?kind=Reference&status=New",
	)


def tell_of_new_incident() -> None:
	"""One that is neither urgent nor confidential. Each of those has messages of its own (cmp_camp/alarms.py)."""
	tell(
		"incidents_wait",
		_("Someone reported an incident. Open it, then mark it as reviewed."),
		"Cmp Incident",
		"/desk/cmp-incident?status=Open",
	)


def tell(what: str, title: str, document_type: str, link: str) -> None:
	# Here, because accounts imports the doctypes whose changes end up in this module.
	from campit.accounts import is_first_today

	if not is_first_today(what, "office"):
		return
	notification = {
		"type": "Alert",
		"title": title,
		"document_type": document_type,
		"link": link,
		"from_user": frappe.session.user,
	}
	enqueue_create_notification(get_users_with_role("Camp Manager"), notification)
