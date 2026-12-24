# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Notices in the bell of Camp Finance about money that someone has to look at."""

import frappe
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils.user import get_users_with_role


def notify_finance(doctype: str, name: str, title: str) -> None:
	"""Show Camp Finance *title*, a sentence with safe HTML, with a link to the record.

	Who has not read it yet gets no second one.
	"""
	notification = {
		"type": "Alert",
		"title": title,
		"document_type": doctype,
		"document_name": name,
		"from_user": frappe.session.user,
		"read": 0,
	}
	is_same = ["document_type", "document_name", "title", "read"]
	enqueue_create_notification(get_users_with_role("Camp Finance"), notification, dedupe_on=is_same)
