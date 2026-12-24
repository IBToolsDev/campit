# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Nobody but Camp Manager reads a staff check or its file, whichever way of Frappe they try."""

from unittest.mock import patch

import frappe
from frappe import client
from frappe.core.doctype.file.utils import find_file_by_url
from frappe.desk.form.linked_with import get as get_linked
from frappe.desk.form.load import getdoc
from frappe.desk.form.save import savedocs
from frappe.tests import IntegrationTestCase
from frappe.utils.global_search import search
from frappe.utils.response import download_private_file
from werkzeug.exceptions import Forbidden

from campit.cmp_staff import clearance
from campit.cmp_staff.doctype.cmp_background_check.cmp_background_check import CmpBackgroundCheck
from campit.cmp_staff.doctype.cmp_background_check.test_cmp_background_check import CHECK, make_check
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import make_type
from campit.connections import get_open_count
from campit.tests.people import make_household, make_person, make_user
from campit.tests.reads import REFUSED, answer, get_chart, get_reads, request

FACT = "Wombatrecord"


class TestPrivacy(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		"""Once for all tests: Frappe refuses more than 60 new users in an hour."""
		super().setUpClass()
		cls.counselor, cls.parent = make_user("Camp Counselor"), make_user("Camp Family")
		cls.person = make_person("Micah", 20, user=cls.counselor)
		mother = make_person("Ruth", 45, user=cls.parent)
		make_household("Testfamily", {mother.name: "Adult", cls.person.name: "Child"})
		cls.type = make_type().name
		cls.check = make_check(cls.person.name, cls.type, "Not Cleared", provider=FACT, notes=FACT)
		cls.check.reload().update({"status": "Expired"}).save()

		admin, safeguarding = make_user("Camp Family"), make_user("Camp Family")
		frappe.get_doc("User", admin).add_roles("System Manager")
		frappe.get_doc("User", safeguarding).add_roles("Camp Safeguarding")
		cls.manager = make_user("Camp Office")
		# Everyone who must not read. The System Manager has no role of the office.
		cls.others = {
			"Camp Finance": make_user("Camp Treasurer"),
			"Camp Health": make_user("Camp Nurse"),
			"Camp Safeguarding": safeguarding,
			"Camp Gate": make_user("Camp Gate Volunteer"),
			"the person": cls.counselor,
			"their parent": cls.parent,
			"guest": "Guest",
			"System Manager": admin,
		}

	def setUp(self):
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))

	def get_reads(self) -> dict:
		return get_reads(CHECK, self.check.name, "status", self.person.name)

	def try_to(self, call):
		try:
			return call()
		except REFUSED:
			return None

	def test_every_way_is_refused(self):
		for role, user in self.others.items():
			for way, read in self.get_reads().items():
				with self.subTest(role=role, way=way), self.set_user(user):
					self.assertRaises(REFUSED, answer, read)
			with self.subTest(role=role, way="heatmap"), self.set_user(user):
				heatmap = {"chart_type": "Count", "type": "Heatmap"}
				self.assertRaises((*REFUSED, TypeError), get_chart, CHECK, self.person.name, **heatmap)

	def test_the_office_can_read_but_not_take_it_out(self):
		"""Each way that is refused above works, so it was refused for its user."""
		reads = self.get_reads()
		# It needs a web server.
		reads.pop("PDF")
		with self.set_user(self.manager):
			for way in ("export", "data export"):
				with self.subTest(way):
					self.assertRaises(REFUSED, answer, reads.pop(way))
			for way, read in reads.items():
				with self.subTest(way):
					self.assertTrue(answer(read))
			for right in ("share", "export", "import", "email", "delete", "print"):
				with self.subTest(right):
					self.assertFalse(frappe.has_permission(CHECK, right, self.check.name))

	def test_no_way_of_writing_is_open(self):
		values = {"doctype": CHECK, "person": self.person.name, "check_type": self.type}
		name = self.check.name
		for role, user in self.others.items():
			ways = {
				"insert": lambda: client.insert(values),
				"set_value": lambda: client.set_value(CHECK, name, "status", "Cleared"),
				"delete": lambda: client.delete(CHECK, name),
				"resource": lambda: request("PUT", f"/resource/{CHECK}/{name}", status="Cleared"),
				"savedocs": lambda: savedocs(frappe.as_json(self.check.as_dict()), "Save"),
			}
			for way, write in ways.items():
				with self.subTest(role=role, way=way), self.set_user(user):
					self.assertRaises(REFUSED, answer, write)

	def test_the_file_opens_only_for_the_office(self):
		attached = {"attached_to_doctype": CHECK, "attached_to_name": self.check.name}
		file = {"doctype": "File", "file_name": "report.txt", "content": FACT, "is_private": 1, **attached}
		file = frappe.get_doc(file).insert()
		self.check.reload().update({"report": file.file_url}).save()
		with self.set_user(self.manager):
			self.assertTrue(frappe.has_permission("File", "read", file))
			frappe.local.form_dict = frappe._dict()
			self.assertTrue(find_file_by_url(file.file_url))
		for role, user in self.others.items():
			with self.subTest(role), self.set_user(user):
				self.assertFalse(frappe.has_permission("File", "read", file))
				self.assertNotIn(file.name, answer(lambda: self.try_to(lambda: client.get_list("File"))))
				self.assertRaises(REFUSED, request, "GET", f"/resource/File/{file.name}")
				frappe.local.form_dict = frappe._dict()
				self.assertRaises(Forbidden, download_private_file, file.file_url)

	def test_nothing_tells_that_there_is_a_check(self):
		for role, user in self.others.items():
			with self.subTest(role), self.set_user(user):
				self.assertEqual(search(FACT), [])
				comments = {"doctype": "Comment", "fields": ["content"], "limit_page_length": 0}
				found = {
					"linked records": lambda: get_linked("Cmp Person", self.person.name),
					"person": lambda: getdoc("Cmp Person", self.person.name),
					"connections": lambda: get_open_count("Cmp Person", self.person.name),
					"comments": lambda: client.get_list(**comments),
				}
				for where, read in found.items():
					text = answer(lambda read=read: self.try_to(read))
					for word in (FACT, CHECK, "Staff Check", self.check.name, "Not Cleared"):
						self.assertNotIn(word, text, where)

	def test_the_linked_records_of_a_type_and_a_person_leave_it_out_for_the_office_too(self):
		"""Frappe asks no right for this list."""
		with self.set_user(self.manager):
			self.assertNotIn(self.check.name, answer(lambda: get_linked("Cmp Person", self.person.name)))

	def test_an_open_check_is_written_down(self):
		with self.set_user(self.manager):
			frappe.get_doc(CHECK, self.check.name).add_viewed(force=True)
		self.assertTrue(
			frappe.db.exists("View Log", {"reference_name": self.check.name, "viewed_by": self.manager})
		)

	def test_no_method_of_the_clearance_is_open_to_the_browser(self):
		for name in ("get_required_types", "get_check_states", "is_cleared", "get_cleared", "expire_checks"):
			with self.subTest(name):
				self.assertNotIn(getattr(clearance, name), frappe.whitelisted)

	def test_an_error_keeps_no_fact(self):
		check = frappe.get_doc(CHECK, self.check.name)
		error = RuntimeError(f"{FACT} of {self.person.full_name}")
		with patch.object(CmpBackgroundCheck, "refuse_impossible_dates", side_effect=error):
			try:
				check.save()
			except RuntimeError:
				traceback = frappe.get_traceback(with_context=True)
		self.assertIn(FACT, traceback)
		for text in (
			traceback,
			f'File "campit/cmp_staff/clearance.py", line 10, in remind\nstatus = "{FACT}"',
			f'File "document.py", line 10, in save\n{{"doctype": "{CHECK}", "notes": "{FACT}"}}',
		):
			with self.subTest(text[-60:]):
				log = frappe.log_error(title=FACT, message=text).reload()
				self.assertNotIn(FACT, frappe.as_json(log.as_dict()))
				self.assertIn("line", log.error)
