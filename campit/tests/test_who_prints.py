# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may print each paper with campers on it.

Frappe opens a print format to whoever reads the record, and takes any format with any record. So each way to a print is
tried as each role: as a page, as a PDF, many at once, and the function that the format calls.
"""

from unittest.mock import patch

import frappe
from frappe.utils.jinja import get_jinja_hooks
from frappe.utils.print_format import download_multi_pdf, download_pdf
from frappe.www.printview import get_html_and_style

from campit.cmp_camp.kitchen import get_kitchen
from campit.cmp_camp.prints import (
	get_camp_packet,
	get_camp_pickup_sheet,
	get_camp_roster,
	get_camp_schedule,
)
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.sheets import get_camp_health_sheets, get_camp_mar_sheets
from campit.cmp_staff.duty import DIRECTOR, NURSE
from campit.tests.people import make_user
from campit.tests.reads import REFUSED, answer
from campit.tests.shipped import get_shipped
from campit.tests.test_arrive import GateTestCase

SAFEGUARDING = "child safety"
SESSION = "Cmp Session"
# Each print of a camp week: what it calls, and who may print it.
WEEK_PRINTS = {
	"Camp Kitchen Sheet": (lambda _doctype, _name: get_kitchen(), {DIRECTOR, NURSE}),
	"Camp Cabin Roster": (get_camp_roster, {DIRECTOR, NURSE}),
	"Camp Daily Schedule": (get_camp_schedule, {DIRECTOR, NURSE, SAFEGUARDING}),
	"Camp Pickup Sheet": (get_camp_pickup_sheet, {DIRECTOR}),
	"Camp Session Packet": (get_camp_packet, {DIRECTOR}),
}
# Those of the nurse, for the camp week and for a record of its own: {name: (function, that record)}.
HEALTH_PRINTS = {
	"Camp Health Sheet": (get_camp_health_sheets, "Cmp Health Profile"),
	"Camp MAR Sheet": (get_camp_mar_sheets, "Cmp Medication"),
}
# These are about one form or one bill, and say nothing that their record does not say.
OTHER_PRINTS = {"Camp Family Statement", "Camp Organization Statement", "Camp Signed Form"}


class TestWhoPrints(GateTestCase):
	def setUp(self):
		super().setUp()
		for name in ("form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		# The programs that make a PDF are not on every test server.
		self.enterContext(patch("frappe.utils.print_utils.resolve_pdf_generator", return_value="wkhtmltopdf"))
		self.pages = []
		self.enterContext(patch("frappe.utils.pdf.get_pdf", side_effect=self.keep_page))
		self.readers = {
			**self.users,
			SAFEGUARDING: self.make_reader("Camp Safeguarding"),
			"finance": make_user("Camp Treasurer"),
			"a system manager": self.make_reader("System Manager"),
			"a guest": "Guest",
		}

	def keep_page(self, html: str, _options=None, output=None, **_values):
		self.pages.append(html)
		return output or html

	def make_reader(self, role: str) -> str:
		user = make_user("Camp Family")
		frappe.get_doc("User", user).add_roles(role)
		return user

	def get_ways(self, doctype: str, name: str, print_format: str, method) -> dict:
		names = frappe.as_json([name])
		return {
			"a page": lambda: get_html_and_style(doctype, name, print_format=print_format),
			"a PDF": lambda: download_pdf(doctype, name, format=print_format),
			"many at once": lambda: download_multi_pdf(doctype, names, format=print_format),
			"the function": lambda: method(doctype, name),
		}

	def assert_printed_by(self, readers: set[str], doctype: str, name: str, print_format: str, method):
		for way, call in self.get_ways(doctype, name, print_format, method).items():
			with self.subTest(print_format, way=way):
				self.assertEqual({who for who in self.readers if self.prints(who, way, call)}, readers)

	def prints(self, who: str, way: str, call) -> bool:
		self.pages.clear()
		with self.set_user(self.readers[who]):
			try:
				answer(call)
			# Frappe wraps the refusal of the function in an error of the print format.
			except (*REFUSED, frappe.ValidationError):
				self.assertEqual(self.pages, [])
				return False
			finally:
				frappe.clear_messages()
		# Of many at once Frappe leaves out what fails, and goes on.
		return bool(self.pages) or way in ("a page", "the function")

	def test_the_camp_week(self):
		for print_format, (method, readers) in WEEK_PRINTS.items():
			self.assert_printed_by(readers, SESSION, self.week.name, print_format, method)

	def test_the_nurse(self):
		records = {
			"Cmp Health Profile": make_profile(self.ben.name, conditions="Zebrafish").name,
			"Cmp Medication": make_medication(self.ben.name).name,
			SESSION: self.week.name,
		}
		for print_format, (method, doctype) in HEALTH_PRINTS.items():
			for shown in (doctype, SESSION):
				self.assert_printed_by({NURSE}, shown, records[shown], print_format, method)
		self.set_switch("enable_health_center", 0)
		self.assert_printed_by({NURSE}, SESSION, self.week.name, "Camp Health Sheet", get_camp_health_sheets)
		for way, call in self.get_ways(
			SESSION, self.week.name, "Camp MAR Sheet", get_camp_mar_sheets
		).items():
			with self.subTest(way):
				self.assertFalse(self.prints(NURSE, way, call))

	def test_every_print_is_here(self):
		shipped = {record["name"] for record in get_shipped("Print Format")}
		self.assertEqual(shipped, {*WEEK_PRINTS, *HEALTH_PRINTS, *OTHER_PRINTS})

	def test_a_format_with_another_record(self):
		"""Frappe does not ask for which record a format was made."""
		methods = {method for method, _readers in WEEK_PRINTS.values()} | {
			method for method, _doctype in HEALTH_PRINTS.values()
		}
		reader = self.make_reader("Camp Manager")
		frappe.get_doc("User", reader).add_roles("Camp Health")
		for method in methods - {WEEK_PRINTS["Camp Kitchen Sheet"][0]}:
			with self.subTest(method.__name__), self.set_user(reader):
				self.assertRaisesRegex(
					frappe.ValidationError, "Open the camp week", method, "Cmp Registration", self.bens.name
				)

	def test_the_function_of_a_format_is_no_api(self):
		methods, _filters = get_jinja_hooks()
		for name, method in methods.items():
			if (method.__module__ or "").startswith("campit."):
				with self.subTest(name):
					self.assertNotIn(method, frappe.whitelisted)
