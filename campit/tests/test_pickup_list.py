# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The pickup list and the photo question on the Family screen: a guardian changes those of their own household,
and nobody else reads them."""

import json
from io import BytesIO

import frappe
from frappe.utils import add_days, getdate, nowdate, set_request

from campit.cmp_camp.derived import ADULT, CHILD, get_renewal_day
from campit.cmp_camp.household import get_editable_children
from campit.cmp_camp.pickup import get_allowed_adults
from campit.cmp_camp.test_pickup import restrict
from campit.family import get_family, save_person
from campit.pickup_list import (
	add_pickup,
	confirm_pickup_list,
	get_pickup_photo,
	remove_pickup,
	remove_pickup_photo,
	save_pickup,
	save_pickup_photo,
)
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_photos import get_picture
from campit.tests.test_restrictions import RestrictionTestCase

PICKUP = "Cmp Authorized Pickup"


class PickupListTestCase(RestrictionTestCase):
	def setUp(self):
		super().setUp()
		self.rosa = self.add("Rosa Diaz", phone="+1 555 234 0142")["name"]

	def add(self, name: str, user: str | None = None, **values) -> dict:
		return self.call(user or self.parent, add_pickup, name, **values)

	def get_list(self, user: str | None = None) -> dict | None:
		return self.call(user or self.parent, get_family)["pickup"]

	def get_names(self, user: str | None = None) -> list[str]:
		return [row["person_name"] for row in self.get_list(user)["people"]]


class TestTheList(PickupListTestCase):
	def test_a_guardian_keeps_the_list(self):
		relationship = frappe.get_doc({"doctype": "Cmp Relation Type", "type": "Test Aunt"}).insert().name
		until = add_days(nowdate(), 30)
		omar = self.add("omar  Reed", relationship=relationship, camper=self.lily, valid_until=until)
		self.assertEqual(
			(omar["relationship"], omar["camper"], omar["valid_until"], omar["photo"]),
			(relationship, self.lily, getdate(until), None),
		)
		self.assertEqual(self.get_names(), ["omar Reed", "Rosa Diaz"])
		self.assertEqual(self.get_list()["always"], ["Anna Testfamily", "Dan Testfamily"])
		self.assertIn(relationship, self.get_list()["relationships"])
		self.assertEqual(self.get_list()["people"], self.get_list(self.father)["people"])

		self.call(self.father, save_pickup, omar["name"], person_name="Omar Reed", camper="", valid_until="")
		[omar] = [row for row in self.get_list()["people"] if row["name"] == omar["name"]]
		self.assertEqual(
			(omar["person_name"], omar["camper"], omar["valid_until"]), ("Omar Reed", None, None)
		)
		self.assertEqual(omar["relationship"], relationship, "Nobody sent it")

		for _tap in range(2):
			self.call(self.parent, remove_pickup, omar["name"])
		self.assertEqual(self.get_names(), ["Rosa Diaz"])
		self.assertFalse(frappe.db.exists("Deleted Document", {"deleted_name": omar["name"]}))

	def test_a_second_tap_adds_nobody(self):
		self.assertEqual(self.add("Rosa Diaz", phone="+1 555 234 0142")["name"], self.rosa)
		with self.assertRaisesRegex(frappe.ValidationError, "already"):
			self.add("Rosa Diaz", phone="+1 555 234 0143")
		self.assertNotEqual(self.add("Rosa Diaz", camper=self.lily)["name"], self.rosa)

	def test_what_makes_no_sense_is_refused(self):
		for name, values in (
			(" ", {}),
			("https://evil.example", {}),
			("Omar", {"phone": "not a number"}),
			("Omar", {"phone": "+1 555 23"}),
			("Omar", {"valid_until": add_days(nowdate(), -1)}),
			("Omar", {"relationship": "No such word"}),
			("Omar", {"camper": self.clara}),
			("Omar", {"camper": self.anna}),
		):
			with self.subTest(name, **values):
				self.assert_refused(self.parent, add_pickup, name, **values)

	def test_nobody_else_reads_or_changes_it(self):
		"""A neighbor, an Other Adult of the house, and someone without a household."""
		nobody = make_user("Camp Family")
		make_person("Hal", 40, user=nobody)
		calls = (
			(add_pickup, "Omar Reed"),
			(save_pickup, self.rosa, "Omar Reed"),
			(remove_pickup, self.rosa),
			(confirm_pickup_list, [self.rosa]),
			(save_pickup_photo, self.rosa),
			(remove_pickup_photo, self.rosa),
			(get_pickup_photo, self.rosa),
		)
		for user in (self.lodger, self.neighbor, nobody):
			self.assertNotIn("Rosa", json.dumps(self.call(user, get_family), default=str))
			for method, *args in calls:
				if user == self.neighbor and method == add_pickup:
					continue
				with self.subTest(method.__name__, user=user):
					self.assert_refused(user, method, *args)
		self.assertIsNone(self.get_list(self.lodger))
		self.assertEqual(self.get_names(), ["Rosa Diaz"])

	def test_each_household_of_a_child_has_its_own_list(self):
		eve = make_user("Camp Family")
		make_household("Reed", {make_person("Eve", 39, user=eve).name: ADULT, self.ben: CHILD})
		self.add("Omar Reed", eve)
		self.assertEqual(self.get_names(eve), ["Omar Reed"])
		self.assertEqual(self.get_names(), ["Rosa Diaz"])
		self.assertEqual(
			[row.person_name for row in get_allowed_adults(self.ben) if row.pickup],
			["Omar Reed", "Rosa Diaz"],
		)

	def test_a_restricted_guardian_has_no_list_not_even_for_the_other_child(self):
		self.add("Omar Reed", camper=self.lily)
		restrict(self.ben, self.dan)
		self.assertIn(self.lily, get_editable_children(self.father))
		self.assertIsNone(self.get_list(self.father))
		for method, *args in (
			(add_pickup, "Dan Testfamily"),
			(save_pickup, self.rosa, "Dan Testfamily"),
			(remove_pickup, self.rosa),
			(confirm_pickup_list, [self.rosa]),
			(get_pickup_photo, self.rosa),
		):
			with self.subTest(method.__name__):
				words = self.assert_refused(self.father, method, *args)
				self.assertEqual(words, self.assert_refused(self.lodger, method, *args))
		self.assertEqual(len(self.get_names()), 2)

	def test_the_family_reads_nothing_of_a_restriction(self):
		restrict(self.ben, restricted_name="Rosa Diaz", description="Red truck")
		frappe.clear_messages()
		answer = json.dumps(self.call(self.parent, get_family), default=str)
		self.assertIn("Rosa Diaz", answer)
		self.assertNotIn("Red truck", answer)
		self.assertNotIn("Rosa Diaz", [row.person_name for row in get_allowed_adults(self.ben)])
		self.call(self.parent, save_pickup, self.rosa, phone="+1 555 234 0143")
		self.assertEqual(frappe.get_all("Notification Log", {"for_user": self.parent}), [])
		self.assertFalse(frappe.local.message_log)


class TestConfirm(PickupListTestCase):
	def test_the_button_sets_the_day(self):
		self.assertFalse(self.get_list()["is_confirmed"])
		self.call(self.parent, confirm_pickup_list, [self.rosa])
		found = self.get_list(self.father)
		self.assertEqual((found["is_confirmed"], found["confirmed_on"]), (True, getdate()))

	def test_nobody_confirms_a_list_that_they_did_not_see(self):
		seen = [row["name"] for row in self.get_list()["people"]]
		self.add("Omar Reed", self.father)
		with self.assertRaisesRegex(frappe.ValidationError, "in the meantime"):
			self.call(self.parent, confirm_pickup_list, seen)
		self.assertFalse(self.get_list()["is_confirmed"])

	def test_a_new_season_asks_again(self):
		self.call(self.parent, confirm_pickup_list, [self.rosa])
		start = frappe.db.get_value("Cmp Session", self.session.name, "start_date")
		for days, expected in ((0, True), (-1, False)):
			day = min(add_days(get_renewal_day(start), days), getdate())
			frappe.db.set_value("Cmp Household", self.home, "pickup_confirmed_on", day)
			self.assertEqual(self.get_list()["is_confirmed"], expected)

	def test_a_camp_week_far_away_does_not_ask_today(self):
		self.call(self.parent, confirm_pickup_list, [self.rosa])
		far = {"start_date": add_days(nowdate(), 800), "end_date": add_days(nowdate(), 805)}
		frappe.db.set_value("Cmp Session", self.session.name, far)
		self.assertTrue(self.get_list()["is_confirmed"])


class TestPhotos(PickupListTestCase):
	def upload(self, user: str, pickup: str):
		set_request(method="POST", path="/", data={"file": (BytesIO(get_picture()), "rosa.jpg")})
		self.addCleanup(frappe.local.response.clear)
		self.addCleanup(delattr, frappe.local, "request")
		self.call(user, save_pickup_photo, pickup)

	def test_the_photo_of_an_entry_is_for_the_guardians(self):
		self.upload(self.parent, self.rosa)
		[rosa] = self.get_list()["people"]
		self.assertIn(f"get_pickup_photo?pickup={self.rosa}", rosa["photo"])
		file = frappe.db.get_value(PICKUP, self.rosa, "photo")
		self.assertTrue(file.startswith("/private/files/"))
		self.call(self.father, get_pickup_photo, self.rosa)
		self.assertEqual(frappe.local.response.content_type, "image/jpeg")
		for user in (self.neighbor, self.lodger):
			with self.subTest(user):
				self.assertRaises(frappe.DoesNotExistError, self.call, user, get_pickup_photo, self.rosa)
		restrict(self.ben, self.dan)
		self.assertRaises(frappe.DoesNotExistError, self.call, self.father, get_pickup_photo, self.rosa)

		self.call(self.parent, remove_pickup_photo, self.rosa)
		self.assertFalse(frappe.db.exists("File", {"file_url": file}))
		self.assertIsNone(self.get_list()["people"][0]["photo"])


class TestPhotoQuestion(PickupListTestCase):
	def test_a_guardian_answers_for_each_child(self):
		ben = self.call(self.parent, get_family)["children"][0]
		self.assertFalse(ben["photo_permission"])
		self.call(self.parent, save_person, self.ben, photo_permission="Not Allowed")
		self.assertEqual(frappe.db.get_value("Cmp Person", self.ben, "photo_permission"), "Not Allowed")
		self.assertFalse(frappe.db.get_value("Cmp Person", self.lily, "photo_permission"))
		self.assert_refused(self.neighbor, save_person, self.ben, photo_permission="Allowed")
		self.assert_refused(self.lodger, save_person, self.ben, photo_permission="Allowed")
		self.assert_refused(self.parent, save_person, self.ben, photo_permission="Perhaps")
		[child] = [
			child for child in self.call(self.lodger, get_family)["children"] if child["name"] == self.ben
		]
		self.assertNotIn("photo_permission", child)
