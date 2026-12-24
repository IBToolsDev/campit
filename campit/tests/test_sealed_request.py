# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What Frappe keeps when a method with health data fails."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.error import log_error_snapshot

from campit.sealed import SealedError, sealed_request

FACT = "peanuts and bee stings"


@sealed_request
def fail(error: Exception | None = None) -> str:
	if error:
		raise error
	return FACT


class TestSealedRequest(IntegrationTestCase):
	def test_an_unexpected_error_keeps_no_health_data(self):
		errors = frappe.db.count("Error Log")
		with patch.object(frappe, "logger") as logger, self.assertRaises(SealedError) as caught:
			fail(KeyError(FACT))
		log_error_snapshot(caught.exception)

		self.assertNotIn(FACT, str(caught.exception))
		self.assertNotIn(FACT, frappe.get_traceback())
		self.assertEqual(frappe.db.count("Error Log"), errors)
		[line] = logger.return_value.error.call_args.args
		self.assertRegex(line, r"^fail: KeyError in test_sealed_request\.py, line \d+$")

	def test_a_refusal_and_an_answer_pass(self):
		for error in (frappe.ValidationError, frappe.PermissionError, frappe.QueryDeadlockError):
			self.assertRaises(error, fail, error("Please call the camp."))
		self.assertEqual(fail(), FACT)
