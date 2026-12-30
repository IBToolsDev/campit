# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a save works out for a person, what it refuses, and that a family reaches no person through Frappe."""

import json

import frappe
from frappe.api import handle
from frappe.handler import execute_cmd
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate, set_request
from frappe.website.doctype.personal_data_download_request.personal_data_download_request import get_user_data

from campit.accounts import get_address
from campit.cmp_camp.test_questions import make_form
from campit.tests.people import forget_user, make_household, make_person, make_user


class TestCmpPerson(IntegrationTestCase):
	def test_a_save_fills_in_the_rest_with_no_form(self):
		person = make_person("Anna", 10, gender=None, graduation_year=frappe.utils.getdate().year + 7)
		self.assertRegex(person.name, r"^CPER-\d{4,}$")
		self.assertEqual((person.full_name, person.age, person.life_stage), ("Anna Testfamily", 10, "Child"))
		self.assertTrue(person.grade.startswith("Grade "))
		self.assertEqual(person.gender, "Unverified")
		self.assertEqual(make_person("Ben", last_name=None).full_name, "Ben")

	def test_an_address_has_no_space_around_it(self):
		"""Or two parents with one address would look like two, and the no of one would not reach the other."""
		person = make_person("Anna", 40, primary_email=" anna@example.com ")
		self.assertEqual(frappe.db.get_value("Cmp Person", person.name, "primary_email"), "anna@example.com")

	def test_a_typed_grade_does_not_stay(self):
		self.assertFalse(make_person("Anna", grade="Grade 5", age=None).grade)

	def test_an_impossible_value_is_refused(self):
		for values in (
			{"birth_date": add_days(nowdate(), 1)},
			{"graduation_year": 29},
			{"graduation_year": 20290},
			{"primary_email": "not an address"},
			{"gender": "Other"},
			{"photo": "/files/anna.png"},
			{"photo": "https://example.com/anna.png"},
		):
			with self.subTest(values):
				self.assertRaises(frappe.ValidationError, make_person, "Anna", **values)

	def test_a_public_file_of_a_person_is_refused_at_the_upload(self):
		file = {
			"doctype": "File",
			"file_name": "anna.txt",
			"content": frappe.generate_hash(),
			"attached_to_doctype": "Cmp Person",
			"attached_to_name": make_person("Anna").name,
		}
		self.assertRaises(frappe.ValidationError, frappe.get_doc(file).insert)
		self.assertTrue(frappe.get_doc(file | {"is_private": 1}).insert())
		self.assertTrue(frappe.get_doc(file | {"attached_to_doctype": None}).insert())

	def test_one_login_belongs_to_one_person(self):
		user = make_user("Camp Family")
		make_person("Anna", user=user)
		self.assertRaises(frappe.UniqueValidationError, make_person, "Ben", user=user)
		self.assertTrue(make_person("Clara", user=None) and make_person("Dan", user=""))

	def test_the_office_reads_when_a_login_that_it_clears_comes_back(self):
		user = make_user("Camp Family")
		for email, comes_back in ((get_address(user).title(), True), ("anna@example.com", False)):
			person = make_person("Anna", 35, user=user, primary_email=email)
			frappe.clear_messages()
			person.user = None
			person.save()
			with self.subTest(email):
				self.assertEqual("untick Guardian" in str(frappe.get_message_log()), comes_back)


class TestPrivacy(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.parent = make_user("Camp Family")
		cls.person = make_person("Anna", 35, user=cls.parent, primary_phone="+1 555 010 0000").name
		cls.child = make_person("Ben", 8).name
		cls.household = make_household(
			"Testfamily",
			{cls.person: "Adult", cls.child: "Child"},
			primary_contact=cls.person,
			address_line1="1 Lake Road",
		).name

	def tearDown(self):
		if hasattr(frappe.local, "request"):
			del frappe.local.request
		frappe.local.response = frappe._dict(docs=[])
		super().tearDown()

	def call(self, path: str, method: str = "GET", **values):
		"""What the server answers on *path*, or on the method that it names."""
		set_request(method=method, path=path)
		frappe.local.form_dict = frappe._dict(values)
		if path.startswith("/api/resource") or path.startswith("/api/v2"):
			return json.dumps(handle(frappe.local.request).get_json(), default=str)
		answer = execute_cmd(path)
		return json.dumps([answer, frappe.local.response], default=str)

	def get_calls(self, doctype: str, name: str) -> list[tuple]:
		"""Each way of Frappe's to read, find, count, print or change a record."""
		field = "first_name" if doctype == "Cmp Person" else "family_name"
		record = {"doctype": doctype, "name": name}
		return [
			(f"/api/resource/{doctype}", {}),
			(f"/api/resource/{doctype}/{name}", {}),
			(f"/api/v2/document/{doctype}", {}),
			(f"/api/v2/document/{doctype}/{name}", {}),
			("frappe.client.get", record),
			("frappe.client.get_list", {"doctype": doctype, "fields": [field]}),
			("frappe.client.get_value", {"doctype": doctype, "fieldname": field, "filters": {"name": name}}),
			("frappe.client.get_count", {"doctype": doctype}),
			("frappe.desk.form.load.getdoc", record),
			("frappe.desk.reportview.get", {"doctype": doctype, "fields": json.dumps([field])}),
			("frappe.desk.reportview.get_count", {"doctype": doctype, "fields": "[]"}),
			("frappe.desk.search.search_link", {"doctype": doctype, "txt": "test"}),
			("frappe.www.printview.get_html_and_style", {"doc": doctype, "name": name}),
			("frappe.client.set_value", {**record, "fieldname": field, "value": "Eve", "method": "POST"}),
			("frappe.client.insert", {"doc": {"doctype": doctype, field: "Eve"}, "method": "POST"}),
			("frappe.client.delete", {**record, "method": "POST"}),
		]

	def test_a_parent_reaches_no_person_and_no_household_through_frappe(self):
		"""Not even their own: the web app shows them what they may see."""
		for doctype, name in (("Cmp Person", self.person), ("Cmp Household", self.household)):
			for path, values in self.get_calls(doctype, name):
				with self.subTest(path=path, doctype=doctype), self.set_user(self.parent):
					self.assertRaises(
						(frappe.PermissionError, frappe.DoesNotExistError), self.call, path, **values
					)

	def test_an_office_user_does(self):
		"""So the calls above would find the person if a rule let the parent in."""
		with self.set_user(make_user("Camp Office")):
			for path, values in self.get_calls("Cmp Person", self.person):
				if "method" not in values:
					with self.subTest(path=path):
						self.assertTrue(self.call(path, **values))

	def test_each_office_role_has_the_rights_of_its_job(self):
		for profile, rights in (
			("Camp Office", dict.fromkeys(("Cmp Person", "Cmp Household"), "read write create import")),
			("Camp Treasurer", {"Cmp Person": "read", "Cmp Household": "read"}),
			("Camp Nurse", {"Cmp Person": "read", "Cmp Household": "read"}),
			("Camp Counselor", {"Cmp Person": "", "Cmp Household": ""}),
			("Camp Gate Volunteer", {"Cmp Person": "", "Cmp Household": ""}),
		):
			user = make_user(profile)
			for doctype, expected in rights.items():
				held = [
					right
					for right in ("read", "write", "create", "delete", "share", "email", "import")
					if frappe.has_permission(doctype, right, user=user)
				]
				with self.subTest(profile=profile, doctype=doctype):
					self.assertEqual(" ".join(held), expected)

	def test_a_user_who_asks_gets_their_own_data(self):
		data = json.loads(get_user_data(self.parent))
		self.assertEqual([person["name"] for person in data["Cmp Person"]], [self.person])
		self.assertEqual([household["name"] for household in data["Cmp Household"]], [self.household])
		# Who typed the family in is not the family.
		self.assertNotIn("Cmp Person", json.loads(get_user_data(frappe.session.user)))

	def make_inquiry(self, user: str):
		"""The form that a guest filled in who now is *user*."""
		form = make_form([{"label": "Phone", "question_type": "Phone"}, {"label": "Dates"}])
		response = {"doctype": "Cmp Form Response", "question_set": form.name, "first_name": "Isaac"}
		answers = {"phone": "+1 555 010 0002", "dates": "In July"}
		response["answers"] = [{"question": name, "answer": answer} for name, answer in answers.items()]
		return frappe.get_doc({**response, "last_name": "Hale", "email": get_address(user)}).insert()

	def test_the_form_of_a_guest_is_theirs_too(self):
		user, other = make_user("Camp Family"), make_user("Camp Family")
		response, others = self.make_inquiry(user), self.make_inquiry(other)
		data = json.loads(get_user_data(user))
		self.assertEqual([form["name"] for form in data["Cmp Form Response"]], [response.name])

		forget_user(user)
		kept = str(response.reload().as_dict())
		for value in ("Isaac", "Hale", "555 010 0002", get_address(other)):
			with self.subTest(value):
				self.assertNotIn(value, kept)
		self.assertIn("In July", kept)
		self.assertIn("555 010 0002", str(others.reload().as_dict()))

	def test_a_user_who_asks_is_forgotten(self):
		user = make_user("Camp Family")
		father, son = (
			make_person(
				"Isaac", 40, user=user, primary_email=get_address(user), primary_phone="+1 555 010 0001"
			),
			make_person("Jacob", 8),
		)
		household = make_household(
			"Beersheba",
			{father.name: "Adult", son.name: "Child"},
			primary_contact=father.name,
			address_line1="2 Well Road",
		)
		address = get_address(user)
		forget_user(user)

		kept = str([father.reload().as_dict(), household.reload().as_dict()])
		for value in ("Isaac", "555 010 0001", "Beersheba", "2 Well Road", address):
			with self.subTest(value):
				self.assertNotIn(value, kept)
		# Not the made-up ones of Frappe either, or the camp would write to them.
		self.assertEqual((father.primary_email, father.primary_phone), (None, None))
		self.assertEqual(son.reload().first_name, "Jacob")
