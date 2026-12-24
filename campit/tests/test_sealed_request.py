# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What Frappe keeps when a method with health data, an answer or a reason fails, and that each one is sealed."""

import ast
from functools import partial
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.seats import ATTEMPTS
from campit.orders import make_order, retry_when_busy
from campit.sealed import SEALED_MARKS, SealedError, sealed_request
from campit.tests.logs import end_request, log_error
from campit.tests.shipped import get_app_source, get_call_name, get_decorator, get_doctypes
from campit.tests.test_orders import OrderTestCase, make_line

FACT = "peanuts and bee stings"
# What families and the office write, by the names of the fields and of the parameters.
PRIVATE_FIELDS = {
	"action_taken",
	"adjustment_reason",
	"aid_reason",
	"answer",
	"answers",
	"arrival_override_reason",
	"assessment",
	"cabin_notes",
	"cancel_reason",
	"complaint",
	"correction_note",
	"correction_reason",
	"decision_type",
	"first_narrative",
	"medical_notes",
	"narrative",
	"note",
	"notes",
	"override_reason",
	"parent_contact_notes",
	"question",
	"reason",
	"refusal_reason",
	"roommate_request",
	"staff_note",
	"stop_reason",
	"swim_level",
	"treatment",
	"vitals",
}
PRIVATE_ARGUMENTS = PRIVATE_FIELDS | {"cart", "values"}
# A file is an answer too. The first two read what is missing, and Register the answers of last time.
SEALED_BY_NAME = {
	"campit.home.get_home",
	"campit.home.get_pass",
	"campit.register.get_register",
	"campit.uploads.add_file",
}
FORM_MODULES = (
	"campit.form_page",
	"campit.forms_page",
	"campit.cmp_camp.required_forms",
	"campit.references",
	"campit.staff_applications",
)
# Methods that have one of the names, and nothing that somebody wrote about a person.
NOT_PRIVATE = {
	"campit.accounts.save_about_you": "the notes of a consent, which Campit writes",
	"campit.checkout.cancel_checkout": "compares the reason with the two that Campit writes",
	"campit.checkout.start_checkout": "compares the reason with the two that Campit writes",
	"campit.cmp_camp.cabins.get_schedule": "the notes of a timetable",
	"campit.cmp_camp.doctype.cmp_message.cmp_message.get_summary": "why somebody has no address",
	"campit.cmp_camp.doctype.cmp_session.cmp_session.CmpSession.offer_it_freely": "the notes of a timetable",
	"campit.family.save_preferences": "the notes of a consent, which Campit writes",
	"campit.setup.wizard.get_setup": "what a new camp answers about itself",
	"campit.setup.wizard.save_setup": "what a new camp answers about itself",
	"campit.unsubscribe.unsubscribe": "the notes of a consent, which Campit writes",
}
# Doctypes that have one of the names, and whose errors stay as they are.
NOT_MARKED = {
	"Cmp Communication Consent": "notes that Campit writes",
	"Cmp Payment": "an error of the gateway names it, and the camp needs that text. A refund has a mark",
	"Cmp Session": "the notes of a timetable",
	"Cmp Session Schedule": "the notes of a timetable",
	"Cmp Standing Order": "about no one person",
}


@sealed_request
def fail(error: Exception | None = None) -> str:
	if error:
		raise error
	return FACT


def get_private_doctypes() -> dict[str, set[str]]:
	"""{doctype: its private fields}. A parent has those of its tables."""
	doctypes = get_doctypes()
	own = {
		name: {field["fieldname"] for field in data["fields"]} & PRIVATE_FIELDS
		for name, data in doctypes.items()
	}
	found = {
		name: own[name].union(
			*(own[field["options"]] for field in data["fields"] if field["fieldtype"] == "Table")
		)
		for name, data in doctypes.items()
	}
	return {name: fields for name, fields in found.items() if fields}


class TestSealedRequest(IntegrationTestCase):
	def test_an_unexpected_error_keeps_no_health_data(self):
		with patch.object(frappe, "logger") as logger, self.assertRaises(SealedError) as caught:
			fail(KeyError(FACT))

		self.assertEqual(end_request(caught.exception), [])
		self.assertNotIn(FACT, str(caught.exception))
		self.assertNotIn(FACT, frappe.get_traceback())
		[line] = logger.return_value.error.call_args.args
		self.assertRegex(line, r"^fail: KeyError in test_sealed_request\.py, line \d+$")

	def test_a_refusal_and_an_answer_pass(self):
		for error in (frappe.ValidationError, frappe.PermissionError, frappe.QueryDeadlockError):
			self.assertRaises(error, fail, error("Please call the camp."))
		self.assertEqual(fail(), FACT)

	def test_the_error_log_keeps_the_place_and_the_type_and_no_value(self):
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
			# What somebody wrote on a registration, a group or an inquiry, and for a refund.
			(
				f'File "document.py", line 10, in save\n{{"doctype": "Cmp Registration", "notes": "{FACT}"}}',
				"x",
			),
			(f'File "campit/orders.py", line 10, in make_order\ncart = "{FACT}"', "x"),
			(f'File "document.py", line 10, in save\n{{"cabin_notes": "{FACT}"}}', "x"),
			(f'File "campit/inquiries.py", line 10, in add_response\nanswers = "{FACT}"', "x"),
			(
				f'File "document.py", line 10, in save\n{{"doctype": "Cmp Payment Refund", "reason": "{FACT}"}}',
				"x",
			),
		):
			with self.subTest(error):
				log = log_error(title, error)
				self.assertNotIn(FACT, frappe.as_json(log.as_dict()))
				self.assertIn("line", log.error)
				self.assertEqual(log.method, "An error with private data")

		message = f'File "campit/orders.py", line 10, in make_order\n    cart = "{FACT}"\nKeyError: "{FACT}"'
		# The title of Campit names the record, and a job or the gateway can fail in many places.
		log = log_error("Campit payment CPAY-0001", message)
		self.assertEqual(
			(log.method, log.error),
			("Campit payment CPAY-0001", 'File "campit/orders.py", line 10, in make_order\nKeyError'),
		)

	def test_every_other_error_stays_as_it_is(self):
		log = log_error("No printer", "Traceback of the printer")
		self.assertEqual((log.method, log.error), ("No printer", "Traceback of the printer"))

	def get_traceback(self, error: Exception) -> str:
		"""What Frappe writes down when a lock wait ends a sealed method, which `sealed_request` lets pass."""
		with patch.object(frappe, "logger"), patch("campit.sealed.EXPECTED_ERRORS", (KeyError,)):
			try:
				fail(error)
			except KeyError:
				return frappe.get_traceback(with_context=True)


class TestWhichMethodsAreSealed(IntegrationTestCase):
	def test_every_method_with_what_somebody_wrote_is_sealed(self):
		"""One that takes it, one of a document that has it, and one whose code reads it."""
		found = self.get_private_methods()
		for name in (
			"orders.place_order",
			"orders.get_quote",
			"groups.get_groups",
			"home.cancel_registration",
		):
			self.assertIn(f"campit.{name}", found)
		open_methods = {
			name for name, function in found.items() if not get_decorator(function, "sealed_request")
		}
		self.assertEqual(
			open_methods,
			NOT_PRIVATE.keys(),
			"Seal the method, or write into NOT_PRIVATE why it needs no seal",
		)

	def get_private_methods(self) -> dict[str, ast.FunctionDef]:
		source = get_app_source()
		owners = {doctype.replace(" ", "") for doctype in get_private_doctypes()}
		return {
			name: function
			for module, name, function in source.get_whitelisted()
			if module in FORM_MODULES
			or name in SEALED_BY_NAME
			or name.split(".")[-2] in owners
			or {argument.arg for argument in function.args.args} & PRIVATE_ARGUMENTS
			or source.reaches(module, function, self.names_private_field)
		}

	def names_private_field(self, node: ast.AST) -> bool:
		names = (getattr(node, "attr", None), getattr(node, "arg", None), getattr(node, "value", None))
		return any(isinstance(name, str) and name in PRIVATE_FIELDS for name in names)

	def test_the_seal_is_next_to_the_method(self):
		"""`retry_when_busy` starts over when a deadlock comes out of the seal, and a limit counts each call."""
		for module, tree in get_app_source().trees.items():
			for node in ast.walk(tree):
				if isinstance(node, ast.FunctionDef) and get_decorator(node, "sealed_request"):
					with self.subTest(f"{module}.{node.name}"):
						self.assertEqual(get_call_name(node.decorator_list[-1]), "sealed_request")

	def test_every_doctype_with_what_somebody_wrote_has_a_mark(self):
		"""Frappe's own save sends the whole document, and no method of Campit is there to seal it."""
		unmarked = {
			name for name, fields in get_private_doctypes().items() if not {name, *fields} & set(SEALED_MARKS)
		}
		self.assertEqual(
			unmarked, NOT_MARKED.keys(), "Give it a mark, or write into NOT_MARKED why it needs none"
		)


class TestSealedOrder(OrderTestCase):
	"""An order holds the answers about a child, and why its family asks for help with the cost."""

	def fail_with(self, *errors: Exception):
		"""Let the first runs of an order end with *errors*, after it stored what it stores."""
		errors = iter(errors)

		def run(*args, **kwargs):
			order = make_order(*args, **kwargs)
			if error := next(errors, None):
				raise error
			return order

		return patch("campit.orders.make_order", side_effect=run)

	def test_a_deadlock_starts_the_order_over_and_the_family_gets_one_place(self):
		line = make_line(self.anna, self.make_session())
		busy = frappe.QueryDeadlockError
		frappe.db.savepoint("campit_order")
		take_back = partial(frappe.db.rollback, save_point="campit_order")
		with (
			patch.object(frappe.db, "rollback", side_effect=take_back) as rollback,
			patch.object(frappe, "logger") as logger,
			self.fail_with(busy(FACT), busy(FACT)) as run,
		):
			order = self.order(line)

		self.assertEqual((run.call_count, rollback.call_count), (3, 2))
		self.assertEqual([row["status"] for row in order["registrations"]], ["Confirmed"])
		self.assertEqual(frappe.db.count("Cmp Registration", {"order_key": order["order_key"]}), 1)
		logger.return_value.error.assert_not_called()

	def test_an_order_that_stays_busy_tells_the_family_so(self):
		line = make_line(self.anna, self.make_session())
		busy = [frappe.QueryDeadlockError(FACT)] * ATTEMPTS
		with patch.object(frappe.db, "rollback"), patch("time.sleep"), self.fail_with(*busy) as run:
			self.assertRaisesRegex(frappe.ValidationError, "Campit is very busy", self.order, line)
		self.assertEqual(run.call_count, ATTEMPTS)

	def test_a_mistake_of_the_program_runs_once_and_leaves_nothing_behind(self):
		line = make_line(self.anna, self.make_session(), answers={"why": FACT})
		with (
			patch.object(frappe, "logger") as logger,
			patch("campit.orders.make_order", side_effect=RuntimeError(FACT)) as run,
		):
			with self.assertRaises(SealedError) as caught:
				self.order(line, aid={"amount": 100, "reason": FACT})
			rows = end_request(caught.exception)

		self.assertEqual(run.call_count, 1)
		self.assertNotIn(FACT, str(caught.exception))
		self.assertNotIn(FACT, frappe.as_json(frappe.get_message_log()))
		self.assertNotIn(FACT, str(logger.mock_calls))
		self.assertEqual(rows, [])

	def test_only_the_outer_one_of_two_sealed_methods_starts_over(self):
		"""As `approve_registrations` and the `approve` of a registration."""
		runs = {"outer": 0, "inner": 0}

		@retry_when_busy
		@sealed_request
		def inner() -> str:
			runs["inner"] += 1
			if runs["inner"] < 3:
				raise frappe.QueryDeadlockError
			return "Done"

		@retry_when_busy
		@sealed_request
		def outer() -> str:
			runs["outer"] += 1
			return inner()

		with patch.object(frappe.db, "rollback"):
			self.assertEqual(outer(), "Done")
		self.assertEqual(runs, {"outer": 3, "inner": 3})
