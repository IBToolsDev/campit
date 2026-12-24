# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each switch of Cmp Settings with the tools that it hides. A change that adds a tool adds it here."""

import frappe
from frappe.boot import get_module_sidebars
from frappe.tests import IntegrationTestCase

from campit.navigation import SWITCHED_LINKS, extend_bootinfo
from campit.tests.people import make_user
from campit.tests.shipped import get_shipped

# {switch: fields that only show while it is on}, each as "DocType.fieldname".
HIDDEN_FIELDS = {
	"payment_mode": (
		"Cmp Settings.payment_gateway",
		"Cmp Settings.balance_due_days_before",
		"Cmp Settings.gl_code_registration",
	),
	"enable_health_center": (
		"Cmp Settings.breakfast_time",
		"Cmp Settings.lunch_time",
		"Cmp Settings.dinner_time",
		"Cmp Settings.bedtime_time",
	),
	"enable_staff_hiring": (),
	"enable_decisions": (),
	"security_codes": (),
	"allow_family_accounts": (),
}


def get_section(meta, fieldname: str):
	"""The Section Break above *fieldname*, or None."""
	sections = []
	for field in meta.fields:
		if field.fieldtype == "Section Break":
			sections.append(field)
		if field.fieldname == fieldname:
			return sections[-1] if sections else None


class TestSwitches(IntegrationTestCase):
	def test_every_switch_is_in_the_list(self):
		meta = frappe.get_meta("Cmp Settings")
		switches = [
			field.fieldname
			for field in meta.fields
			if field.fieldtype in ("Check", "Select")
			and get_section(meta, field.fieldname).fieldname == "switches_section"
		]
		self.assertCountEqual(switches, HIDDEN_FIELDS)

	def test_a_switch_that_is_off_hides_its_fields(self):
		for switch, fields in HIDDEN_FIELDS.items():
			for path in fields:
				doctype, fieldname = path.split(".")
				meta = frappe.get_meta(doctype)
				conditions = [meta.get_field(fieldname).depends_on, get_section(meta, fieldname).depends_on]
				with self.subTest(switch=switch, field=path):
					self.assertTrue(any(switch in (condition or "") for condition in conditions))

	def get_links(self, user: str) -> set[str]:
		"""What the sidebars of *user* link to."""
		with self.set_user(user):
			bootinfo = frappe._dict(module_sidebars=get_module_sidebars(), user=frappe.get_user().load_user())
			extend_bootinfo(bootinfo)
		return {item["link_to"] for sidebar in bootinfo.module_sidebars.values() for item in sidebar["items"]}

	def test_a_switch_that_is_off_hides_its_links(self):
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		shipped = {item.get("link_to") for sidebar in get_shipped("Sidebar") for item in sidebar["items"]}
		users = [make_user("Camp Office"), make_user("Camp Nurse")]
		for switch, links in SWITCHED_LINKS.items():
			self.assertLessEqual(set(links), shipped, "No sidebar has it")
			for value in (0, 1):
				frappe.db.set_single_value("Cmp Settings", switch, value)
				frappe.clear_document_cache("Cmp Settings")
				found = set.union(*map(self.get_links, users))
				with self.subTest(switch=switch, value=value):
					self.assertEqual(found & set(links), set(links) if value else set())
