# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each sealed doctype that exists keeps the rules of campit/sealed.py."""

import re

from frappe.modules import load_doctype_module
from frappe.tests import UnitTestCase

from campit.sealed import SEALED_DOCTYPES
from campit.tests.shipped import APP_DIR, get_doctypes, get_shipped

# The Health Sheet and the MAR Sheet need no right to print: it would print a whole list too.
REFUSED_RIGHTS = ("share", "export", "import", "print", "email", "delete")
# More people read them, but nothing else tells of them either.
QUIET_DOCTYPES = ("Cmp Check In", "Cmp Decision")


def get_row_problems(name: str, row: dict) -> list[str]:
	role = row["role"]
	if role not in SEALED_DOCTYPES[name]:
		return [f"{role} may hold no row"]
	return [f"{role} may not {right}" for right in REFUSED_RIGHTS if row.get(right)]


def get_problems(name: str, data: dict) -> list[str]:
	problems = [problem for row in data.get("permissions", []) for problem in get_row_problems(name, row)]
	if not data.get("istable") and not data.get("track_views"):
		problems.append("turn Track Views on")
	for flag in ("track_changes", "allow_import", "has_web_view", "make_attachments_public"):
		if data.get(flag):
			problems.append(f"turn {flag} off")
	problems += [
		f"take {field['fieldname']} out of global search"
		for field in data.get("fields", [])
		if field.get("in_global_search")
	]
	return problems


def get_dashboard_leaks(source: str) -> list[str]:
	"""The sealed doctypes that *source*, a dashboard or a doctype's links, puts on a form's connections."""
	return [name for name in SEALED_DOCTYPES if re.search(rf"""["']{name}["']""", source)]


class TestSealedDoctypes(UnitTestCase):
	def test_each_sealed_doctype_keeps_the_rules(self):
		found = {
			name: problems
			for name, data in get_doctypes().items()
			if name in SEALED_DOCTYPES and (problems := get_problems(name, data))
		}
		self.assertEqual(found, {})

	def test_no_web_form_and_no_dashboard_shows_a_sealed_doctype(self):
		forms = [form["name"] for form in get_shipped("Web Form") if form.get("doc_type") in SEALED_DOCTYPES]
		self.assertEqual(forms, [])
		sources = {path.name: path.read_text() for path in APP_DIR.glob("*/doctype/*/*_dashboard.py")}
		sources |= {
			name: str(data.get("links", []))
			for name, data in get_doctypes().items()
			if name not in SEALED_DOCTYPES
		}
		leaks = {where: names for where, source in sources.items() if (names := get_dashboard_leaks(source))}
		self.assertEqual(leaks, {}, "A dashboard tells how many health or incident records a person has")

	def test_no_list_of_linked_records_counts_a_sealed_doctype(self):
		"""Frappe tells everyone who can open a person how many records hang on it, also the hidden ones."""
		counted = [
			name
			for name, data in get_doctypes().items()
			if name in SEALED_DOCTYPES
			and not data.get("istable")
			and not getattr(load_doctype_module(name), "exclude_from_linked_with", False)
		]
		self.assertEqual(counted, [], "Write exclude_from_linked_with = True into the module of the doctype")

	def test_who_was_at_camp_and_what_somebody_decided_is_as_quiet(self):
		doctypes = get_doctypes()
		for name in QUIET_DOCTYPES:
			with self.subTest(name):
				rules = {**doctypes[name], "permissions": [], "track_views": 1}
				self.assertEqual(get_problems(name, rules), [])
				self.assertTrue(load_doctype_module(name).exclude_from_linked_with)

		dashboards = [path.read_text() for path in APP_DIR.glob("*/doctype/*/*_dashboard.py")]
		dashboards += [str(data.get("links", [])) for data in doctypes.values()]
		self.assertEqual([text for text in dashboards if "Cmp Decision" in text], [])

	def test_a_breach_is_found(self):
		data = {
			"track_changes": 1,
			"allow_import": 1,
			"fields": [{"fieldname": "allergies", "in_global_search": 1}],
			"permissions": [
				{"role": "Camp Health", "read": 1, "print": 1, "export": 1, "delete": 1},
				{"role": "System Manager", "read": 1},
				{"role": "Camp Manager", "read": 1},
			],
		}
		self.assertEqual(
			get_problems("Cmp Health Visit", data),
			[
				"Camp Health may not export",
				"Camp Health may not print",
				"Camp Health may not delete",
				"System Manager may hold no row",
				"Camp Manager may hold no row",
				"turn Track Views on",
				"turn track_changes off",
				"turn allow_import off",
				"take allergies out of global search",
			],
		)
		self.assertEqual(get_dashboard_leaks('{"items": ["Cmp Medication"]}'), ["Cmp Medication"])

	def test_a_sound_health_profile_passes(self):
		row = {"role": "Camp Health", "read": 1, "write": 1, "create": 1, "report": 1}
		self.assertEqual(get_problems("Cmp Health Profile", {"track_views": 1, "permissions": [row]}), [])
