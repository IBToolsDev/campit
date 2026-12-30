# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each whitelisted function checks who calls it, and no code signs a user in as somebody else.

A guest method is open by design (see test_http_method_hygiene.py for its rate limit).
"""

import ast

from frappe.tests import UnitTestCase

from campit.tests.shipped import AppSource, get_app_source, get_call_name, get_decorator, get_keyword

# Whitelisted functions with no check that the test can see, by dotted name, with why they need none.
NO_CHECK_NEEDED: dict[str, str] = {
	"campit.navigation.get_desktop_page": "Frappe's method of this name, which it calls, checks who reads the workspace.",
}

# Frappe checks these itself against the signed-in user, unless the code switches the check off.
CHECKED_BY_FRAPPE = ("save", "insert", "submit", "cancel", "delete_doc", "rename_doc", "get_list")


def is_check(node: ast.AST) -> bool:
	"""True where code looks at the caller: a permission or role check, or the caller's own user."""
	if isinstance(node, ast.Attribute):
		return ast.unparse(node) == "frappe.session.user"
	if not isinstance(node, ast.Call):
		return False
	name = get_call_name(node)
	if name in ("only_for", "has_permission", "check_permission", "can_edit"):
		return True
	if get_keyword(node, "check_permission"):
		return True
	return name in CHECKED_BY_FRAPPE and not get_keyword(node, "ignore_permissions")


def is_stored_record_check(node: ast.AST) -> bool:
	"""A check that the browser's copy of `self` cannot pass by changing its own fields."""
	if not isinstance(node, ast.Call):
		return False
	name = get_call_name(node)
	if name == "only_for":
		return True
	if name == "check_permission":
		return ast.unparse(node.func) != "self.check_permission"
	doc = get_keyword(node, "doc")
	return name == "has_permission" and doc is not None and ast.unparse(doc) != "self"


def get_unchecked(source: AppSource) -> list[str]:
	unchecked = []
	for module, name, function in source.get_whitelisted():
		decorator = get_decorator(function, "whitelist")
		if isinstance(decorator, ast.Call) and get_keyword(decorator, "allow_guest"):
			continue
		is_method = function.args.args[:1] and function.args.args[0].arg == "self"
		if not source.reaches(module, function, is_stored_record_check if is_method else is_check):
			unchecked.append(name)
	return unchecked


# Modules that may sign a user in without a password, by dotted name, with why.
MAY_SIGN_IN = {
	"campit.setup.demo": "The sample logins of a demo site (test_sample_data.py proves it works only there).",
}


def uses_login_as(source: AppSource) -> list[str]:
	return [
		module
		for module, tree in source.trees.items()
		if any(
			isinstance(node, ast.Attribute | ast.Name) and get_call_name(node) == "login_as"
			for node in ast.walk(tree)
		)
	]


class TestCallerChecks(UnitTestCase):
	def test_every_whitelisted_function_checks_the_caller(self):
		unchecked = [name for name in get_unchecked(get_app_source()) if name not in NO_CHECK_NEEDED]
		self.assertEqual(
			unchecked,
			[],
			"Check the caller. A method of a document checks the stored record: "
			'frappe.get_doc(self.doctype, self.name).check_permission("write")',
		)

	def test_no_code_uses_login_as(self):
		"""It signs in with no password and no second factor."""
		self.assertEqual(uses_login_as(get_app_source()), list(MAY_SIGN_IN))
		source = AppSource({"campit.a": "frappe.local.login_manager.login_as(email)"})
		self.assertEqual(uses_login_as(source), ["campit.a"])

	def test_an_unchecked_function_or_method_is_found(self):
		source = AppSource(
			{
				"campit.api": """
@frappe.whitelist(methods=["GET"])
def open_read(name: str):
	return frappe.get_doc("Cmp Person", name).as_dict()

@frappe.whitelist(methods=["POST"])
def forced_write(name: str):
	frappe.get_doc("Cmp Person", name).save(ignore_permissions=True)

class CmpCabin(Document):
	@frappe.whitelist(methods=["POST"])
	def fill(self):
		self.check_permission("write")
		self.db_set("capacity", 0)
"""
			}
		)
		self.assertEqual(
			get_unchecked(source),
			["campit.api.open_read", "campit.api.forced_write", "campit.api.CmpCabin.fill"],
		)

	def test_a_checked_function_or_method_passes(self):
		source = AppSource(
			{
				"campit.api": """
@frappe.whitelist(methods=["GET"])
def people():
	require_office()

def require_office():
	frappe.only_for("Camp Manager")

class CmpCabin(Document):
	@frappe.whitelist(methods=["POST"])
	def fill(self):
		frappe.get_doc(self.doctype, self.name).check_permission("write")
"""
			}
		)
		self.assertEqual(get_unchecked(source), [])
