# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Churches, schools and groups: what the office keeps about them and who may open them."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from campit.tests.people import make_person, make_user


def make_organization(**values):
	organization = {
		"doctype": "Cmp Organization",
		"organization_name": "Grace Chapel " + frappe.generate_hash(length=6),
		**values,
	}
	return frappe.get_doc(organization)


class TestCmpOrganization(IntegrationTestCase):
	def test_a_church_with_its_contact_is_kept(self):
		contact = make_person("Ruth", age=40)
		organization = make_organization(
			organization_type="Church",
			primary_contact=contact.name,
			email="office@example.com",
			website="https://example.com",
		).insert()

		self.assertTrue(organization.name.startswith("COR-"))
		self.assertEqual(
			frappe.db.get_value("Cmp Organization", organization.name, "primary_contact"), contact.name
		)

	def test_a_wrong_address_of_mail_or_web_is_refused(self):
		for values in ({"email": "not an address"}, {"website": "not a link"}):
			with self.subTest(values=values):
				self.assertRaises(frappe.ValidationError, make_organization(**values).insert)

	def test_a_second_import_adds_no_copy(self):
		with patch.dict(frappe.flags, {"in_import": True}):
			first = make_organization().insert()
			again = make_organization(organization_name=first.organization_name)
			self.assertRaises(frappe.ValidationError, again.insert)

		# By hand, two towns can each have a Grace Chapel.
		make_organization(organization_name=first.organization_name).insert()

	def test_the_office_edits_and_the_treasurer_reads(self):
		organization = make_organization().insert()
		for profile, rights in (
			("Camp Office", ["read", "write", "create"]),
			("Camp Treasurer", ["read"]),
			("Camp Nurse", []),
			("Camp Family", []),
		):
			user = make_user(profile)
			with self.subTest(profile=profile):
				self.assertEqual(
					[
						right
						for right in ("read", "write", "create")
						if frappe.has_permission("Cmp Organization", right, doc=organization, user=user)
					],
					rights,
				)
