# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each name that Campit ships is its own, so it never takes over a record of another app on the site."""

from frappe.tests import UnitTestCase

from campit.roles import APP_ROLES, DESK_ROLES, ROLE_PROFILES
from campit.tests.shipped import APP_DIR, get_records

PREFIXES = ("Cmp ", "Camp ", "camp-")
# Frappe names the dock and the Apps tile after the app.
APP_NAMED_DOCTYPES = ("Dock", "Desktop Icon")


def is_own_name(name: str) -> bool:
	return name == "Camp" or name.startswith(PREFIXES)


def get_foreign_names(record: dict) -> list[str]:
	"""The names of *record*, its dock entries included, that do not carry a Campit prefix."""
	doctype, name = record["doctype"], record.get("name") or ""
	names = [] if doctype in APP_NAMED_DOCTYPES and name.lower() == "campit" else [name]
	if doctype == "Dock":
		names += [entry.get("link_to") or "" for entry in record.get("items", [])]
	return [f"{doctype} {name!r}" for name in names if not is_own_name(name)]


class TestShippedNames(UnitTestCase):
	def test_every_shipped_record_has_a_campit_name(self):
		foreign = {path: names for path, record in get_records() if (names := get_foreign_names(record))}
		self.assertEqual(foreign, {}, f"Start each name with one of {PREFIXES}")

	def test_every_module_and_role_has_a_campit_name(self):
		modules = (APP_DIR / "modules.txt").read_text().splitlines()
		names = [*modules, *DESK_ROLES, *APP_ROLES, *ROLE_PROFILES]
		self.assertEqual([name for name in names if not is_own_name(name)], [])

	def test_a_name_that_churchit_or_missionsit_could_hold_is_refused(self):
		for doctype, name in (
			("DocType", "Cit Person"),
			("DocType", "Mit Trips Trip"),
			("Role", "Church Manager"),
			("Role Profile", "Missionary"),
			("Workspace", "Manual: Study"),
			("Sidebar", "Campus"),
			("Report", "Prayer List"),
			("Print Format", "Member QR Card"),
			("Page", "check-in"),
			("Email Template", "Giving Statement"),
			("Number Card", "Missionary"),
			("Dashboard Chart", "Giving by Fund"),
			("Custom Field", "Communication-send_key"),
			("Workspace", "campit"),
		):
			with self.subTest(name=name):
				self.assertTrue(get_foreign_names({"doctype": doctype, "name": name}))
		dock = {"doctype": "Dock", "name": "campit", "items": [{"link_to": "Camp"}, {"link_to": "People"}]}
		self.assertEqual(get_foreign_names(dock), ["Dock 'People'"])

	def test_campit_names_pass(self):
		for doctype, name in (
			("DocType", "Cmp Person"),
			("Workspace", "Camp"),
			("Workspace", "Camp Manual: Health"),
			("Page", "camp-setup"),
			("Dock", "campit"),
			("Desktop Icon", "Campit"),
		):
			with self.subTest(name=name):
				self.assertEqual(get_foreign_names({"doctype": doctype, "name": name}), [])
