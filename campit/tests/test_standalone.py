# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""CampIT works on a site with only Frappe and Payments.

A camp may add another IBTools app, and CampIT may then connect to it through a hook that the other app
declares. CampIT code never imports that app or names one of its functions.
"""

import ast
import re
from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

APP_DIR = Path(frappe.get_app_path("campit"))
OTHER_APPS = ("agencyit", "bibleit", "churchit", "evangelizeit", "ibit", "missionsit", "schoolit")
# A dotted path such as "churchit.utils.get_name", which a hook or frappe.get_attr would import.
DOTTED_PATH = re.compile(rf"^({'|'.join(OTHER_APPS)})(\.\w+)+$")


def get_other_apps_used(source: str) -> list[str]:
	"""The modules and dotted paths of other IBTools apps that *source*, Python code, imports or names."""
	names = []
	for node in ast.walk(ast.parse(source)):
		if isinstance(node, ast.Import):
			names += [alias.name for alias in node.names]
		elif isinstance(node, ast.ImportFrom) and not node.level:
			names.append(node.module)
		elif isinstance(node, ast.Constant) and isinstance(node.value, str) and DOTTED_PATH.match(node.value):
			names.append(node.value)
	return [name for name in names if name.split(".")[0] in OTHER_APPS]


class TestStandaloneCode(UnitTestCase):
	def test_no_code_uses_another_ibtools_app(self):
		used = {
			str(path.relative_to(APP_DIR)): names
			for path in APP_DIR.rglob("*.py")
			if (names := get_other_apps_used(path.read_text()))
		}
		self.assertEqual(used, {}, "CampIT must work without these apps. Connect through a hook instead.")

	def test_the_check_finds_each_way_to_use_another_app(self):
		for source in (
			"import churchit",
			"import churchit.utils as utils",
			"from missionsit import hooks",
			"def get():\n\tfrom churchit.contacts import primary_email",
			"frappe.get_attr('churchit.utils.get_name')",
			"doc_events = {'User': {'validate': 'evangelizeit.member.check'}}",
		):
			with self.subTest(source=source):
				self.assertTrue(get_other_apps_used(source))

	def test_the_check_allows_other_code(self):
		for source in (
			"from . import churchit",
			"import campit.tests",
			"frappe.get_hooks('ibt_people_provider')",
			"title = 'Works with churchit.'",
		):
			with self.subTest(source=source):
				self.assertEqual(get_other_apps_used(source), [])


class TestInstall(IntegrationTestCase):
	def test_payments_is_installed_before_campit(self):
		apps = frappe.get_installed_apps()
		self.assertLess(apps.index("payments"), apps.index("campit"))

	def test_every_module_is_on_the_site(self):
		modules = frappe.get_module_list("campit")
		self.assertTrue(modules)
		on_site = frappe.get_all("Module Def", filters={"app_name": "campit"}, pluck="name")
		self.assertCountEqual(on_site, modules)
