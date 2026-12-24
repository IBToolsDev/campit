# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a browser calls to change places, money or who is at camp starts over when the database stops it for another request."""

import ast

from frappe.tests import UnitTestCase

from campit.tests.shipped import AppSource, get_app_source, get_call_name, get_decorator

LOCKS = {"lock_orders", "lock_session", "lock_sessions", "lock_account", "lock_for_change", "lock_group"}
# Those of the gate, and of the medicines.
LOCKS |= {"lock_registrations", "lock_stays", "lock_people", "lock_rows"}


def is_lock(node: ast.AST) -> bool:
	return isinstance(node, ast.Call) and get_call_name(node) in LOCKS


def get_without_retry(source: AppSource) -> list[str]:
	return [
		name
		for module, name, function in source.get_whitelisted()
		if source.reaches(module, function, is_lock) and not get_decorator(function, "retry_when_busy")
	]


class TestLocks(UnitTestCase):
	def test_every_whitelisted_function_that_locks_starts_over(self):
		self.assertEqual(get_without_retry(get_app_source()), [])

	def test_planted_breaches_are_found(self):
		source = AppSource(
			{
				"app.page": """
from app.seats import lock_orders, retry_when_busy
@frappe.whitelist(methods=["POST"])
def pay(): lock_orders()
@frappe.whitelist(methods=["POST"])
def save(): return change()
def change(): lock_orders()
@frappe.whitelist(methods=["POST"])
@retry_when_busy
def order(): lock_orders()
@frappe.whitelist(methods=["GET"])
def show(): frappe.get_doc("Cmp Payment", "1")
""",
				"app.seats": "def lock_orders(): frappe.db.get_value('DocType', 'A', 'name', for_update=True)",
			}
		)
		self.assertEqual(get_without_retry(source), ["app.page.pay", "app.page.save"])
