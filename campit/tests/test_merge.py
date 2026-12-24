# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How the office makes one out of two people, or two households, that are the same: with Frappe's Rename and its
box Merge with existing."""

import frappe
from frappe.model.rename_doc import update_document_title
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.household import get_editable_children, get_person
from campit.tests.people import make_household, make_person, make_user


class TestMerge(IntegrationTestCase):
	def merge(self, old: str, new: str, doctype: str = "Cmp Person") -> None:
		"""As a user of the office, who may change people but delete nobody."""
		with self.set_user(make_user("Camp Office")):
			update_document_title(doctype=doctype, docname=old, name=new, merge=True)

	def get_rows(self, household: str) -> list[tuple]:
		rows = frappe.get_doc("Cmp Household", household).members
		return [(row.member, row.household_role, row.is_guardian) for row in rows]

	def get_values(self, person: str) -> tuple:
		return frappe.db.get_value("Cmp Person", person, ("family", "life_stage", "user"))

	def test_two_logins_do_not_become_one(self):
		people = [make_person("Anna", 40, user=make_user("Camp Family")).name for _person in range(2)]
		household = make_household("Testfamily", dict.fromkeys(people, "Adult")).name
		before = [self.get_values(person) for person in people]
		with self.assertRaisesRegex(frappe.ValidationError, "both have a login"):
			self.merge(*people)
		self.assertEqual([self.get_values(person) for person in people], before)
		self.assertEqual(len(self.get_rows(household)), 2)

	def test_adults_of_two_households_do_not_become_one(self):
		"""It would make one adult a guardian in both."""
		people = [make_person("Anna", 40).name for _person in range(2)]
		for person in people:
			make_household("Testfamily", {person: "Adult"})
		with self.assertRaisesRegex(frappe.ValidationError, "First merge the two households"):
			self.merge(*people)
		self.assertTrue(frappe.db.exists("Cmp Person", people[0]))

	def test_a_merged_person_keeps_the_login_and_the_role_of_the_one_who_stays(self):
		parent = make_user("Camp Family")
		doubled, stays, son = (
			make_person("Ann", 40, user=parent),
			make_person("Anna", 40),
			make_person("Ben", 9),
		)
		roles = {doubled.name: "Adult", stays.name: "Other Adult", son.name: "Child"}
		household = make_household("Testfamily", roles, primary_contact=doubled.name).name
		self.assertEqual(get_editable_children(parent), [son.name])

		self.merge(doubled.name, stays.name)
		self.assertFalse(frappe.db.exists("Cmp Person", doubled.name))
		self.assertEqual(self.get_rows(household), [(stays.name, "Other Adult", 0), (son.name, "Child", 0)])
		self.assertEqual(
			frappe.db.get_value("Cmp Household", household, ("primary_contact", "member_count")),
			(stays.name, 2),
		)
		self.assertEqual(self.get_values(stays.name), (household, "Adult", parent))
		self.assertEqual(get_person(parent), stays.name)
		self.assertEqual(get_editable_children(parent), [])

	def test_a_merged_person_joins_the_only_household(self):
		doubled, stays = make_person("Ann", 40).name, make_person("Anna", user=make_user("Camp Family")).name
		login = self.get_values(stays)[2]
		household = make_household("Testfamily", {doubled: "Adult"}).name
		self.merge(doubled, stays)
		self.assertEqual(self.get_rows(household), [(stays, "Adult", 1)])
		self.assertEqual(self.get_values(stays), (household, "Adult", login))

	def test_a_merged_child_has_one_row_in_each_home(self):
		doubled, stays = make_person("Ben", 9).name, make_person("Benjamin", 9).name
		mother, father = make_person("Anna", 40).name, make_person("Carl", 40).name
		first = make_household("Testfamily", {mother: "Adult", doubled: "Child", stays: "Child"}).name
		second = make_household("Otherfamily", {father: "Adult", doubled: "Child"}).name
		self.merge(doubled, stays)
		self.assertEqual(self.get_rows(first), [(mother, "Adult", 1), (stays, "Child", 0)])
		self.assertEqual(self.get_rows(second), [(father, "Adult", 1), (stays, "Child", 0)])
		self.assertEqual(self.get_values(stays)[0], first)

	def test_merged_households_list_each_person_once(self):
		mother, father, son = (make_person(*who).name for who in (("Anna", 40), ("Carl", 40), ("Ben", 9)))
		doubled = make_household("Testfamily", {father: "Adult", son: "Child"}, primary_contact=father).name
		stays = make_household("Testfamily", {mother: "Adult", son: "Child"}).name
		self.merge(doubled, stays, "Cmp Household")
		self.assertFalse(frappe.db.exists("Cmp Household", doubled))
		self.assertEqual(
			self.get_rows(stays), [(mother, "Adult", 1), (son, "Child", 0), (father, "Adult", 1)]
		)
		self.assertEqual([self.get_values(person)[0] for person in (mother, father, son)], [stays] * 3)
		self.assertEqual(
			frappe.db.get_value("Cmp Household", stays, ("primary_contact", "member_count")), (father, 3)
		)

	def test_a_new_name_alone_changes_nothing_else(self):
		person = make_person("Anna", 40, user=make_user("Camp Family")).name
		household = make_household("Testfamily", {person: "Adult"}).name
		values = self.get_values(person)
		name = f"CPER-{frappe.generate_hash(length=8)}"
		with self.set_user(make_user("Camp Office")):
			update_document_title(doctype="Cmp Person", docname=person, name=name)
		self.assertEqual(self.get_values(name), values)
		self.assertEqual(self.get_rows(household), [(name, "Adult", 1)])
