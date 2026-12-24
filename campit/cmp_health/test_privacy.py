# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Nobody but Camp Health reads a health form or a medicine, whichever way of Frappe they try."""

from unittest.mock import patch

import frappe
from frappe import client
from frappe.desk.form.linked_with import get as get_linked
from frappe.desk.form.load import getdoc
from frappe.desk.form.save import savedocs
from frappe.desk.query_report import run
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request
from frappe.utils.error import log_error_snapshot
from frappe.utils.global_search import search

from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import CmpHealthProfile
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.review import review
from campit.tests.people import make_household, make_person, make_user
from campit.tests.reads import REFUSED, answer, get_chart, get_reads, request
from campit.tests.shipped import get_app_source, get_decorator

PROFILE, MEDICATION = "Cmp Health Profile", "Cmp Medication"
FACT, MEDICINE = "Zebrafishallergy", "Quokkamycin"


class PrivacyTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		"""Once for all tests: Frappe refuses more than 60 new users in an hour."""
		super().setUpClass()
		cls.parent = make_user("Camp Family")
		cls.child = make_person("Anna", 10)
		mother = make_person("Ruth", 40, user=cls.parent)
		make_household("Test", {mother.name: "Adult", cls.child.name: "Child"})
		cls.profile = make_profile(cls.child.name, conditions=FACT, food_allergies=FACT)
		cls.medicine = make_medication(cls.child.name, medication_name=MEDICINE)
		cls.nurse = make_user("Camp Nurse")

	def setUp(self):
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))


class TestReading(PrivacyTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		admin, safeguarding = make_user("Camp Family"), make_user("Camp Family")
		frappe.get_doc("User", admin).add_roles("System Manager")
		frappe.get_doc("User", safeguarding).add_roles("Camp Safeguarding")
		# Everyone who must not read. The System Manager has no role of the office.
		cls.others = {
			"Camp Manager": make_user("Camp Office"),
			"Camp Finance": make_user("Camp Treasurer"),
			"Camp Safeguarding": safeguarding,
			"Camp Staff": make_user("Camp Counselor"),
			"Camp Gate": make_user("Camp Gate Volunteer"),
			"parent": cls.parent,
			"guest": "Guest",
			"System Manager": admin,
		}

	def test_every_way_is_refused(self):
		targets = (
			(PROFILE, self.profile.name, "conditions"),
			(MEDICATION, self.medicine.name, "medication_name"),
		)
		for role, user in self.others.items():
			for doctype, name, field in targets:
				for way, read in get_reads(doctype, name, field, self.child.name).items():
					with self.subTest(role=role, doctype=doctype, way=way), self.set_user(user):
						self.assertRaises(REFUSED, answer, read)

	def test_the_nurse_can_read_but_not_take_it_out(self):
		"""Each way that is refused above works, so it was refused for its user."""
		for doctype, name, field in (
			(PROFILE, self.profile.name, "conditions"),
			(MEDICATION, self.medicine.name, "medication_name"),
		):
			reads = get_reads(doctype, name, field, self.child.name)
			# It needs a web server.
			reads.pop("PDF")
			with self.set_user(self.nurse):
				for way in ("export", "data export"):
					with self.subTest(doctype=doctype, way=way):
						self.assertRaises(REFUSED, answer, reads.pop(way))
				for way, read in reads.items():
					with self.subTest(doctype=doctype, way=way):
						self.assertTrue(answer(read))

	def test_no_chart_answers(self):
		for role, user in self.others.items():
			for doctype in (PROFILE, MEDICATION):
				with self.subTest(role=role, doctype=doctype), self.set_user(user):
					self.assertRaises(
						(*REFUSED, TypeError),
						get_chart,
						doctype,
						self.child.name,
						chart_type="Count",
						type="Heatmap",
					)

	def test_nothing_about_health_is_found_elsewhere(self):
		for role, user in self.others.items():
			with self.subTest(role), self.set_user(user):
				for word in (FACT, MEDICINE):
					self.assertEqual(search(word), [])
				linked = frappe.as_json(self.try_to(lambda: get_linked("Cmp Person", self.child.name)))
				person = answer(lambda: self.try_to(lambda: getdoc("Cmp Person", self.child.name)))
				for text in (FACT, MEDICINE, self.profile.name, PROFILE, MEDICATION):
					self.assertNotIn(text, linked)
					self.assertNotIn(text, person)

	def try_to(self, call):
		try:
			return call()
		except REFUSED:
			return None

	def test_the_report_is_refused(self):
		for role, user in self.others.items():
			with self.subTest(role), self.set_user(user):
				self.assertRaises(REFUSED, run, "Camp Health Profiles Not Reviewed")

	def test_the_files_open_only_for_camp_health(self):
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "card.txt",
				"content": FACT,
				"is_private": 1,
				"attached_to_doctype": PROFILE,
				"attached_to_name": self.profile.name,
			}
		).insert()
		self.assertTrue(frappe.has_permission("File", "read", file, user=self.nurse))
		for role, user in self.others.items():
			with self.subTest(role), self.set_user(user):
				self.assertFalse(frappe.has_permission("File", "read", file))
				self.assertNotIn(file.name, answer(lambda: self.try_to(lambda: client.get_list("File"))))
				self.assertRaises(REFUSED, request, "GET", f"/resource/File/{file.name}")

	def test_no_way_of_writing_is_open(self):
		values = {"doctype": PROFILE, "person": make_person("Ben", 9).name}
		for role, user in self.others.items():
			ways = {
				"insert": lambda: client.insert(values),
				"set_value": lambda: client.set_value(PROFILE, self.profile.name, "diet", "Vegan"),
				"delete": lambda: client.delete(PROFILE, self.profile.name),
				"resource": lambda: request("PUT", f"/resource/{PROFILE}/{self.profile.name}", diet="Vegan"),
				"savedocs": lambda: savedocs(frappe.as_json(self.profile.as_dict()), "Save"),
			}
			for way, write in ways.items():
				with self.subTest(role=role, way=way), self.set_user(user):
					self.assertRaises(REFUSED, answer, write)

	def test_the_nurse_neither_shares_nor_deletes(self):
		with self.set_user(self.nurse):
			for right in ("share", "export", "import", "email", "delete", "print"):
				with self.subTest(right):
					self.assertFalse(frappe.has_permission(PROFILE, right, self.profile.name))
					self.assertFalse(frappe.has_permission(MEDICATION, right, self.medicine.name))


class TestTraces(PrivacyTestCase):
	"""What stays behind when the nurse works, and when something breaks while she does."""

	def fail(self, *args, **kwargs):
		raise RuntimeError(f"{FACT} of {self.child.full_name}")

	def test_an_error_keeps_no_fact(self):
		"""Each way in which the office or a program saves a health form, with an error in the middle."""
		profile = frappe.get_doc(PROFILE, self.profile.name)
		values = frappe.as_json({**profile.as_dict(convert_dates_to_str=True), "diet": FACT})
		ways = {
			"savedocs": (
				lambda: savedocs(values, "Save"),
				{"cmd": "frappe.desk.form.save.savedocs", "doc": values, "action": "Save"},
			),
			"set_value": (
				lambda: client.set_value(PROFILE, profile.name, "diet", FACT),
				{"cmd": "frappe.client.set_value", "doctype": PROFILE, "name": profile.name, "value": FACT},
			),
			"resource": (
				lambda: request("PUT", f"/resource/{PROFILE}/{profile.name}", diet=FACT),
				{"diet": FACT},
			),
			"v2": (
				lambda: request("PATCH", f"/v2/document/{PROFILE}/{profile.name}", diet=FACT),
				{"diet": FACT},
			),
			"review": (
				lambda: review(profile.name, "Reviewed", FACT, None, profile.version),
				{"staff_note": FACT},
			),
		}
		self.enterContext(patch.object(CmpHealthProfile, "tidy_answers", self.fail))
		for way, (save, form) in ways.items():
			with self.subTest(way), self.set_user(self.nurse):
				frappe.db.delete("Error Log")
				set_request(method="POST", path=f"/api/method/{way}", data=form)
				frappe.local.form_dict = frappe._dict(form)
				with self.assertRaises(Exception) as caught:
					save()
				frappe.local.form_dict = frappe._dict(form)
				self.log(caught.exception)
				rows = frappe.get_all("Error Log", fields=["*"])
				# Campit's own method leaves nothing, and what Frappe writes is emptied.
				self.assertEqual(len(rows), 0 if way == "review" else 1)
				self.assertNotIn(FACT, frappe.as_json(rows))
				self.assertNotIn(self.child.full_name, frappe.as_json(rows))

	def test_every_method_about_health_is_sealed(self):
		methods = [
			(name, get_decorator(function, "sealed_request"))
			for module, name, function in get_app_source().get_whitelisted()
			if module.startswith("campit.cmp_health.") or module == "campit.health_form"
		]
		self.assertGreater(len(methods), 10)
		self.assertEqual([name for name, decorator in methods if not decorator], [])

	def log(self, error: Exception) -> None:
		"""What Frappe does with an error that ends a request. It stores the row a little later."""

		def store(log, *args, **kwargs):
			return log.insert(ignore_permissions=True)

		with patch.object(Document, "deferred_insert", store), patch.object(frappe, "logger"):
			try:
				raise error
			except Exception:
				log_error_snapshot(error)

	def test_the_history_of_a_health_form_copies_nothing(self):
		with self.set_user(self.nurse):
			for doctype, name, field in (
				(PROFILE, self.profile.name, "diet"),
				(MEDICATION, self.medicine.name, "reason"),
			):
				frappe.get_doc(doctype, name).update({field: FACT}).save()
				self.assertFalse(frappe.db.exists("Version", {"ref_doctype": doctype, "docname": name}))
				self.assertFalse(frappe.db.exists("Comment", {"reference_name": name}))

	def test_an_open_form_is_written_down(self):
		profile = frappe.get_doc(PROFILE, self.profile.name)
		with self.set_user(self.nurse):
			profile.add_viewed(force=True)
		self.assertTrue(
			frappe.db.exists("View Log", {"reference_name": profile.name, "viewed_by": self.nurse})
		)
