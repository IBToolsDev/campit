# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A registration follows its camper to the household whose guardians have them now."""

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.household import get_editable_children
from campit.cmp_camp.recipients import get_readers
from campit.cmp_camp.sending import get_subject
from campit.cmp_camp.test_pickup import restrict
from campit.tests.people import make_household, make_person, make_user


class TestMovingChildren(RegistrationTestCase):
	"""Ruth registered Ben. Peter is his father and lives with them."""

	def setUp(self):
		super().setUp()
		self.ruth, self.peter = make_person("Ruth", 40).name, make_person("Peter", 41).name
		self.ben = make_person("Ben", 9)
		roles = {self.ruth: ADULT, self.peter: ADULT, self.ben.name: CHILD}
		self.home = make_household("Testfamily", roles, primary_contact=self.ruth).name
		self.session = make_open_session()
		self.registration = make_registration(self.session, self.ben)

	def move(self, person: str, household: str | None):
		frappe.get_doc("Cmp Person", person).update({"family": household}).save()

	def leave(self, person: str, household: str):
		frappe.get_doc("Cmp Household", household).remove_member(person)

	def assert_registered(self, household: str | None, person: str, readers: list[str]):
		self.registration.reload()
		self.assertEqual((self.registration.household, self.registration.person), (household, person))
		subject = get_subject(self.registration)
		self.assertEqual(get_readers([subject])[subject], readers)

	def test_it_goes_with_the_mother_who_moves_out(self):
		self.assert_registered(self.home, self.ruth, [self.ruth, self.peter])
		for first, second in ((self.ruth, self.ben.name), (self.ben.name, self.ruth)):
			with self.subTest(first=first):
				away = make_household("Away", {}).name
				self.move(first, away)
				self.move(second, away)
				# Someone who joins an existing household gets no say until the office gives it.
				household = frappe.get_doc("Cmp Household", away)
				row = next(row for row in household.members if row.member == self.ruth)
				row.update({"household_role": ADULT, "is_guardian": 1})
				household.save()
				self.assert_registered(away, self.ruth, [self.ruth])
				self.move(self.ben.name, self.home)
				self.assert_registered(self.home, self.peter, [self.peter])
				self.move(self.ruth, self.home)

	def test_in_two_households_it_stays_with_the_one_that_made_it(self):
		dan = make_person("Dan", 40).name
		other = make_household("Reed", {dan: ADULT, self.ben.name: CHILD}).name
		self.assert_registered(self.home, self.ruth, [self.ruth, self.peter])
		self.leave(self.ben.name, self.home)
		self.assert_registered(other, dan, [dan])

	def test_who_has_the_child_no_more_reads_nothing(self):
		self.leave(self.ben.name, self.home)
		self.assert_registered(None, self.ruth, [])
		lois = make_person("Lois", 60).name
		grandparents = make_household("Hill", {lois: ADULT, self.ben.name: CHILD}).name
		self.assert_registered(grandparents, lois, [lois])

	def test_it_never_goes_to_the_home_of_someone_who_must_not_collect_the_child(self):
		dan, lois = make_person("Dan", 40).name, make_person("Lois", 60).name
		make_household("Reed", {dan: ADULT, self.ben.name: CHILD})
		grandparents = make_household("Hill", {lois: ADULT, self.ben.name: CHILD}).name
		restrict(self.ben.name, dan)
		self.leave(self.ben.name, self.home)
		self.assert_registered(grandparents, lois, [lois])

	def test_a_parent_who_is_no_guardian_any_more_is_not_the_one_to_call(self):
		household = frappe.get_doc("Cmp Household", self.home)
		household.members[0].is_guardian = 0
		household.save()
		self.assert_registered(self.home, self.peter, [self.peter])

	def test_whom_the_office_chose_stays_when_nobody_moves(self):
		lois = make_person("Lois", 60).name
		self.registration.update({"person": lois}).save()
		household = frappe.get_doc("Cmp Household", self.home)
		household.update({"home_church_name": "Grace Chapel"}).save()
		self.assert_registered(self.home, lois, [self.ruth, self.peter])

	def test_a_camp_week_that_is_over_stays_as_it_was(self):
		days = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -4)}
		frappe.db.set_value("Cmp Session", self.session.name, days)
		self.leave(self.ben.name, self.home)
		self.registration.reload()
		self.assertEqual(self.registration.household, self.home)

	def test_merged_households_and_people_keep_theirs(self):
		doubled = make_household("Testfamily", {make_person("Joan", 60).name: ADULT}).name
		frappe.rename_doc("Cmp Household", self.home, doubled, merge=True)
		self.registration.reload()
		self.assertEqual((self.registration.household, self.registration.person), (doubled, self.ruth))

	def test_an_adult_takes_their_own_registration_along(self):
		registration = make_registration(self.session, frappe.get_doc("Cmp Person", self.peter))
		self.assertEqual((registration.household, registration.person), (self.home, self.ruth))
		away = make_household("Away", {}).name
		self.move(self.peter, away)
		registration.reload()
		self.assertEqual((registration.household, registration.person), (away, self.peter))

	def test_a_family_that_moves_a_child_needs_no_right_to_registrations(self):
		user = make_user("Camp Family")
		frappe.db.set_value("Cmp Person", self.ruth, "user", user)
		with self.set_user(user):
			self.assertEqual(get_editable_children(user), [self.ben.name])
			household = frappe.get_doc("Cmp Household", self.home)
			household.members[0].is_guardian = 0
			household.save(ignore_permissions=True)
		self.assert_registered(self.home, self.peter, [self.peter])
