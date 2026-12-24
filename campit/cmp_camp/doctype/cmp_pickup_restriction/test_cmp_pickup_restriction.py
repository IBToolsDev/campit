# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the office decides about a restriction, and that nothing which happens later gives the person a way back."""

import json
from unittest.mock import patch

import frappe
from frappe.client import set_value
from frappe.desk.form.load import getdoc
from frappe.desk.form.save import savedocs
from frappe.model.rename_doc import update_document_title
from frappe.utils import add_days, nowdate

from campit.accounts import get_address
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.household import can_edit, get_guardians, members
from campit.cmp_camp.pickup import get_allowed_adults, get_restricted_children, is_confirmed
from campit.cmp_camp.test_pickup import add_pickup, restrict
from campit.family import add_person, get_family, save_person
from campit.home import get_pass
from campit.pickup_list import add_pickup as add_to_list
from campit.pickup_list import confirm_pickup_list, save_pickup
from campit.sealed import SealedError
from campit.tests.logs import log_error
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_restrictions import RestrictionTestCase

DOCTYPE = "Cmp Pickup Restriction"


class OfficeTestCase(RestrictionTestCase):
	def settle(self, restriction, choice: str, user: str | None = None, household: str | None = None):
		answer = {"household": household or self.home, "person": self.dan, "choice": choice}
		restriction = frappe.get_doc(DOCTYPE, restriction.name)
		self.call(user or self.manager, restriction.settle, [answer])
		return restriction.reload()

	def get_registration(self) -> tuple:
		return frappe.db.get_value("Cmp Registration", self.registration.name, ("household", "person"))

	def merge(self, doctype: str, old: str, new: str):
		with self.set_user(self.manager):
			update_document_title(doctype=doctype, docname=old, name=new, merge=True)


class TestWhoLeaves(OfficeTestCase):
	def setUp(self):
		super().setUp()
		self.eve = make_person("Eve", 39, user=make_user("Camp Family")).name

	def test_the_office_reads_who_is_in_a_household_with_the_child(self):
		restriction = restrict(self.ben, restricted_name="Dan Testfamily")
		[clash] = restriction.get_clashes()
		self.assertEqual((clash["person"], clash["household"]), (self.dan, self.home))
		self.assertEqual(
			(clash["is_linked"], clash["is_only_guardian"], clash["has_other_home"]), (False, False, False)
		)
		self.assertEqual(restrict(self.clara, self.dan).get_clashes(), [])

		make_household("Reed", {self.eve: ADULT, self.ben: CHILD})
		household = frappe.get_doc("Cmp Household", self.home)
		household.members[0].is_guardian = 0
		household.save()
		restriction.restricted_person = self.dan
		[clash] = restriction.get_clashes()
		self.assertEqual(
			(clash["is_linked"], clash["is_only_guardian"], clash["has_other_home"]), (True, True, True)
		)

	def test_the_person_leaves_the_home_of_the_child(self):
		frappe.db.set_value("Cmp Registration", self.registration.name, "person", self.dan)
		restriction = restrict(self.ben, restricted_name="Dan Testfamily")
		self.assertEqual(self.get_registration(), (self.home, self.anna))
		restriction = self.settle(restriction, "person")
		self.assertEqual(restriction.restricted_person, self.dan)
		self.assertNotIn(self.dan, members(self.home))
		self.assertIn(self.ben, members(self.home))
		self.assertFalse(can_edit(self.father, self.lily))
		self.assertTrue(can_edit(self.parent, self.ben))
		self.assertEqual(restriction.get_clashes(), [])
		# A second tap changes nothing.
		self.settle(restriction, "person")

	def test_the_child_leaves_the_home_of_the_person_with_the_registrations(self):
		"""Anna lives with Dan here, and Eve is the other parent."""
		over = self.make_later_week()
		past = self.register(self.ben, over)
		dates = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -4)}
		frappe.db.set_value("Cmp Session", over.name, dates)
		restriction = restrict(self.ben, self.dan)
		self.assertRaisesRegex(
			frappe.ValidationError, "First put the child", self.settle, restriction, "child"
		)
		self.assertIn(self.ben, members(self.home))

		reed = make_household("Reed", {self.eve: ADULT, self.ben: CHILD}).name
		self.settle(restriction, "child")
		self.assertNotIn(self.ben, members(self.home))
		self.assertIn(self.dan, members(self.home))
		self.assertEqual(self.get_registration(), (reed, self.eve))
		self.assertFalse(can_edit(self.parent, self.ben), "His partner still changes the child")
		self.assert_refused(self.parent, get_pass, self.registration.name)
		mother = frappe.db.get_value("Cmp Person", self.eve, "user")
		self.assertEqual([card["attendee"] for card in self.get_cards(mother)], [self.ben])
		self.assertEqual(
			frappe.db.get_value("Cmp Registration", past.name, "household"), self.home, "The past stays"
		)

	def test_somebody_else_with_the_same_name_gets_everything_back(self):
		restriction = restrict(self.ben, restricted_name="Dan Testfamily")
		self.assertEqual(get_restricted_children(self.dan), {self.ben})
		restriction = self.settle(restriction, "namesake")
		self.assertEqual((restriction.namesake, restriction.restricted_person), (self.dan, None))
		self.assertTrue(can_edit(self.father, self.ben))
		self.assertEqual(restriction.get_clashes(), [])
		self.assertIn(self.dan, members(self.home))

		restriction.restricted_name = "Daniel Testfamily"
		restriction.save()
		self.assertIsNone(restriction.namesake, "The answer was about the other name")

	def test_the_restricted_person_is_nobody_else(self):
		restriction = restrict(self.ben, self.dan)
		self.assertRaises(frappe.ValidationError, self.settle, restriction, "namesake")
		self.assertRaises(frappe.ValidationError, self.settle, restriction, "everybody")

	def test_only_a_camp_manager_decides(self):
		restriction = restrict(self.ben, self.dan)
		for user in (self.father, self.parent, make_user("Camp Nurse"), make_user("Camp Treasurer")):
			with self.subTest(user):
				self.assertRaises(frappe.PermissionError, self.settle, restriction, "person", user)
		self.assertIn(self.dan, members(self.home))

	def test_a_restriction_that_is_over_changes_nothing(self):
		frappe.db.set_value("Cmp Registration", self.registration.name, "person", self.dan)
		restriction = restrict(self.ben, self.dan, valid_until=add_days(nowdate(), -1))
		self.assertEqual(self.get_registration()[1], self.dan)
		self.assertEqual(restriction.get_clashes(), [])


class TestThePickupList(OfficeTestCase):
	"""Dan had a say about who may collect Ben until the restriction."""

	def setUp(self):
		super().setUp()
		self.call(self.parent, add_to_list, "Rosa Diaz")
		self.nina = self.call(self.father, add_to_list, "Nina Newwife")["name"]
		self.confirm(self.father)

	def confirm(self, user: str):
		self.call(user, confirm_pickup_list, [row["name"] for row in self.get_list()])

	def get_list(self) -> list[dict]:
		return self.call(self.parent, get_family)["pickup"]["people"]

	def is_confirmed(self, household: str | None = None) -> bool:
		return is_confirmed(household or self.home, nowdate())

	def test_the_other_guardian_looks_at_the_list_again(self):
		self.assertTrue(self.is_confirmed())
		restriction = restrict(self.ben, self.dan)
		self.assertFalse(self.is_confirmed())
		[notice] = self.get_notices()
		self.assertIn("wrote <strong>Nina Newwife</strong> on the pickup list", notice)

		self.confirm(self.parent)
		self.settle(restriction, "person")
		restriction.reload().update({"description": "Tall"}).save()
		self.assertTrue(self.is_confirmed(), "She has seen the list since then")
		self.assertEqual(self.get_notices(), [notice])

	def test_a_typed_name_and_a_restriction_that_comes_back_ask_too(self):
		restriction = restrict(self.ben, restricted_name="Dan Testfamily", valid_until="2020-01-01")
		self.assertTrue(self.is_confirmed())
		restriction.update({"valid_until": None}).save()
		self.assertFalse(self.is_confirmed())
		self.assertEqual(len(self.get_notices()), 1)

	def test_what_he_wrote_before_he_left_the_household_counts(self):
		rosa = next(row["name"] for row in self.get_list() if row["person_name"] == "Rosa Diaz")
		self.call(self.father, save_pickup, rosa, person_name="Olive Hale")
		self.call(self.father, add_to_list, "Dan Testfamily")
		self.confirm(self.father)
		frappe.get_doc("Cmp Household", self.home).remove_member(self.dan)
		restrict(self.ben, self.dan)
		self.assertFalse(self.is_confirmed())
		notices = self.get_notices()
		self.assertEqual(len(notices), 3)
		for number, name in enumerate(("Nina Newwife", "Olive Hale", "Dan Testfamily")):
			self.assertIn(name, notices[number])
		self.assertIn("is on the pickup list", notices[2])

	def test_the_managers_look_at_a_name_that_is_much_like_his(self):
		"""Daniel Testfamily can be Dan, and he can be a cousin."""
		self.call(self.parent, add_to_list, "Daniel Testfamily")
		restrict(self.ben, self.dan)
		self.call(self.parent, add_to_list, "Mr. Dan M. Testfamily", camper=self.ben)
		self.call(self.parent, add_to_list, "Dana Testfamily", camper=self.lily)
		alike = [notice for notice in self.get_notices() if "Look whether this is" in notice]
		self.assertEqual(len(alike), 2)
		for name, notice in zip(("Daniel Testfamily", "Mr. Dan M. Testfamily"), alike, strict=True):
			self.assertIn(f"<strong>{name}</strong> is on the pickup list", notice)
		allowed = [row.person_name for row in get_allowed_adults(self.ben)]
		self.assertIn("Daniel Testfamily", allowed)
		self.assertNotIn("Dan Testfamily", allowed)
		self.assertEqual(frappe.get_all("Notification Log", {"for_user": self.parent}), [])

	def test_the_managers_choose_an_adult_at_home_whose_name_the_office_typed_otherwise(self):
		restriction = restrict(self.ben, restricted_name="Daniel Testfamily")
		self.assertEqual(get_restricted_children(self.dan), set())
		[notice] = self.get_notices()
		self.assertIn("<strong>Dan Testfamily</strong> is an adult in a household of", notice)
		restriction.update({"restricted_person": self.dan}).save()
		self.assertEqual(get_restricted_children(self.dan), {self.ben})
		self.assertFalse([text for text in self.get_notices()[1:] if "is an adult in" in text])

	def test_a_list_that_he_had_nothing_to_do_with_stays(self):
		reed = make_household("Reed", {make_person("Eve", 39).name: ADULT, self.ben: CHILD}).name
		frappe.db.set_value("Cmp Household", reed, "pickup_confirmed_on", nowdate())
		restrict(self.ben, self.dan)
		self.assertTrue(self.is_confirmed(reed))
		self.assertFalse(self.is_confirmed())


class TestNoWayBack(OfficeTestCase):
	def test_a_new_name_in_the_app_helps_nobody(self):
		restriction = restrict(self.ben, restricted_name="Dan Testfamily")
		self.call(self.father, save_person, self.dan, first_name="Omar", last_name="Stone")
		self.assertEqual(get_restricted_children(self.dan), {self.ben})
		self.assertEqual(restriction.reload().restricted_person, self.dan)
		self.assertEqual(restriction.restricted_name, "Dan Testfamily", "His old name is meant too")
		self.assertEqual(len(self.get_notices()), 1)

	def test_a_new_name_of_a_second_entry_helps_nobody(self):
		restrict(self.ben, make_person("Dan", 41).name)
		self.call(self.father, save_person, self.dan, first_name="Omar")
		self.assertEqual(get_restricted_children(self.dan), {self.ben})
		self.assertEqual(frappe.db.count(DOCTYPE, {"child": self.ben}), 2)

	def test_a_namesake_elsewhere_takes_the_restriction_nowhere(self):
		restriction = restrict(self.ben, restricted_name="Dan Testfamily")
		other = make_user("Camp Family")
		dan = make_person("Dan", 30, user=other).name
		self.call(other, save_person, dan, first_name="Omar")
		self.assertIsNone(restriction.reload().restricted_person)
		self.assertEqual(get_restricted_children(self.dan), {self.ben})
		self.assertEqual(len(self.get_notices()), 1)

	def test_a_guardian_who_adds_him_again_gives_him_nothing(self):
		restriction = self.settle(restrict(self.ben, self.dan), "person")
		new = self.call(self.parent, add_person, "Dan", "Testfamily", household_role=ADULT)["name"]
		self.assertEqual(get_restricted_children(new), {self.ben})
		self.assertIn(new, get_guardians(self.home))
		[notice] = self.get_notices()
		self.assertIn("in one household", notice)
		[clash] = restriction.get_clashes()
		self.assertEqual((clash["person"], clash["is_linked"]), (new, False))

	def test_two_people_made_one(self):
		restrict(self.ben, restricted_name="Dan Testfamily")
		twin = make_person("Daniel", 41, last_name="Stone").name
		self.merge("Cmp Person", self.dan, twin)
		self.assertIn(twin, members(self.home))
		self.assertEqual(get_restricted_children(twin), {self.ben})

	def test_two_entries_of_the_child_made_one(self):
		restriction = restrict(self.ben, self.dan)
		pickup = add_pickup(self.home, "Rosa Diaz", camper=self.ben)
		twin = make_person("Benjamin", 9).name
		self.merge("Cmp Person", self.ben, twin)
		self.assertEqual(get_restricted_children(self.dan), {twin})
		self.assertEqual(restriction.reload().child_name, "Benjamin Testfamily")
		self.assertEqual(pickup.reload().camper, twin)

	def test_two_households_made_one(self):
		"""The child of the restriction and the restricted person come together again."""
		self.settle(restrict(self.ben, self.dan), "person")
		alone = make_household("Alone", {self.dan: ADULT}, pickup_confirmed_on=nowdate()).name
		add_pickup(alone, "Rosa Diaz")
		add_pickup(self.home, "Omar Reed")
		self.merge("Cmp Household", alone, self.home)
		self.assertIn(self.dan, members(self.home))
		self.assertFalse(can_edit(self.father, self.ben))
		self.assertEqual(self.get_cards(self.father), [])
		self.assertEqual(
			set(frappe.get_all("Cmp Authorized Pickup", filters={"family": self.home}, pluck="person_name")),
			{"Rosa Diaz", "Omar Reed"},
		)
		self.assertIsNone(frappe.db.get_value("Cmp Household", self.home, "pickup_confirmed_on"))

	def test_a_child_who_moves_to_him(self):
		restriction = self.settle(restrict(self.ben, self.dan), "person")
		alone = make_household("Alone", {self.dan: ADULT}).name
		ben = frappe.get_doc("Cmp Person", self.ben)
		ben.family = alone
		self.call(self.manager, ben.save)
		self.assertEqual(members(alone), [self.dan, self.ben])
		self.assertFalse(can_edit(self.father, self.ben))
		[clash] = restriction.get_clashes()
		self.assertTrue(clash["is_only_guardian"])


class TestWhoReadsOfIt(OfficeTestCase):
	def get_onload(self, user: str) -> dict:
		frappe.local.response.pop("docs", None)
		self.call(user, getdoc, "Cmp Person", self.ben)
		return frappe.local.response.docs[0].get("__onload")

	def test_the_page_of_the_child_tells_a_camp_manager_and_nobody_else(self):
		restriction = restrict(self.ben, self.dan)
		self.assertEqual(self.get_onload(self.manager)["pickup_restrictions"], [restriction.name])
		for profile in ("Camp Nurse", "Camp Treasurer"):
			with self.subTest(profile):
				self.assertNotIn("pickup_restrictions", self.get_onload(make_user(profile)) or {})
		frappe.db.set_value(DOCTYPE, restriction.name, "valid_until", "2020-01-01")
		self.assertEqual(self.get_onload(self.manager)["pickup_restrictions"], [])

	def test_the_managers_hear_of_a_pickup_list_with_the_person(self):
		restrict(self.ben, self.dan, reason="Court order of May")
		with self.set_user(self.father):
			add_pickup_for_family(self.home, "Grandpa", "555 000 0000")
			self.assertEqual(self.get_notices(), [])
			add_pickup_for_family(self.home, "dan testfamily", None)
		[notice] = self.get_notices()
		self.assertIn("pickup list", notice)
		self.assertNotIn("Court", notice)

	def test_a_new_restriction_finds_the_person_on_the_list(self):
		add_pickup(self.home, "Omar Reed")
		restrict(self.ben, restricted_name="omar reed")
		self.assertEqual(len(self.get_notices()), 1)

	def test_the_files_are_private(self):
		for field in ("photo", "court_order"):
			with self.subTest(field), self.assertRaises(frappe.ValidationError):
				restrict(self.ben, self.dan, **{field: "/files/order.pdf"})

	def test_an_error_keeps_nothing_of_it(self):
		"""Frappe writes the whole request into its Error Log."""
		restriction = restrict(self.ben, self.dan, reason="Court order of May")
		answer = [{"household": self.home, "person": self.dan, "choice": "person"}]
		calls = (
			lambda: savedocs(json.dumps(restriction.as_dict(), default=str), "Save"),
			lambda: set_value(DOCTYPE, restriction.name, "reason", "Court order of June"),
			lambda: restriction.settle(answer),
			lambda: get_restricted_children(self.dan),
		)
		self.addCleanup(setattr, frappe.local, "form_dict", frappe.local.form_dict)
		frappe.local.form_dict = frappe._dict(doc=restriction.as_json())
		broken = patch("campit.cmp_camp.pickup.get_names", side_effect=RuntimeError("Court order of May"))
		for number, call in enumerate(calls):
			with self.subTest(number), self.set_user(self.manager), broken:
				try:
					call()
				except Exception as error:
					self.assertTrue(isinstance(error, SealedError) or "Court order" in str(error))
					if not isinstance(error, SealedError):
						log = log_error(str(error))
						self.assertIn("line", log.error)
						self.assertNotIn("Court order", str(log.as_dict()))
				else:
					self.fail("The error did not come")


def add_pickup_for_family(household: str, person_name: str, phone: str | None):
	pickup = {
		"doctype": "Cmp Authorized Pickup",
		"family": household,
		"person_name": person_name,
		"phone": phone,
	}
	return frappe.get_doc(pickup).insert(ignore_permissions=True)
