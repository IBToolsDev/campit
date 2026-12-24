# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Households: the roles, the link from each person, a child in two of them, and who may change whom."""

import frappe
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.household import (
	can_edit,
	get_editable_children,
	get_family_children,
	get_guardians,
	members,
	role_of,
)
from campit.tests.people import make_household, make_person, make_user


def get_family(person) -> str | None:
	return frappe.db.get_value("Cmp Person", person.name, "family")


class TestCmpHousehold(IntegrationTestCase):
	def test_an_empty_role_comes_from_the_age_and_gives_no_rights(self):
		mother, uncle, son, pupil, unknown = (
			make_person("Anna", 35),
			make_person("Ben", 40),
			make_person("Clara", 9),
			make_person("Dan", graduation_year=frappe.utils.getdate().year + 4),
			make_person("Eva"),
		)
		household = make_household(
			"Testfamily",
			dict.fromkeys((person.name for person in (mother, uncle, son, pupil, unknown)), None),
			primary_contact=mother.name,
		)
		self.assertRegex(household.name, r"^CHH-\d{4,}$")
		self.assertEqual(
			[(row.household_role, row.is_guardian) for row in household.members],
			[("Adult", 1), ("Other Adult", 0), ("Child", 0), ("Child", 0), ("Other Adult", 0)],
		)
		self.assertEqual(household.member_count, 5)

	def test_only_an_adult_is_a_guardian(self):
		people = {make_person(name).name: role for name, role in (("Anna", "Other Adult"), ("Ben", "Child"))}
		household = make_household("Testfamily", people)
		for row in household.members:
			row.is_guardian = 1
		household.save()
		self.assertEqual(get_guardians(household.name), [])

	def test_a_person_follows_the_household_that_lists_them(self):
		mother, son = make_person("Anna", 35), make_person("Ben", 9)
		household = make_household("Testfamily", {mother.name: "Adult", son.name: "Child"})
		self.assertEqual((get_family(mother), get_family(son)), (household.name, household.name))

		household.remove(household.members[1])
		household.save()
		self.assertIsNone(get_family(son))
		self.assertEqual(household.member_count, 1)

		household.delete()
		self.assertIsNone(get_family(mother))

	def test_a_household_follows_a_person_who_moves(self):
		mother, son = make_person("Anna", 35), make_person("Ben", 9)
		old = make_household(
			"Old", {mother.name: "Adult", son.name: "Child"}, primary_contact=mother.name
		).name
		new = make_household("New", {}).name

		mother.reload()
		mother.family = new
		mother.save()
		self.assertEqual((members(old), members(new)), ([son.name], [mother.name]))
		self.assertIsNone(frappe.db.get_value("Cmp Household", old, "primary_contact"))
		self.assertEqual(get_guardians(new), [], "A move alone must not give rights over other children")

		mother.family = None
		mother.save()
		self.assertEqual((members(new), get_family(mother)), ([], None))

	def test_the_family_link_stays_the_main_household_of_a_child_in_two(self):
		son = make_person("Ben", 9)
		first = make_household("First", {son.name: "Child"}).name
		second = make_household("Second", {son.name: "Child"}).name
		self.assertEqual(get_family(son), first)

		son.reload()
		son.family = second
		son.save()
		self.assertEqual((members(first), members(second)), ([son.name], [son.name]))
		self.assertEqual(get_family(son), second)

		# Someone who leaves the main household is still in the other one.
		son.family = None
		son.save()
		self.assertEqual((son.family, get_family(son)), (first, first))
		self.assertEqual(members(second), [])

	def test_a_household_outlives_a_person_who_was_removed_around_the_link_check(self):
		mother, son = make_person("Anna", 35), make_person("Ben", 9)
		household = make_household("Testfamily", {mother.name: "Adult", son.name: "Child"})
		frappe.db.delete("Cmp Person", {"name": son.name})

		household.members = household.members[:1]
		household.save()
		self.assertEqual((members(household.name), get_family(mother)), ([mother.name], household.name))

		frappe.db.delete("Cmp Person", {"name": mother.name})
		household.delete()
		self.assertFalse(frappe.db.exists("Cmp Household", household.name))

	def test_an_adult_is_in_one_household(self):
		mother, son = make_person("Anna", 35), make_person("Ben", 9)
		make_household("First", {mother.name: "Adult", son.name: "Child"})
		for roles in ({mother.name: "Adult"}, {mother.name: "Child"}, {son.name: "Adult"}):
			with self.subTest(roles):
				self.assertRaises(frappe.ValidationError, make_household, "Second", roles)

	def test_a_household_that_makes_no_sense_is_refused(self):
		mother, son = make_person("Anna", 35).name, make_person("Ben", 9).name
		for roles, contact in (({mother: "Adult"}, son), ({mother: "Adult", son: "Child"}, son)):
			with self.subTest(roles=roles):
				self.assertRaises(
					frappe.ValidationError, make_household, "Testfamily", roles, primary_contact=contact
				)
		household = make_household("Testfamily", {mother: "Adult"})
		household.append("members", {"member": mother, "household_role": "Adult"})
		self.assertRaises(frappe.ValidationError, household.save)


class TestTwoRequestsAtOnce(IntegrationTestCase):
	"""Of its own, because it stores its records, and with them those of the tests before it in the class."""

	def test_an_adult_whom_another_request_just_added_is_found(self):
		"""This request began to read before the other one stored its household, which a plain read misses."""
		mother = make_person("Anna", 35).name
		frappe.db.commit()  # nosemgrep: frappe-manual-commit (the other connection reads it)
		self.assertFalse(frappe.db.exists("Cmp Household Member", {"member": mother}))
		with self.secondary_connection():
			first = make_household("First", {mother: "Adult"}).name
			frappe.db.commit()  # nosemgrep: frappe-manual-commit (the other connection reads it)
		try:
			# A newer MariaDB refuses the read itself.
			with (
				self.primary_connection(),
				self.assertRaises((frappe.ValidationError, frappe.QueryDeadlockError)),
			):
				make_household("Second", {mother: "Adult"})
		finally:
			self._rollback_connections()
			frappe.delete_doc("Cmp Household", first)
			frappe.delete_doc("Cmp Person", mother)
			frappe.db.commit()  # nosemgrep: frappe-manual-commit (the other connection reads it)


class TestWhoMayEdit(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.users, cls.people = {}, {}
		for name, age in (("mother", 35), ("father", 36), ("lodger", 50), ("stranger", 40)):
			cls.users[name] = make_user("Camp Family")
			cls.people[name] = make_person(name.title(), age, user=cls.users[name]).name
		cls.people["child"] = make_person("Ben", 9).name
		cls.people["grown"] = make_person("Clara", 18).name
		mother, father, lodger = (cls.people[name] for name in ("mother", "father", "lodger"))
		children = dict.fromkeys((cls.people["child"], cls.people["grown"]), "Child")
		# The parents live apart, and the child lives with both.
		make_household("Mother", {mother: "Adult", lodger: "Other Adult", **children})
		cls.fathers = make_household("Father", {father: "Adult", cls.people["child"]: "Child"})
		make_household("Stranger", {cls.people["stranger"]: "Adult"})

	def test_the_guardians_of_both_households_edit_the_child_and_nobody_else_does(self):
		child = self.people["child"]
		self.assertEqual(role_of(child), "Child")
		editors = {name for name, user in self.users.items() if can_edit(user, child)}
		self.assertEqual(editors, {"mother", "father"})
		for user in ("Guest", "Administrator", None, ""):
			with self.subTest(user=user):
				self.assertFalse(can_edit(user, child))

	def test_an_adult_edits_themselves_and_no_other_adult(self):
		for name, user in self.users.items():
			for other in self.users:
				with self.subTest(user=name, person=other):
					self.assertEqual(can_edit(user, self.people[other]), name == other)

	def test_a_child_who_is_grown_up_is_left_out(self):
		self.assertFalse(can_edit(self.users["mother"], self.people["grown"]))
		self.assertEqual(get_editable_children(self.users["mother"]), [self.people["child"]])
		self.assertCountEqual(
			get_family_children(self.users["mother"]), [self.people["child"], self.people["grown"]]
		)

	def test_the_office_takes_the_right_away(self):
		household = frappe.get_doc("Cmp Household", self.fathers.name)
		household.members[0].is_guardian = 0
		household.save()
		self.addCleanup(self.make_guardian, household)
		self.assertFalse(can_edit(self.users["father"], self.people["child"]))
		self.assertTrue(can_edit(self.users["mother"], self.people["child"]))

	def make_guardian(self, household):
		household.members[0].is_guardian = 1
		household.save()
