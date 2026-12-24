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
			except (*REFUSED, frappe.PrintFormatError):
				self.assertEqual(self.pages, [])
				return False
			finally:
				frappe.clear_messages()
		# Of many at once Frappe leaves out what fails, and goes on.
		return bool(self.pages) or way in ("a page", "the function")

	def test_the_camp_week(self):
		for print_format, (method, readers) in WEEK_PRINTS.items():
			self.assert_printed_by(readers, SESSION, self.week.name, print_format, method)

	def test_every_print_is_here(self):
		shipped = {record["name"] for record in get_shipped("Print Format")}
		self.assertEqual(shipped, {*WEEK_PRINTS, *OTHER_PRINTS})

	def test_a_format_with_another_record(self):
		"""Frappe does not ask for which record a format was made."""
		for print_format, (method, _readers) in WEEK_PRINTS.items():
			if print_format == "Camp Kitchen Sheet":
				continue
			with self.subTest(print_format), self.set_user(self.users[DIRECTOR]):
				self.assertRaisesRegex(
					frappe.ValidationError, "Open the camp week", method, "Cmp Registration", self.bens.name
				)

	def test_the_function_of_a_format_is_no_api(self):
		methods, _filters = get_jinja_hooks()
		for name, method in methods.items():
			if (method.__module__ or "").startswith("campit."):
				with self.subTest(name):
					self.assertNotIn(method, frappe.whitelisted)
