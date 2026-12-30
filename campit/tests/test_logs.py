# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Nothing reaches for one of Frappe's own logs in the database of the site, where Frappe 17 has none, or takes the
newest row of one for its own.
"""

import ast

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from campit.tests.logs import SEPARATE_LOGS, empty_log, get_rows
from campit.tests.shipped import APP_DIR


def get_direct_calls(source: str) -> list[str]:
	"""Each call such as frappe.db.count("Error Log"). frappe.get_last_doc can give a row that another test left there."""
	return [
		ast.unparse(node)
		for node in ast.walk(ast.parse(source))
		if isinstance(node, ast.Call)
		and ast.unparse(node.func).startswith(("frappe.db.", "frappe.qb.", "frappe.get_last_doc"))
		and any(log in ast.unparse(argument) for argument in node.args for log in SEPARATE_LOGS)
	]


class TestDirectCalls(UnitTestCase):
	def test_no_code_and_no_test_has_one(self):
		found = [
			f"{path}: {call}"
			for path in APP_DIR.rglob("*.py")
			if path.name != "test_logs.py"
			for call in get_direct_calls(path.read_text())
		]
		self.assertEqual(
			found,
			[],
			"Use sample_data.delete_rows, or campit/tests/logs.py in a test",
		)

	def test_planted_breaches_are_found(self):
		for source in (
			'frappe.db.count("Error Log")',
			'if frappe.db.exists("Access Log", {"user": user}): pass',
			'frappe.db.sql("delete from `tabActivity Log`")',
			'frappe.qb.from_("Route History")',
			'frappe.get_last_doc("Access Log")',
		):
			with self.subTest(source):
				self.assertEqual(len(get_direct_calls(source)), 1)
		self.assertEqual(get_direct_calls('frappe.db.count("View Log"); frappe.get_all("Error Log")'), [])


class TestRows(IntegrationTestCase):
	def test_a_long_log_is_read_to_its_end_and_emptied(self):
		empty_log("Access Log")
		for number in range(25):
			frappe.get_doc(doctype="Access Log", method=f"Read {number}").insert()

		self.assertEqual([row.method for row in get_rows("Access Log")], [f"Read {n}" for n in range(25)])
		empty_log("Access Log")
		self.assertEqual(get_rows("Access Log"), [])
