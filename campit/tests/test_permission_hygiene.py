# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Permission rules that fail with no error: hook pairs, change tracking, public attachments and who sees money."""

from frappe.tests import UnitTestCase

from campit import hooks
from campit.tests.shipped import get_doctypes

# People, registrations and money: who changed what must stay on record.
TRACKED_DOCTYPES = (
	"Cmp Person",
	"Cmp Household",
	"Cmp Authorized Pickup",
	"Cmp Registration",
	"Cmp Payment",
)
# The logo, which guests see.
PUBLIC_ATTACHMENTS = ("Cmp Settings",)
# Only these see what a family pays, and that a family asked for help.
MONEY_ROLES = {"Camp Manager", "Camp Finance"}
# What everyone sees: the prices of a camp week, and the settings of the camp.
OPEN_PRICES = ("Cmp Session", "Cmp Settings")


def get_one_sided_hooks(has_permission: dict, query_conditions: dict) -> list[str]:
	"""Doctypes with one permission hook and not the other: opening and listing then disagree."""
	return sorted(set(has_permission) ^ set(query_conditions))


def get_problems(name: str, data: dict) -> list[str]:
	problems = []
	if name in TRACKED_DOCTYPES and not data.get("track_changes"):
		problems.append("turn Track Changes on")
	if name not in PUBLIC_ATTACHMENTS and data.get("make_attachments_public"):
		problems.append("keep attachments private")
	# Frappe then shows the form of a new one, but with no field to type in and no Save.
	problems += [
		f"let {row['role']} write what they may create"
		for row in data.get("permissions", [])
		if row.get("create") and not row.get("write")
	]
	return problems


def get_open_money(name: str, data: dict) -> list[str]:
	"""The money fields of a doctype that a role reads who has nothing to do with money."""
	if name in OPEN_PRICES:
		return []
	levels = {
		row.get("permlevel", 0) for row in data.get("permissions", []) if row["role"] not in MONEY_ROLES
	}
	return [
		field["fieldname"]
		for field in data["fields"]
		if "campit_paid" in field.get("depends_on", "") and field.get("permlevel", 0) in levels
	]


def get_open_rows(data: dict, doctypes: dict[str, dict]) -> list[str]:
	"""The fields in the tables of a doctype with a lower level than their table. Frappe looks at each by itself."""
	return [
		f"{table['fieldname']}.{field['fieldname']}"
		for table in data["fields"]
		if table["fieldtype"] == "Table" and table.get("permlevel")
		for field in doctypes[table["options"]]["fields"]
		if field.get("permlevel", 0) < table["permlevel"]
	]


class TestPermissions(UnitTestCase):
	def test_the_two_permission_hooks_come_in_pairs(self):
		one_sided = get_one_sided_hooks(
			getattr(hooks, "has_permission", {}), getattr(hooks, "permission_query_conditions", {})
		)
		self.assertEqual(one_sided, [])
		self.assertEqual(
			get_one_sided_hooks({"Cmp Person": "a"}, {"Cmp Cabin": "b"}), ["Cmp Cabin", "Cmp Person"]
		)

	def test_changes_are_tracked_attachments_private_and_forms_open(self):
		found = {
			name: problems for name, data in get_doctypes().items() if (problems := get_problems(name, data))
		}
		self.assertEqual(found, {})

	def test_only_the_office_and_camp_finance_read_what_a_family_pays(self):
		found = {
			name: fields for name, data in get_doctypes().items() if (fields := get_open_money(name, data))
		}
		self.assertEqual(found, {}, "Give these fields permission level 1")

	def test_an_open_money_field_is_found(self):
		paid = "eval:frappe.boot.campit_paid"
		fields = [
			{"fieldname": "title"},
			{"fieldname": "amount_due", "depends_on": paid},
			{"fieldname": "price", "depends_on": paid, "permlevel": 1},
		]
		data = {"fields": fields, "permissions": [{"role": "Camp Manager"}, {"role": "Camp Health"}]}
		self.assertEqual(get_open_money("Cmp Registration", data), ["amount_due"])
		self.assertEqual(get_open_money("Cmp Session", data), [])
		data["permissions"].pop()
		self.assertEqual(get_open_money("Cmp Registration", data), [])

	def test_the_fields_of_a_table_have_the_level_of_the_table(self):
		doctypes = get_doctypes()
		found = {name: fields for name, data in doctypes.items() if (fields := get_open_rows(data, doctypes))}
		self.assertEqual(found, {})

		table = {"fieldname": "answers", "fieldtype": "Table", "options": "Cmp Answer", "permlevel": 2}
		rows = {"Cmp Answer": {"fields": [{"fieldname": "label", "permlevel": 2}, {"fieldname": "answer"}]}}
		self.assertEqual(get_open_rows({"fields": [table]}, rows), ["answers.answer"])

	def test_a_breach_is_found(self):
		self.assertEqual(get_problems("Cmp Person", {}), ["turn Track Changes on"])
		self.assertEqual(
			get_problems("Cmp Cabin", {"make_attachments_public": 1}), ["keep attachments private"]
		)
		self.assertEqual(get_problems("Cmp Settings", {"make_attachments_public": 1}), [])
		rows = [{"role": "Camp Finance", "create": 1, "write": 1}, {"role": "Camp Manager", "create": 1}]
		self.assertEqual(
			get_problems("Cmp Cabin", {"permissions": rows}), ["let Camp Manager write what they may create"]
		)
