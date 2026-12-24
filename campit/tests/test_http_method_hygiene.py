# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whitelisted functions: one verb each, typed parameters, a rate limit for guests, no write on GET."""

import ast

from frappe.tests import UnitTestCase

from campit.tests.shipped import AppSource, get_app_source, get_call_name, get_decorator, get_keyword

# Frappe checks the CSRF token on POST only, so a link on another site can start a GET.
WRITE_CALLS = {
	"insert",
	"save",
	"submit",
	"cancel",
	"delete",
	"delete_doc",
	"rename_doc",
	"db_set",
	"db_insert",
	"db_update",
	"set_value",
	"set_single_value",
	"add_comment",
	"sendmail",
	"enqueue",
	"enqueue_doc",
}

# It replaces a read of Frappe, which the browser asks with POST in Frappe 16 and with QUERY, a kind of GET, in 17.
READS_WITH_POST = {"campit.charts.get_chart"}


def is_write(node: ast.AST) -> bool:
	if not isinstance(node, ast.Call) or get_call_name(node) not in WRITE_CALLS:
		return False
	return not (get_call_name(node) == "insert" and len(node.args) == 2)  # list.insert


def get_problems(source: AppSource) -> list[str]:
	problems = []
	for module, name, function in source.get_whitelisted():
		decorator = get_decorator(function, "whitelist")
		call = decorator if isinstance(decorator, ast.Call) else ast.Call(decorator, [], [])
		methods = get_keyword(call, "methods")
		verbs = ast.literal_eval(methods) if methods else []
		is_read_with_post = name in READS_WITH_POST and verbs == ["GET", "POST"]
		if verbs not in (["GET"], ["POST"]) and not is_read_with_post:
			problems.append(f'{name}: set methods=["GET"] to read or ["POST"] to write')
		if "GET" in verbs and source.reaches(module, function, is_write):
			problems.append(f"{name}: writes, so it takes POST")
		if get_keyword(call, "allow_guest") and not get_decorator(function, "rate_limit"):
			problems.append(f"{name}: a guest method needs @rate_limit")

		arguments = function.args
		if arguments.kwarg or arguments.vararg:
			problems.append(f"{name}: name each parameter")
		problems += [
			f"{name}: type the parameter {argument.arg}"
			for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)
			if argument.arg != "self" and not argument.annotation
		]
	return problems


class TestWhitelistedFunctions(UnitTestCase):
	def test_every_whitelisted_function_keeps_the_rules(self):
		self.assertEqual(get_problems(get_app_source()), [])

	def test_each_breach_is_found(self):
		source = AppSource(
			{
				"campit.api": """
from campit.store import keep

@frappe.whitelist()
def any_verb():
	pass

@frappe.whitelist(methods=["GET"])
def hidden_write(name: str):
	keep(name)

@frappe.whitelist(allow_guest=True, methods=["POST"])
def open_door(email, **kwargs):
	pass
""",
				"campit.store": "def keep(name):\n\tfrappe.db.set_value('Cmp Person', name, 'age', 1)",
			}
		)
		self.assertEqual(
			get_problems(source),
			[
				'campit.api.any_verb: set methods=["GET"] to read or ["POST"] to write',
				"campit.api.hidden_write: writes, so it takes POST",
				"campit.api.open_door: a guest method needs @rate_limit",
				"campit.api.open_door: name each parameter",
				"campit.api.open_door: type the parameter email",
			],
		)

	def test_a_read_and_a_limited_guest_method_pass(self):
		source = AppSource(
			{
				"campit.api": """
@frappe.whitelist(methods=["GET"])
def read(name: str):
	found = []
	found.insert(0, name)
	return found

@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=3600)
def sign_up(email: str):
	frappe.new_doc("User").insert()
"""
			}
		)
		self.assertEqual(get_problems(source), [])
