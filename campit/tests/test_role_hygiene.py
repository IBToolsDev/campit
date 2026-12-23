# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may hold a permission row, and that a desk role can pick what its forms link to."""

from frappe.tests import UnitTestCase

from campit.tests.shipped import get_doctypes, get_records

DESK_ROLES = ("Camp Manager", "Camp Finance", "Camp Health", "Camp Safeguarding")
# Camp Gate, Camp Staff and Camp User read and write only through CampIT methods, which check the caller.
ROW_ROLES = (*DESK_ROLES, "System Manager")


def get_refused_roles(record: dict) -> list[str]:
	"""The roles that a permission or role row of *record* names and may not."""
	if record["doctype"] == "Role Profile":
		return [row["role"] for row in record.get("roles", []) if not row["role"].startswith("Camp ")]
	rows = [*record.get("permissions", []), *record.get("roles", [])]
	if record["doctype"] in ("Custom DocPerm", "DocPerm"):
		rows.append(record)
	return sorted({row["role"] for row in rows if row.get("role") not in (None, *ROW_ROLES)})


def get_unpickable_links(doctypes: dict[str, dict]) -> list[str]:
	"""Links that a role may fill in on a form, to a CampIT doctype that it may neither read nor select."""
	found = []
	for name, data in doctypes.items():
		if data.get("istable"):
			continue
		fields = list(data["fields"])
		for table in (field for field in data["fields"] if field["fieldtype"].startswith("Table")):
			fields += doctypes.get(table["options"], {}).get("fields", [])
		links = [
			field
			for field in fields
			if field["fieldtype"] == "Link"
			and field["options"] in doctypes
			and not any(field.get(flag) for flag in ("hidden", "read_only", "fetch_from"))
		]
		for row in data.get("permissions", []):
			if not (row.get("write") or row.get("create")) or row.get("permlevel"):
				continue
			for link in links:
				target = doctypes[link["options"]].get("permissions", [])
				if not any(
					other["role"] == row["role"] and (other.get("read") or other.get("select"))
					for other in target
				):
					found.append(f"{row['role']}: {name}.{link['fieldname']}")
	return found


class TestRoles(UnitTestCase):
	def test_only_the_desk_roles_hold_rows_and_a_profile_gives_only_camp_roles(self):
		refused = {path: roles for path, record in get_records() if (roles := get_refused_roles(record))}
		self.assertEqual(refused, {})

	def test_a_row_of_an_app_role_or_of_another_app_is_refused(self):
		for role in ("Camp User", "Camp Staff", "Camp Gate", "Church Manager", "All", "Guest", "Desk User"):
			for record in (
				{"doctype": "DocType", "permissions": [{"role": role, "read": 1}]},
				{"doctype": "Report", "roles": [{"role": role}]},
				{"doctype": "Custom DocPerm", "role": role},
			):
				with self.subTest(role=role, doctype=record["doctype"]):
					self.assertEqual(get_refused_roles(record), [role])
		profile = {"doctype": "Role Profile", "roles": [{"role": "Camp User"}, {"role": "Church User"}]}
		self.assertEqual(get_refused_roles(profile), ["Church User"])

	def test_a_role_can_pick_what_its_forms_link_to(self):
		self.assertEqual(get_unpickable_links(get_doctypes()), [], "Give the role read or select")

	def test_a_link_that_a_role_cannot_pick_is_found(self):
		link = {"fieldname": "person", "fieldtype": "Link", "options": "Cmp Person"}
		doctypes = {
			"Cmp Person": {"fields": [], "permissions": [{"role": "Camp Manager", "read": 1}]},
			"Cmp Row": {"istable": 1, "fields": [link]},
			"Cmp Visit": {
				"fields": [{"fieldname": "rows", "fieldtype": "Table", "options": "Cmp Row"}],
				"permissions": [{"role": "Camp Health", "write": 1}, {"role": "Camp Manager", "write": 1}],
			},
		}
		self.assertEqual(get_unpickable_links(doctypes), ["Camp Health: Cmp Visit.person"])
