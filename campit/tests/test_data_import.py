# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Frappe's Data Import takes in the office's two files: households first, then the people who name them."""

import csv
import io

import frappe
from frappe.core.doctype.data_import.importer import INSERT, UPDATE
from frappe.tests import IntegrationTestCase
from frappe.utils import add_years, getdate, nowdate

from campit.cmp_camp.data_import import allow_office_to_import
from campit.cmp_camp.derived import get_grade, get_school_year_end
from campit.tests.people import make_user

TEMPLATES = frappe.get_app_path("campit", "public", "templates")
HOUSEHOLDS = 40
# 2 adults in each household and 20 more children make 100 people.
CHILDREN = 20


def read_template(name: str) -> list[list[str]]:
	with open(f"{TEMPLATES}/{name}", newline="", encoding="utf-8") as file:
		return list(csv.reader(file))


def remove(doctype: str, name: str) -> None:
	# Without a copy in Deleted Document, which would be Administrator's own data for the privacy tests.
	frappe.delete_doc(doctype, name, force=True, ignore_permissions=True, delete_permanently=True)


class ImportCase(IntegrationTestCase):
	"""An importer commits each row, so each test removes what it made."""

	def setUp(self):
		# A family name of its own for each test, so that nothing on the site is in its way.
		self.tag = frappe.generate_hash(length=8)
		allow_office_to_import()
		self.users = []
		self.addCleanup(self.remove_imported)
		frappe.set_user(self.make_office_user())

	def make_office_user(self) -> str:
		self.users.append(make_user("Camp Office"))
		return self.users[-1]

	def remove_imported(self):
		frappe.db.rollback()
		# As the office: Frappe notes each deletion, and a note of Administrator's would be in the data that
		# Administrator asks for.
		frappe.set_user(self.users[0])
		for doctype, filters in (
			("Cmp Household", {"family_name": ("like", f"%{self.tag}%")}),
			("Cmp Person", {"last_name": ("like", f"%{self.tag}%")}),
			("Data Import", {"owner": ("in", self.users)}),
		):
			for name in frappe.get_all(doctype, filters=filters, pluck="name"):
				remove(doctype, name)
		frappe.set_user("Administrator")
		for name in self.users:
			remove("User", name)
		frappe.db.commit()

	def import_rows(self, doctype: str, rows: list[dict], import_type: str = INSERT) -> list[str]:
		"""Import *rows* as the signed-in user, as the office's page does; the sentences of the rows that
		failed, or of the warnings that stopped the whole file."""
		content = io.StringIO()
		writer = csv.DictWriter(content, list(rows[0]))
		writer.writeheader()
		writer.writerows(rows)

		data_import = frappe.get_doc(
			{"doctype": "Data Import", "reference_doctype": doctype, "import_type": import_type}
		).insert()
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{frappe.generate_hash(length=8)}.csv",
				"content": content.getvalue(),
				"is_private": 1,
				"attached_to_doctype": "Data Import",
				"attached_to_name": data_import.name,
			}
		).insert()
		data_import.import_file = file.file_url
		data_import.save()
		frappe.db.commit()
		data_import.get_importer().import_data()

		warnings = frappe.parse_json(data_import.reload().template_warnings or "[]")
		logs = frappe.get_all(
			"Data Import Log",
			filters={"data_import": data_import.name, "success": 0},
			fields=["messages", "exception"],
			order_by="log_index",
		)
		failed = [
			" ".join(message["message"] for message in frappe.parse_json(log.messages or "[]"))
			or log.exception
			for log in logs
		]
		return [warning["message"] for warning in warnings if warning.get("type") != "info"] + failed

	def household_row(self, name: str) -> dict:
		return {"Household Name": f"{name} {self.tag}", "City": "Springfield", "Country": "United States"}

	def person_row(self, first_name: str, **values) -> dict:
		row = {
			"First Name": first_name,
			"Last Name": self.tag,
			"Gender": "",
			"Birth Date": "",
			"Grade": "",
			"Email": "",
			"Household Name": "",
			"Household Role": "",
			"Second Household Name": "",
		}
		return row | {key.replace("_", " "): value for key, value in values.items()}

	def person(self, first_name: str) -> frappe._dict:
		return frappe.get_doc("Cmp Person", {"first_name": first_name, "last_name": self.tag})

	def household(self, name: str) -> frappe._dict:
		return frappe.get_doc("Cmp Household", {"family_name": f"{name} {self.tag}"})


class TestDataImport(ImportCase):
	def test_the_office_imports_40_households_and_100_people(self):
		self.assertEqual(
			self.import_rows("Cmp Household", [self.household_row(f"H{i}") for i in range(HOUSEHOLDS)]), []
		)
		born = add_years(nowdate(), -9)
		people = []
		for i in range(HOUSEHOLDS):
			home = f"H{i} {self.tag}"
			for first_name in (f"Mother{i}", f"Father{i}"):
				people.append(self.person_row(first_name, Household_Name=home, Household_Role="Adult"))
		for i in range(CHILDREN):
			people.append(
				self.person_row(
					f"Child{i}",
					Birth_Date=born,
					Grade=("Grade 4", "4", "K")[i % 3],
					Household_Name=f"H{i} {self.tag}",
					Household_Role="Child",
					# The first child lives in two households.
					Second_Household_Name=f"H39 {self.tag}" if i == 0 else "",
				)
			)

		self.assertEqual(self.import_rows("Cmp Person", people), [])

		self.assertEqual(frappe.db.count("Cmp Person", {"last_name": self.tag}), 100)
		year_end = get_school_year_end(getdate())
		for first_name, grade, grade_number in (("Child0", "Grade 4", 4), ("Child2", "Kindergarten", 0)):
			child = self.person(first_name)
			self.assertEqual(
				(child.full_name, child.age, child.grade, child.graduation_year, child.life_stage),
				(f"{first_name} {self.tag}", 9, grade, year_end + 12 - grade_number, "Child"),
			)
		first, second = self.household("H0"), self.household("H39")
		child = self.person("Child0")
		self.assertEqual(child.family, first.name)
		self.assertIn(child.name, [row.member for row in second.members])
		self.assertEqual(first.member_count, 3)
		self.assertEqual(second.member_count, 3)
		self.assertEqual(first.primary_contact, self.person("Mother0").name)
		self.assertEqual(
			[(row.household_role, row.is_guardian) for row in first.members],
			[("Adult", 1), ("Adult", 1), ("Child", 0)],
		)

	def test_a_second_import_of_the_file_adds_nobody(self):
		self.import_rows("Cmp Household", [self.household_row("Miller")])
		rows = [
			self.person_row("Sarah", Email=f"{self.tag}@example.com"),
			self.person_row("Caleb", Birth_Date=add_years(nowdate(), -9)),
		]
		self.assertEqual(self.import_rows("Cmp Person", rows), [])

		failed = self.import_rows("Cmp Person", rows)
		self.assertEqual(len(failed), 2)
		self.assertIn(f"Sarah {self.tag}", failed[0])
		self.assertIn("is in CampIT already", failed[0])
		self.assertIn(
			"is in CampIT already", self.import_rows("Cmp Household", [self.household_row("Miller")])[0]
		)
		self.assertEqual(frappe.db.count("Cmp Person", {"last_name": self.tag}), 2)

	def test_a_family_may_share_an_email(self):
		email = f"{self.tag}@example.com"
		rows = [self.person_row("Sarah", Email=email), self.person_row("Tom", Email=email)]

		self.assertEqual(self.import_rows("Cmp Person", rows), [])

	def test_a_second_import_updates_by_id(self):
		self.import_rows("Cmp Household", [self.household_row("Miller")])
		home = f"Miller {self.tag}"
		row = self.person_row("Caleb", Grade="4", Household_Name=home, Household_Role="Child")
		self.assertEqual(self.import_rows("Cmp Person", [row]), [])
		caleb = self.person("Caleb")

		update = {"ID": caleb.name, **row, "Grade": "Grade 5", "Email": f"{self.tag}@example.com"}
		self.assertEqual(self.import_rows("Cmp Person", [update], UPDATE), [])

		caleb.reload()
		self.assertEqual((caleb.grade, caleb.primary_email), ("Grade 5", f"{self.tag}@example.com"))
		self.assertEqual(caleb.graduation_year, get_school_year_end(getdate()) + 7)
		self.assertEqual(get_grade(caleb.graduation_year), "Grade 5")
		self.assertEqual(self.household("Miller").member_count, 1)

	def test_a_row_that_cannot_come_in_says_why(self):
		self.import_rows("Cmp Household", [self.household_row("Miller")])
		home = f"Miller {self.tag}"
		rows = [
			self.person_row("Ann", Grade="13"),
			self.person_row("Ben", Household_Name=f"Nobody {self.tag}"),
			self.person_row("Cal", Grade="4", Household_Name=home, Household_Role="child"),
			self.person_row("Dot", Household_Name=home, Household_Role="Mum"),
		]

		failed = self.import_rows("Cmp Person", rows)

		self.assertEqual(len(failed), 3)
		self.assertIn("is not a grade. Write Kindergarten or a number from 1 to 12.", failed[0])
		self.assertIn("There is no household called", failed[1])
		self.assertIn("Write Adult, Other Adult or Child.", failed[2])
		# A row that fails leaves nothing behind, and the rows after it come in.
		self.assertEqual(
			frappe.get_all("Cmp Person", filters={"last_name": self.tag}, pluck="first_name"), ["Cal"]
		)

	def test_the_templates_import_as_they_are(self):
		for doctype, template in (
			("Cmp Household", "camp-households.csv"),
			("Cmp Person", "camp-people.csv"),
		):
			header, *examples = read_template(template)
			rows = [dict(zip(header, example, strict=True)) for example in examples]
			# The test's own names, so that the examples meet nothing on the site.
			for row in rows:
				for column in ("Last Name", "Household Name", "Second Household Name"):
					if row.get(column):
						row[column] += f" {self.tag}"
			self.assertEqual(len(rows), 2)
			self.assertEqual(self.import_rows(doctype, rows), [])

		self.assertEqual(self.household("Garcia").member_count, 1)
		self.assertEqual(self.household("Miller").member_count, 2)

	def test_the_office_sees_only_its_own_imports(self):
		self.import_rows("Cmp Household", [self.household_row("Miller")])
		own = frappe.get_list("Data Import", pluck="name")
		self.assertEqual(len(own), 1)

		frappe.set_user(self.make_office_user())
		self.assertEqual(frappe.get_list("Data Import", pluck="name"), [])
