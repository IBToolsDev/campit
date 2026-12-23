# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each switch of Cmp Settings with the tools that it hides. A change that adds a tool adds it here."""

import frappe
from frappe.tests import IntegrationTestCase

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
