# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a browser calls to change places, money or who is at camp starts over when the database stops it for another request."""

import ast

from frappe.tests import UnitTestCase

from campit.tests.shipped import AppSource, get_app_source, get_call_name, get_decorator, get_keyword

LOCKS = {"lock_orders", "lock_session", "lock_sessions", "lock_account", "lock_for_change", "lock_group"}
# Those of the gate, and of the medicines.
LOCKS |= {"lock_registrations", "lock_stays", "lock_people", "lock_rows"}


def is_lock(node: ast.AST) -> bool:
	return isinstance(node, ast.Call) and get_call_name(node) in LOCKS


def is_locking_read(node: ast.AST) -> bool:
	for_update = get_keyword(node, "for_update") if isinstance(node, ast.Call) else None
	return is_lock(node) or (isinstance(for_update, ast.Constant) and for_update.value is True)


def is_get(function: ast.FunctionDef) -> bool:
	"""A GET shares some readers with the requests that change something, and never asks them to lock."""
	methods = get_keyword(get_decorator(function, "whitelist"), "methods")
	return bool(methods) and ast.unparse(methods) == "['GET']"


def get_without_order(source: AppSource) -> list[str]:
	"""Each lock of several rows whose order is not named: Frappe then takes the last one first, and two requests that
	lock the same rows from both ends wait for each other.
	"""
	found = []
	for module, tree in source.trees.items():
		for node in ast.walk(tree):
			order = get_keyword(node, "order_by") if isinstance(node, ast.Call) else None
			if not order or not get_keyword(node, "for_update") or not isinstance(order, ast.Constant):
				continue
			if not all(part.strip().endswith((" asc", " desc")) for part in order.value.split(",")):
				found.append(f"{module}:{node.lineno}")
	return found


def get_without_retry(source: AppSource) -> list[str]:
	return [
		name
		for module, name, function in source.get_whitelisted()
		if source.reaches(module, function, is_lock if is_get(function) else is_locking_read)
		and not get_decorator(function, "retry_when_busy")
	]


class TestLocks(UnitTestCase):
	def test_every_whitelisted_function_that_locks_starts_over(self):
		self.assertEqual(get_without_retry(get_app_source()), [])

	def test_every_lock_of_several_rows_names_its_order(self):
		self.assertEqual(get_without_order(get_app_source()), [])

	def test_a_planted_lock_from_the_end_is_found(self):
		source = AppSource({"app": 'get_values("A", {}, "name", order_by="name", for_update=True)'})
		self.assertEqual(get_without_order(source), ["app:1"])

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
@frappe.whitelist(methods=["POST"])
def rename(): frappe.get_doc("Cmp Payment", "1", for_update=True)
""",
				"app.seats": "def lock_orders(): frappe.db.get_value('DocType', 'A', 'name', for_update=True)",
			}
		)
		self.assertEqual(get_without_retry(source), ["app.page.pay", "app.page.save", "app.page.rename"])
