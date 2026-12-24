# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Frappe's logs in a test, for both versions of Frappe.

Frappe 17 keeps SEPARATE_LOGS in a database of their own. `frappe.db` does not reach them, a list ends after 20 rows
unless it asks for more, and the end of a test takes no row back.
"""

from unittest.mock import patch

import frappe
from frappe.deferred_insert import save_to_db
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase
from frappe.utils.error import log_error_snapshot

from campit.setup.sample_data import delete_rows

SEPARATE_LOGS = ("Access Log", "Activity Log", "Error Log", "Route History", "Web Page View")


def get_rows(log: str, filters: dict | None = None) -> list[dict]:
	"""Every row of *log* with all its fields, the oldest first."""
	return frappe.get_all(log, filters=filters, fields=["*"], order_by="creation asc", limit=1_000_000)


def empty_log(log: str) -> None:
	delete_rows(log, {})


def log_error(title: str, message: str | None = None) -> Document:
	"""What Frappe keeps of an error, read back from Error Log."""
	return frappe.get_doc("Error Log", frappe.log_error(title=title, message=message).name)


def end_request(error: Exception) -> list[dict]:
	"""What Error Log gets when *error* ends a request. Frappe queues the row, and a job of Administrator stores it."""
	before = {row.name for row in get_rows("Error Log")}
	# A queue of its own, so that no waiting row of the site is stored here.
	with patch("frappe.deferred_insert.queue_prefix", f"campit_test_{frappe.generate_hash()}_"):
		try:
			raise error
		except Exception:
			log_error_snapshot(error)
		with IntegrationTestCase.set_user("Administrator"):
			save_to_db()
	return [row for row in get_rows("Error Log") if row.name not in before]
