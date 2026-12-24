# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who may collect a child: whom a restriction means, and what the gate reads."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_years, nowdate

from campit.cmp_camp.derived import ADULT, CHILD, get_renewal_day
from campit.cmp_camp.household import OTHER_ADULT
from campit.cmp_camp.pickup import (
	find_alike,
	get_allowed_adults,
	get_restricted_children,
	get_restrictions,
	is_confirmed,
	is_restricted,
	receive_on_paper,
)
from campit.tests.people import forget_people, make_household, make_person, make_user


def restrict(child: str, person: str | None = None, **values):
	"""Keep *person*, or whom *values* describe, from *child*."""
	restriction = {"doctype": "Cmp Pickup Restriction", "child": child, "restricted_person": person, **values}
	return frappe.get_doc(restriction).insert()


def add_pickup(household: str, person_name: str, **values):
	pickup = {"doctype": "Cmp Authorized Pickup", "family": household, "person_name": person_name, **values}
	return frappe.get_doc(pickup).insert()


class PickupTestCase(IntegrationTestCase):
	"""Lea and Dan with their children Ben and Mia. Dan must not collect Ben."""

	def setUp(self):
		super().setUp()
		forget_people()
		self.lea = make_person("Lea", 38, primary_phone="+1 555 234 0101").name
		self.dan = make_person("Dan", 40, nickname="Danny", primary_phone="+1 555 234 0199").name
		self.ben, self.mia = make_person("Ben", 9).name, make_person("Mia", 7).name
		roles = {self.lea: ADULT, self.dan: ADULT, self.ben: CHILD, self.mia: CHILD}
		self.home = make_household("Testfamily", roles, primary_contact=self.lea).name

	def get_names(self, child: str) -> list[str]:
		return [row.person_name for row in get_allowed_adults(child)]


class TestWhoIsMeant(PickupTestCase):
	def test_only_the_child_of_the_restriction_is_kept_from_the_person(self):
		restrict(self.ben, self.dan)
		self.assertEqual(get_restricted_children(self.dan), {self.ben})
		self.assertEqual(get_restricted_children(self.lea), set())
		self.assertTrue(is_restricted(self.ben, self.dan, None, None))
		self.assertFalse(is_restricted(self.mia, self.dan, None, None))
		self.assertFalse(is_restricted(self.ben, None, None, None))

	def test_the_last_name_alone_means_nobody(self):
		"""Without a nickname, nobody's nickname and last name are the last name alone."""
		restrict(self.ben, self.lea)
		for person in (self.dan, self.mia, make_person("Omar", 45).name):
			with self.subTest(person):
				self.assertEqual(get_restricted_children(person), set())
		self.assertFalse(is_restricted(self.ben, None, "Testfamily", None))

	def test_it_counts_until_the_end_of_its_last_day(self):
		restriction = restrict(self.ben, self.dan, valid_until=nowdate())
		self.assertEqual(get_restricted_children(self.dan), {self.ben})
		restriction.valid_until = add_days(nowdate(), -1)
		restriction.save()
		self.assertEqual(get_restricted_children(self.dan), set())
		self.assertFalse(is_restricted(self.ben, self.dan, "Dan Testfamily", "+1 555 234 0199"))
		self.assertEqual(get_restrictions(self.ben), [])

	def test_a_typed_name_or_phone_means_the_person_too(self):
		restrict(self.ben, self.dan)
		for name in (
			"Dan Testfamily",
			" dan  TESTFAMILY ",
			"DanTestfamily",
			"Testfamily, Dan",
			"Danny Testfamily",
			"Dán Testfamily",
		):
			with self.subTest(name):
				self.assertTrue(is_restricted(self.ben, None, name, None))
		for phone in ("+1 555 234 0199", "(555) 234-0199", "5552340199", "234-0199", "0555 234 0199"):
			with self.subTest(phone):
				self.assertTrue(is_restricted(self.ben, None, "Grandpa", phone))
		for name, phone in (("Dana Testfamily", None), ("Dan", None), (" ", "0199"), ("Lea", "555 234 0101")):
			with self.subTest(name, phone=phone):
				self.assertFalse(is_restricted(self.ben, None, name, phone))

	def test_a_restriction_with_only_a_name_means_the_adults_who_have_it(self):
		restrict(self.ben, restricted_name="dan testfamily")
		self.assertEqual(get_restricted_children(self.dan), {self.ben})
		self.assertEqual(get_restricted_children(self.lea), set())
		self.assertTrue(is_restricted(self.ben, None, "Dan Testfamily", None))

	def test_a_restriction_with_only_a_name_means_their_phone_too(self):
		restriction = restrict(self.ben, restricted_name="Dan Testfamily")
		self.assertTrue(is_restricted(self.ben, None, "Grandpa", "(555) 234-0199"))
		self.assertFalse(is_restricted(self.ben, None, "Lea", "555 234 0101"))
		self.assertFalse(is_restricted(self.mia, None, "Grandpa", "(555) 234-0199"))
		restriction.namesake = self.dan
		restriction.save()
		self.assertFalse(is_restricted(self.ben, None, "Grandpa", "(555) 234-0199"))

	def test_a_name_that_is_written_much_like_it_means_nobody_but_is_found(self):
		restriction = restrict(self.ben, self.dan)
		alike = ("Dan M. Testfamily", "Daniel Testfamily", "Mr. Dan Testfamily", "Testfamily-Diaz, Dan")
		for name in (*alike, "Dan Testfamily Jr."):
			with self.subTest(name):
				self.assertFalse(is_restricted(self.ben, None, name, None))
				self.assertEqual([row.name for row in find_alike(self.ben, None, name)], [restriction.name])
		for name in ("Lea M. Testfamily", "Dan", "Dan Miller", "Testfamily", None):
			with self.subTest(name):
				self.assertEqual(find_alike(self.ben, None, name), [])
		self.assertEqual(find_alike(self.ben, None, "Dan Testfamily"), [], "The restriction means this one")
		self.assertEqual(find_alike(self.mia, None, "Daniel Testfamily"), [])

	def test_a_name_in_another_script_is_compared_as_it_is(self):
		restrict(self.ben, restricted_name="सीता शर्मा")
		self.assertTrue(is_restricted(self.ben, None, "सीता  शर्मा", None))
		self.assertFalse(is_restricted(self.ben, None, "सती शर्मा", None))

	def test_a_second_entry_of_the_person_is_meant_too(self):
		"""A family, or the office, can add someone twice."""
		restrict(self.ben, self.dan)
		self.assertEqual(get_restricted_children(make_person("Dan", 40).name), {self.ben})

	def test_a_couple_with_one_phone_is_not_one_person(self):
		frappe.db.set_value("Cmp Person", self.lea, "primary_phone", "+1 555 234 0199")
		restrict(self.ben, self.dan)
		self.assertEqual(get_restricted_children(self.lea), set())
		self.assertEqual(self.get_names(self.ben), ["Lea Testfamily"])


class TestAllowedAdults(PickupTestCase):
	def test_the_adults_of_each_household_and_the_pickup_list_without_who_must_not(self):
		relationship = frappe.get_doc({"doctype": "Cmp Relation Type", "type": "Test Aunt"}).insert().name
		add_pickup(self.home, "Rosa Diaz", phone="555-0142", relationship=relationship, notes="Blue car")
		add_pickup(self.home, "dan testfamily")
		add_pickup(self.home, "A Friend", phone="555 234 0199")
		add_pickup(self.home, "Only For Mia", camper=self.mia)
		add_pickup(self.home, "Last Week", valid_until=add_days(nowdate(), -1))
		other = make_person("Omar", 45).name
		lodger = make_person("Paul", 30).name
		second = make_household("Second", {other: ADULT, lodger: OTHER_ADULT, self.ben: CHILD}).name
		add_pickup(second, "Until Today", valid_until=nowdate())

		self.assertEqual(
			self.get_names(self.ben),
			[
				"Lea Testfamily",
				"Dan Testfamily",
				"Omar Testfamily",
				"A Friend",
				"dan testfamily",
				"Rosa Diaz",
				"Until Today",
			],
		)
		restrict(self.ben, self.dan)
		self.assertEqual(
			self.get_names(self.ben), ["Lea Testfamily", "Omar Testfamily", "Rosa Diaz", "Until Today"]
		)
		self.assertIn("Dan Testfamily", self.get_names(self.mia))
		self.assertIn("Only For Mia", self.get_names(self.mia))

		rosa = next(row for row in get_allowed_adults(self.ben) if row.person_name == "Rosa Diaz")
		self.assertEqual(
			(rosa.relationship, rosa.phone, rosa.notes, rosa.person),
			(relationship, "555-0142", "Blue car", None),
		)
		self.assertTrue(rosa.pickup)

	def test_a_child_without_a_household_goes_home_with_nobody(self):
		self.assertEqual(get_allowed_adults(make_person("Finn", 9).name), [])


class TestWhatTheGateReads(PickupTestCase):
	def test_a_description_and_a_photo_and_nothing_else(self):
		frappe.db.set_value("Cmp Person", self.dan, "photo", "/private/files/dan.jpg")
		restrict(self.ben, self.dan, reason="Court order of May", description="Tall, red truck")
		restrict(self.ben, restricted_name="Someone Else", photo="/private/files/else.jpg")
		self.assertEqual(
			get_restrictions(self.ben),
			[
				{"description": "Tall, red truck", "photo": "/private/files/dan.jpg"},
				{"description": "Call the director.", "photo": "/private/files/else.jpg"},
			],
		)
		self.assertEqual(get_restrictions(self.mia), [])

	def test_a_pickup_list_counts_for_one_season(self):
		week = add_days(nowdate(), 30)
		self.assertFalse(is_confirmed(self.home, week))
		renewal_day = get_renewal_day(week)
		for day, expected in ((renewal_day, True), (add_days(renewal_day, -1), False), (nowdate(), True)):
			with self.subTest(day):
				frappe.db.set_value("Cmp Household", self.home, "pickup_confirmed_on", day)
				self.assertEqual(is_confirmed(self.home, week), expected)
		self.assertFalse(is_confirmed(self.home, add_years(week, 2)))

	def test_the_office_notes_a_list_that_came_on_paper(self):
		for profile in ("Camp Family", "Camp Nurse"):
			with self.set_user(make_user(profile)), self.subTest(profile):
				self.assertRaises(frappe.PermissionError, receive_on_paper, self.home, nowdate())
		self.assertRaises(frappe.ValidationError, receive_on_paper, self.home, add_days(nowdate(), 1))
		self.assertFalse(is_confirmed(self.home, nowdate()))
		with self.set_user(make_user("Camp Office")):
			receive_on_paper(self.home, nowdate())
			# An older paper does not take a newer one back.
			receive_on_paper(self.home, add_days(nowdate(), -900))
		self.assertTrue(is_confirmed(self.home, nowdate()))
