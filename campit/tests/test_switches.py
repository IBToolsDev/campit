# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each switch of Cmp Settings with the tools that it hides. A change that adds a tool adds it here."""

import frappe
from frappe.boot import get_module_sidebars
from frappe.tests import IntegrationTestCase

from campit.navigation import SWITCHED_CARDS, SWITCHED_LINKS, extend_bootinfo, get_desktop_page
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

	def get_links(self, user: str) -> tuple[set[str], set[str]]:
		"""(what the sidebars of *user* link to, which of all reports the search still finds)."""
		reports = {report["name"]: {"ref_doctype": report["ref_doctype"]} for report in get_shipped("Report")}
		with self.set_user(user):
			bootinfo = frappe._dict(
				module_sidebars=get_module_sidebars(),
				user=frappe.get_user().load_user(),
				allowed_reports=reports,
			)
			extend_bootinfo(bootinfo)
		links = {
			item["link_to"] for sidebar in bootinfo.module_sidebars.values() for item in sidebar["items"]
		}
		return links, set(bootinfo.allowed_reports)

	def set_switch(self, switch: str, value: int) -> None:
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		frappe.db.set_single_value("Cmp Settings", switch, value)
		frappe.clear_document_cache("Cmp Settings")

	def test_a_switch_that_is_off_hides_its_links(self):
		shipped = {item.get("link_to") for sidebar in get_shipped("Sidebar") for item in sidebar["items"]}
		reports = {report["name"] for report in get_shipped("Report")}
		users = [make_user("Camp Office"), make_user("Camp Nurse")]
		for switch, links in SWITCHED_LINKS.items():
			links = set(links)
			self.assertLessEqual(links, shipped, "No sidebar has it")
			for value in (0, 1):
				self.set_switch(switch, value)
				[office, nurse] = map(self.get_links, users)
				with self.subTest(switch=switch, value=value):
					self.assertEqual((office[0] | nurse[0]) & links, links if value else set())
					self.assertEqual(nurse[1] & links, links & reports if value else set())

	def get_tools(self, workspace: str, user: str) -> tuple[set[str], set[str]]:
		"""(the number cards, what the shortcuts link to) of *workspace*, as its page asks for them."""
		page = {"name": workspace, "title": workspace, "public": 1}
		with self.set_user(user):
			found = get_desktop_page(frappe.as_json(page))
		return (
			{row.get("number_card_name") for row in found["number_cards"]["items"]},
			{row.get("link_to") for row in found["shortcuts"]["items"]},
		)

	def test_a_switch_that_is_off_hides_its_cards_and_shortcuts(self):
		nurse = make_user("Camp Nurse")
		[shipped] = [row for row in get_shipped("Workspace") if row["name"] == "Camp Health"]
		cards = {row["number_card_name"] for row in shipped["number_cards"]}
		links = {row["link_to"] for row in shipped["shortcuts"]}
		for switch, hidden in SWITCHED_CARDS.items():
			self.assertLessEqual(set(hidden), cards, "The workspace has no such card")
			for value in (0, 1):
				self.set_switch(switch, value)
				gone = (set(), set()) if value else (set(hidden), set(SWITCHED_LINKS[switch]))
				with self.subTest(switch=switch, value=value):
					self.assertEqual(self.get_tools("Camp Health", nurse), (cards - gone[0], links - gone[1]))

	def test_the_page_of_a_workspace_asks_campit(self):
		[*_others, method] = frappe.get_hooks("override_whitelisted_methods")[
			"frappe.desk.desktop.get_desktop_page"
		]
		self.assertEqual(frappe.get_attr(method), get_desktop_page)
