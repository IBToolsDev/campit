# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The files that the office downloads and fills in: Frappe's Data Import reads each column of them."""

from unittest.mock import patch

import frappe
from frappe.core.doctype.data_import.importer import ImportFile
from frappe.tests import IntegrationTestCase

TEMPLATES = {"Cmp Session": "camp-sessions.csv", "Cmp Organization": "camp-organizations.csv"}


def read_template(doctype: str) -> ImportFile:
	path = frappe.get_app_path("campit", "public", "templates", TEMPLATES[doctype])
	return ImportFile(doctype, path, import_type="Insert New Records", console=True)


def save(doctype: str, values: dict):
	"""As Data Import saves one row."""
	doc = frappe.new_doc(doctype)
	doc.update(values)
	# The site may hold a row of this name already.
	doc.set(doc.meta.title_field, f"{values[doc.meta.title_field]} {frappe.generate_hash(length=6)}")
	return doc.insert()


class TestImportTemplates(IntegrationTestCase):
	def test_each_column_is_read_with_no_warning_and_each_row_saves(self):
		for doctype in TEMPLATES:
			with self.subTest(doctype=doctype):
				template = read_template(doctype)
				payloads = template.get_payloads_for_import()

				self.assertEqual([col.header_title for col in template.header.columns if not col.df], [])
				self.assertEqual(template.get_warnings(), [])
				with patch.dict(frappe.flags, {"in_import": True}):
					names = [save(doctype, payload.doc).name for payload in payloads]
				self.assertEqual(len(names), 2)

	def test_an_imported_camp_week_has_the_preset_selections(self):
		with patch.dict(frappe.flags, {"in_import": True}):
			row = read_template("Cmp Session").get_payloads_for_import()[0].doc
			session = save("Cmp Session", row)

		self.assertEqual([row.selection for row in session.selections], ["Camper", "Counselor", "Volunteer"])
