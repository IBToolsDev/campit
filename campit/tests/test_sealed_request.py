# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What Frappe keeps when a method with health data fails."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.error import log_error_snapshot

from campit.sealed import SealedError, sealed_request
from campit.tests.shipped import get_app_source, get_decorator

FACT = "peanuts and bee stings"
FORM_MODULES = (
	"campit.form_page",
	"campit.forms_page",
	"campit.cmp_camp.required_forms",
	"campit.references",
	"campit.staff_applications",
)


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

	def test_the_error_log_keeps_the_place_and_no_value(self):
		for error, title in (
			(self.get_traceback(KeyError(FACT)), f"KeyError: {FACT}"),
			(
				f'File "document.py", line 10, in save\n{{"doctype": "Cmp Health Profile", "allergies": "{FACT}"}}',
				"x",
			),
			# A job, or a report that Frappe runs, names no doctype.
			(f'File "campit/cmp_health/review.py", line 10, in send_question\nquestion = "{FACT}"', "x"),
			(f'File "campit/health_form.py", line 10, in change\nvalues = "{FACT}"', "x"),
			# The answers to a form, when the office saves them and when Campit reads them.
			(
				f'File "document.py", line 10, in save\n{{"doctype": "Cmp Form Response", "answer": "{FACT}"}}',
				"x",
			),
			(f'File "campit/form_page.py", line 10, in send_form\nanswers = "{FACT}"', "x"),
			(f'File "campit/cmp_camp/readiness.py", line 10, in make_item\nnote = "{FACT}"', "x"),
			# An item of readiness.py that other code holds.
			(
				f"File \"home.py\", line 10, in get_card\nitems = [{{'kind': 'Check', 'label': '{FACT}'}}]",
				"x",
			),
		):
			with self.subTest(title):
				log = frappe.log_error(title=title, message=error).reload()
				self.assertNotIn(FACT, frappe.as_json(log.as_dict()))
				self.assertIn("line", log.error)

	def test_every_method_about_forms_is_sealed(self):
		methods = {
			name: get_decorator(function, "sealed_request")
			for module, name, function in get_app_source().get_whitelisted()
			if module in FORM_MODULES or name in ("campit.home.get_home", "campit.home.get_pass")
		}
		self.assertGreater(len(methods), 13)
		self.assertEqual([name for name, decorator in methods.items() if not decorator], [])

	def test_every_other_error_stays_as_it_is(self):
		log = frappe.log_error(title="No printer", message="Traceback of the printer").reload()
		self.assertEqual((log.method, log.error), ("No printer", "Traceback of the printer"))

	def get_traceback(self, error: Exception) -> str:
		"""What Frappe writes down when a lock wait ends a sealed method, which `sealed_request` lets pass."""
		with patch.object(frappe, "logger"), patch("campit.sealed.EXPECTED_ERRORS", (KeyError,)):
			try:
				fail(error)
			except KeyError:
				return frappe.get_traceback(with_context=True)
