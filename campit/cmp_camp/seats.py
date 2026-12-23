# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The places of a camp week."""

import frappe
from frappe.model.document import Document

PENDING, CONFIRMED, WAITLISTED, CANCELLED = "Pending", "Confirmed", "Waitlisted", "Cancelled"


def lock_session(session: str) -> Document:
	"""The camp week *session* as it is stored now, with its row locked until the end of the request."""
	return frappe.get_doc("Cmp Session", session, for_update=True)
