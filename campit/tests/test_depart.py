# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Leaving: with whom a child goes home, and each way in which the child stays instead."""

from unittest.mock import patch

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, nowdate

from campit.arrive import check_in, find_arrivals, undo
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED, UNDONE
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	make_group,
	make_organization,
)
from campit.cmp_camp.on_site import CHECK_IN, get_not_released
from campit.cmp_camp.test_pickup import add_pickup, restrict
from campit.cmp_health.as_needed import get_camper
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE, NURSE
from campit.cmp_staff.test_duty import set_name
from campit.depart import end_stays, find_departures, get_collector_photo, release
from campit.photos import get_small_photo
from campit.pickup_list import remove_pickup
from campit.roles import grant_camp_access
from campit.tests.clock import at
from campit.tests.people import forget_user, make_household, make_person, make_user
from campit.tests.reads import answer
from campit.tests.test_arrive import NOT_FOUND, ONLY_A_MANAGER, GateTestCase
from campit.tests.test_orders import make_key
from campit.tests.test_photos import get_picture

CALL_THE_DIRECTOR = "This adult is not on the list of {0}. Call the director."
# In what an answer, an error and a notice must not have.
REASON, WANTED = "Quaggaverdict", "Zebulon Quagga"
NOTICE = "Notification Log"


class DepartTestCase(GateTestCase):
	"""Ben and Mia are here since this morning. Rosa may collect both of them."""

	def setUp(self):
		super().setUp()
		self.rosa = add_pickup(self.home, "Rosa Diaz", phone="555 234 0142", notes="Blue car")
		self.ben_in, self.mia_in = self.bring(self.bens), self.bring(self.mias)

	def bring(self, *registrations: Document, moment: str = "09:00", days: int = 0) -> str:
		with at(f"{self.day(days)} {moment}"):
			result = self.arrive(*registrations, user=DIRECTOR, override_reason="They are here")
		self.assertEqual(result["stopped"], [])
		return result["arrived"][0]["check_in"]

	def get_card(self, search: str = "Ben", user: str = GATE, **values) -> dict:
		result = self.call(self.users[user], find_departures, search, **values)
		[card] = [card for card in result["cards"] if card["title"] == "Hillcrest"]
		return card

	def get_person(self, search: str = "Ben", user: str = GATE) -> dict:
		card = self.get_card(search, user)
		return next(person for person in card["people"] if person["name"].startswith(search))

	def let_go(self, check_ins, user: str = GATE, **values) -> dict:
		check_ins = [check_ins] if isinstance(check_ins, str) else check_ins
		return self.call(self.users[user], release, check_ins, **values)

	def give(self, check_ins, key: str, user: str = GATE, **values) -> dict:
		"""Release *check_ins* with one tap on the adult *key* and one on Release."""
		return self.let_go(check_ins, user, adult={"key": key}, **values)

	def assert_stays(self, why: str, *check_ins: str, can_override: bool = False, **values) -> None:
		"""Nobody of *check_ins* leaves, and the gate reads *why*."""
		result = self.let_go(list(check_ins), **values)
		self.assertEqual(result["released"], [])
		self.assertEqual([row["why"] for row in result["stopped"]], [why] * len(check_ins))
		self.assertEqual({row["can_override"] for row in result["stopped"]}, {can_override})
		for name in check_ins:
			self.assertEqual(frappe.db.get_value(CHECK_IN, name, "status"), ON_SITE)

	def assert_left(self, check_in_: str, **values) -> None:
		doc = frappe.get_doc(CHECK_IN, check_in_)
		self.assertEqual(doc.status, RELEASED)
		self.assertEqual({field: doc.get(field) for field in values}, values)


class TestTheList(DepartTestCase):
	def test_one_tap_on_the_adult_and_one_on_release(self):
		card = self.get_card()
		adults = {adult["name"]: adult for adult in card["adults"]}
		self.assertEqual(list(adults), ["Lea Testfamily", "Dan Testfamily", "Rosa Diaz"])
		self.assertEqual(
			adults["Rosa Diaz"],
			{
				"key": self.rosa.name,
				"name": "Rosa Diaz",
				"relationship": None,
				"notes": "Blue car",
				"photo": None,
			},
		)
		# A phone number would tell somebody who stands beside the volunteer.
		self.assertNotIn("0142", frappe.as_json(card))
		result = self.give([self.ben_in, self.mia_in], self.rosa.name)
		self.assertEqual(
			result,
			{
				"released": [
					{"check_in": self.ben_in, "name": "Ben Testfamily"},
					{"check_in": self.mia_in, "name": "Mia Testfamily"},
				],
				"stopped": [],
			},
		)
		self.assert_left(
			self.ben_in,
			collected_by_name="Rosa Diaz",
			authorized_pickup=self.rosa.name,
			collected_by=None,
			released_by=self.users[GATE],
			overridden_by=None,
			override_reason=None,
		)
		person = self.get_person()
		self.assertEqual((person["left"]["with"], person["left"]["by"]), ("Rosa Diaz", "Joel Testfamily"))
		self.assertEqual((person["adults"], person["can_undo"]), ([], True))

	def test_the_list_is_read_again_when_the_tap_arrives(self):
		"""The card was on the screen, and the list changed before the tap."""
		self.assertIn(self.rosa.name, self.get_person()["adults"])
		why = CALL_THE_DIRECTOR.format("Ben Testfamily")
		for name, change in {
			"taken off": lambda: self.rosa.delete(),
			"over since yesterday": lambda: self.rosa.db_set("valid_until", self.day(-1)),
			"for the sister alone": lambda: self.rosa.db_set("camper", self.mia.name),
			"restricted": lambda: restrict(self.ben.name, restricted_name="Rosa Diaz", reason=REASON),
		}.items():
			with self.subTest(name):
				frappe.db.savepoint("campit_change")
				change()
				self.assert_stays(why, self.ben_in, adult={"key": self.rosa.name})
				frappe.db.rollback(save_point="campit_change")
		self.rosa.db_set("valid_until", nowdate())
		self.assertEqual(len(self.give(self.ben_in, self.rosa.name)["released"]), 1)

	def test_a_parent_who_left_the_household_or_got_a_restriction(self):
		restrict(self.ben.name, self.dan.name, reason=REASON)
		result = self.give([self.ben_in, self.mia_in], self.dan.name)
		self.assertEqual([row["name"] for row in result["released"]], ["Mia Testfamily"])
		[stop] = result["stopped"]
		self.assertEqual(
			stop,
			{
				"check_in": self.ben_in,
				"name": "Ben Testfamily",
				"why": CALL_THE_DIRECTOR.format("Ben Testfamily"),
				"can_override": False,
				"asks_again": False,
			},
		)
		home = frappe.get_doc("Cmp Household", self.home)
		home.members = [row for row in home.members if row.member != self.lea.name]
		home.primary_contact = None
		home.save()
		self.assert_stays(
			CALL_THE_DIRECTOR.format("Ben Testfamily"), self.ben_in, adult={"key": self.lea.name}
		)

	def test_an_adult_who_may_take_two_of_three(self):
		pia = make_person("Pia", 5)
		home = frappe.get_doc("Cmp Household", self.home)
		home.append("members", {"member": pia.name, "household_role": CHILD})
		home.save()
		pia_in = self.bring(self.register(pia))
		neighbor = add_pickup(self.home, "Naomi Near", camper=self.ben.name)
		friend = add_pickup(self.home, "Naomi Near", camper=self.mia.name)
		card = self.get_card()
		keys = {person["name"]: person["adults"] for person in card["people"]}
		self.assertIn(neighbor.name, keys["Ben Testfamily"])
		self.assertNotIn(neighbor.name, keys["Mia Testfamily"] + keys["Pia Testfamily"])
		result = self.give([self.ben_in, self.mia_in, pia_in], self.rosa.name)
		self.assertEqual(len(result["released"]), 3)
		self.call(self.users[GATE], undo, self.mia_in, "Not her", RELEASED)
		self.assert_stays(
			CALL_THE_DIRECTOR.format("Mia Testfamily"), self.mia_in, adult={"key": neighbor.name}
		)
		self.assertEqual(len(self.give(self.mia_in, friend.name)["released"]), 1)

	def test_a_key_from_the_card_of_another_child(self):
		omar, paul = make_person("Omar", 45), make_person("Paul", 8)
		other = make_household("Oakdale", {omar.name: ADULT, paul.name: CHILD}).name
		self.bring(self.register(paul))
		stranger = add_pickup(other, "Sela Stone")
		why = CALL_THE_DIRECTOR.format("Ben Testfamily")
		for key in (omar.name, stranger.name, "Rosa Diaz", self.ben.name, self.home, "x"):
			with self.subTest(key):
				self.assert_stays(why, self.ben_in, adult={"key": key})
		for adult in (None, {}, {"key": ""}, {"key": None}):
			with self.subTest(adult=adult):
				self.assert_stays("Choose who takes Ben Testfamily home.", self.ben_in, adult=adult)

	def test_divorced_parents_of_two_households(self):
		noah = make_person("Noah", 41)
		add_pickup(make_household("Lakeside", {noah.name: ADULT, self.ben.name: CHILD}).name, "Greta Grand")
		names = [adult["name"] for adult in self.get_card()["adults"]]
		self.assertIn("Noah Testfamily", names)
		self.assertIn("Greta Grand", names)
		self.assertEqual(len(self.give(self.ben_in, noah.name)["released"]), 1)
		self.call(self.users[GATE], undo, self.ben_in, "Not yet", RELEASED)
		restrict(self.ben.name, noah.name, description="Tall, red beard", reason=REASON)
		card = self.get_card()
		self.assertNotIn("Noah Testfamily", [adult["name"] for adult in card["adults"]])
		self.assert_stays(CALL_THE_DIRECTOR.format("Ben Testfamily"), self.ben_in, adult={"key": noah.name})
		self.assertEqual(len(self.give(self.ben_in, self.lea.name)["released"]), 1)

	def test_a_name_from_the_app_of_a_volunteer_is_refused(self):
		for adult in ({"name": "Rosa Diaz"}, {"name": "Rosa Diaz", "key": self.rosa.name}):
			self.assert_refused(
				self.users[GATE], ONLY_A_MANAGER, release, [self.ben_in], adult, "Dad called", True
			)
		self.assertEqual(frappe.db.get_value(CHECK_IN, self.ben_in, "status"), ON_SITE)

	def test_what_the_app_never_sends(self):
		for adult in ("[]", [], '["x"]', 7, '"Rosa"'):
			with self.subTest(adult=adult):
				try:
					result = self.let_go(self.ben_in, adult=adult)
				except (frappe.PermissionError, frappe.ValidationError, frappe.FrappeTypeError):
					continue
				self.assertEqual(result["released"], [])
		self.assert_refused(self.users[GATE], NOT_FOUND, release, [self.ben_in, "CCIN-999999"])

	def test_a_volunteer_who_must_not_take_the_child(self):
		"""They find the sister alone, get no photo, and cannot release him with the name of the row either."""
		restrict(self.ben.name, self.people[GATE].name, reason=REASON)
		self.assertEqual([person["name"] for person in self.get_card("Mia")["people"]], ["Mia Testfamily"])
		self.assertEqual(self.call(self.users[GATE], find_departures, "Ben")["cards"], [])
		self.assertNotIn("Ben", frappe.as_json(self.call(self.users[GATE], find_departures)))
		adult = {"key": self.rosa.name}
		self.assert_refused(self.users[GATE], NOT_FOUND, release, [self.mia_in, self.ben_in], adult)
		self.assertEqual(frappe.db.get_value(CHECK_IN, self.mia_in, "status"), ON_SITE)
		self.assert_refused(self.users[GATE], NOT_FOUND, get_collector_photo, self.ben_in, self.rosa.name)
		self.assert_refused(self.users[GATE], NOT_FOUND, undo, self.ben_in, "Why")


class TestManyFamilies(DepartTestCase):
	def test_a_search_asks_the_database_no_more_often_when_the_camp_grows(self):
		"""With 200 households it takes a tenth of a second."""

		def count(method) -> int:
			with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
				self.assertEqual(len(self.call(self.users[GATE], method, "Ben")["cards"]), 1)
			return sql.call_count

		methods = (find_arrivals, find_departures)
		# The first one fills the caches of Frappe.
		_first, before = ([count(method) for method in methods] for _time in range(2))
		for number in range(8):
			child = make_person(f"Kid{number}", 9)
			make_household("Oakdale", {make_person("Vera", 50).name: ADULT, child.name: CHILD})
			self.bring(self.register(child))
		self.assertEqual([count(method) for method in methods], before)


class TestTheRedStop(DepartTestCase):
	def setUp(self):
		super().setUp()
		file = {"doctype": "File", "file_name": "wanted.jpg", "is_private": 1}
		self.photo = frappe.get_doc({**file, "content": get_picture((40, 40))}).insert().file_url
		self.restriction = restrict(
			self.ben.name,
			restricted_name=WANTED,
			description="Tall, red beard",
			reason=REASON,
			photo=self.photo,
		)

	def test_what_the_gate_reads(self):
		card = self.get_card()
		people = {person["name"]: person for person in card["people"]}
		[stop] = people["Ben Testfamily"]["stops"]
		self.assertEqual(stop["description"], "Tall, red beard")
		self.assertEqual(people["Mia Testfamily"]["stops"], [])
		# For every adult who comes, because the gate cannot know who stands there.
		self.assertEqual(len(people["Ben Testfamily"]["adults"]), 3)
		self.call(self.users[GATE], get_collector_photo, self.ben_in, self.get_key(stop["photo"]))
		self.assertEqual(frappe.local.response.content_type, "image/jpeg")
		frappe.local.response = frappe._dict()

	def get_key(self, address: str) -> str:
		return address.split("key=")[1].split("&")[0]

	def test_no_name_no_reason_and_no_number_of_the_restriction(self):
		calls = {
			"the card": lambda: find_departures("Ben"),
			"the landing": lambda: find_departures(),
			"a release": lambda: release([self.ben_in], {"key": "x"}),
			"no adult": lambda: release([self.ben_in]),
		}
		for user in (GATE, DIRECTOR):
			for name, call in calls.items():
				with self.subTest(name, user=user):
					text = answer(lambda call=call, user=user: self.call(self.users[user], call))
					for word in (REASON, WANTED, "Zebulon", self.restriction.name, self.photo):
						self.assertNotIn(word, text)

	def test_a_name_that_fits_asks_once_more(self):
		adult = {"name": "zebulon  QUAGGA"}
		result = self.let_go(self.ben_in, DIRECTOR, adult=adult, override_reason="The court changed it")
		[stop] = result["stopped"]
		self.assertEqual((stop["can_override"], stop["asks_again"]), (True, True))
		self.assertEqual(
			stop["why"],
			"The red note of Ben Testfamily means someone with this name. Do they leave with this adult?",
		)
		self.assertNotIn(REASON, frappe.as_json(result))
		self.let_go(
			self.ben_in, DIRECTOR, adult=adult, override_reason="The court changed it", confirmed=True
		)
		self.assert_left(
			self.ben_in,
			collected_by_name="zebulon  QUAGGA",
			overridden_by=self.users[DIRECTOR],
			override_reason="The court changed it",
		)

	def test_a_name_much_like_it_asks_too_and_tells_who_is_for_child_safety(self):
		self.restriction.restricted_person = None
		self.restriction.update({"restricted_name": "Dan Smith"}).save()
		safety = make_user("Camp Treasurer")
		frappe.get_doc("User", safety).add_roles("Camp Safeguarding")
		for name in ("Smith Dan", "Smith, Dan", "Daniel Smith", "Mr. Dan J. Smith", "Dan Smith Jr."):
			with self.subTest(name):
				values = {"user": DIRECTOR, "adult": {"name": name}, "override_reason": "The mother called"}
				[answer] = self.let_go(self.ben_in, **values)["stopped"]
				self.assertTrue(answer["asks_again"])
				self.assertIn("a name much like this one", answer["why"])
				frappe.db.delete(NOTICE, {"for_user": safety})
				self.assertEqual(len(self.let_go(self.ben_in, confirmed=True, **values)["released"]), 1)
				self.assertEqual(frappe.db.count(NOTICE, {"for_user": safety}), 1)
				self.call(self.users[DIRECTOR], undo, self.ben_in, "For the next one", RELEASED)
		values["adult"] = {"name": "Daniel Baker"}
		self.assertEqual(len(self.let_go(self.ben_in, **values)["released"]), 1)

	def test_the_question_about_one_child_keeps_the_others_here_too(self):
		values = {"adult": {"name": WANTED}, "override_reason": "The court changed it"}
		result = self.let_go([self.ben_in, self.mia_in], DIRECTOR, **values)
		self.assertEqual(result["released"], [])
		self.assertEqual([stop["check_in"] for stop in result["stopped"]], [self.ben_in])
		for name in (self.ben_in, self.mia_in):
			self.assertEqual(frappe.db.get_value(CHECK_IN, name, "status"), ON_SITE)
		self.assertEqual(frappe.db.count(NOTICE, {"document_type": CHECK_IN}), 0)
		result = self.let_go([self.ben_in, self.mia_in], DIRECTOR, **values, confirmed=True)
		self.assertEqual((len(result["released"]), result["stopped"]), (2, []))

	def test_the_question_of_a_camp_manager_opens_nothing_for_a_volunteer(self):
		for values in (
			{"adult": {"key": "x"}, "confirmed": True},
			{"adult": {"key": "x"}, "confirmed": True, "override_reason": "Dad called"},
		):
			self.assert_stays(CALL_THE_DIRECTOR.format("Ben Testfamily"), self.ben_in, **values)

	def test_a_camp_manager_whom_it_means_needs_another_one(self):
		restrict(self.ben.name, self.people[DIRECTOR].name, reason=REASON)
		why = "Another Camp Manager has to release Ben Testfamily."
		for values in (
			{"adult": {"name": "Boaz Testfamily"}, "override_reason": "Me", "confirmed": True},
			{"adult": {"name": "Rosa Diaz"}, "override_reason": "Me", "confirmed": True},
			{"adult": {"key": self.rosa.name}},
		):
			self.assert_stays(why, self.ben_in, user=DIRECTOR, **values)
		self.users["other"] = self.give_login(make_person("Hanna", 50), "Camp Office")
		result = self.let_go(self.ben_in, "other", adult={"name": "Boaz"}, override_reason="Settled")
		self.assertEqual(len(result["released"]), 1)

	def test_a_camp_manager_without_a_person_is_meant_by_their_name(self):
		user = self.users["other"] = make_user("Camp Office")
		set_name(user, *WANTED.split())
		self.assert_stays(
			"Another Camp Manager has to release Ben Testfamily.",
			self.ben_in,
			user="other",
			adult={"key": self.rosa.name},
		)

	def test_after_its_last_day_it_stops_nobody(self):
		self.restriction.db_set("valid_until", self.day(-1))
		self.assertEqual(self.get_person()["stops"], [])


class TestSomebodyElse(DepartTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete(NOTICE)
		self.other = self.give_login(make_person("Hanna", 50), "Camp Office")
		self.safe = make_user("Camp Treasurer")
		frappe.get_doc("User", self.safe).add_roles("Camp Safeguarding")
		frappe.db.delete(NOTICE)

	def get_notices(self) -> dict[str, list[str]]:
		"""{user: what they read}, of the users of this test."""
		users = {
			"the director": self.users[DIRECTOR],
			"the other": self.other,
			"safeguarding": self.safe,
			"the gate": self.users[GATE],
		}
		return {who: frappe.get_all(NOTICE, {"for_user": user}, pluck="title") for who, user in users.items()}

	def test_a_camp_manager_with_a_name_and_a_reason(self):
		why = "This adult is not on the list of Ben Testfamily."
		self.assert_stays(why, self.ben_in, user=DIRECTOR, can_override=True, adult={"key": "x"})
		with self.assertRaisesRegex(frappe.ValidationError, "Write down why"):
			self.let_go(self.ben_in, DIRECTOR, adult={"name": "Uncle Tim"}, override_reason=" ")
		self.let_go([self.ben_in, self.mia_in], DIRECTOR, adult={"name": "Uncle Tim"}, override_reason=REASON)
		self.assert_left(
			self.mia_in,
			collected_by_name="Uncle Tim",
			collected_by=None,
			authorized_pickup=None,
			overridden_by=self.users[DIRECTOR],
			override_reason=REASON,
		)

	def test_the_other_camp_managers_read_it_each_time(self):
		"""The same words on another day are news too."""
		for _day in range(2):
			self.let_go(
				[self.ben_in, self.mia_in], DIRECTOR, adult={"name": "Uncle Tim"}, override_reason=REASON
			)
			for name in (self.ben_in, self.mia_in):
				self.call(self.users[DIRECTOR], undo, name, "Not yet", RELEASED)
		title = (
			"<strong>Boaz Testfamily</strong> released <strong>Ben Testfamily and Mia Testfamily</strong> "
			"to an adult who is not on the pickup list."
		)
		self.assertEqual(
			self.get_notices(),
			{"the director": [], "the other": [title, title], "safeguarding": [], "the gate": []},
		)

	def test_who_is_for_child_safety_reads_it_when_a_restriction_was_passed(self):
		restrict(self.ben.name, restricted_name=WANTED, description="Tall", reason=REASON)
		reason = "He showed a letter"
		values = {"adult": {"name": WANTED}, "override_reason": reason, "confirmed": True}
		with patch.object(frappe, "sendmail") as send:
			self.let_go(self.ben_in, DIRECTOR, **values)
		send.assert_not_called()
		notices = self.get_notices()
		self.assertEqual((len(notices["the other"]), len(notices["safeguarding"])), (1, 1))
		logs = frappe.as_json(frappe.get_all(NOTICE, fields=["*"]))
		for word in (REASON, "Zebulon", reason, "Tall", "restrict"):
			self.assertNotIn(word, logs)
		self.assertIn("Ben Testfamily", logs)

	def test_the_job_gets_no_name(self):
		"""RQ Job shows it to every System Manager."""
		restrict(self.ben.name, restricted_name=WANTED, reason=REASON)
		values = {"adult": {"name": WANTED}, "override_reason": "A letter", "confirmed": True}
		with patch.object(frappe, "enqueue") as enqueue:
			self.let_go(self.ben_in, DIRECTOR, **values)
		[call] = [call for call in enqueue.call_args_list if call.args[0].__module__ == "campit.depart"]
		self.assertEqual(call.kwargs, {"check_ins": [self.ben_in], "enqueue_after_commit": True, "now": True})

	def test_a_release_by_the_list_tells_nobody(self):
		self.give(self.ben_in, self.rosa.name, DIRECTOR)
		self.assertEqual(frappe.db.count(NOTICE, {"document_type": CHECK_IN}), 0)

	def test_a_volunteer_who_is_a_camp_manager_by_nothing(self):
		"""Each thing that only a Camp Manager does, with the login of the gate."""
		gate, name = self.users[GATE], self.ben_in
		adult = {"name": "Uncle Tim"}
		for method, *arguments in (
			(release, [name], adult, "Why"),
			(release, [name], {**adult, "group_reservation": "CGRP-0001"}, "Why", True),
			(end_stays, [name], "Why"),
			(check_in, [self.bens.name], make_key(), "Why"),
		):
			with self.subTest(method.__name__):
				self.assert_refused(gate, ONLY_A_MANAGER, method, *arguments)
		self.assertEqual(frappe.db.get_value(CHECK_IN, name, "status"), ON_SITE)


class TestWhoGoesAlone(DepartTestCase):
	def test_an_adult_camper_and_the_staff(self):
		dans, cook = self.register(self.dan), self.place
		names = [self.bring(dans), self.bring(cook)]
		person = self.get_person("Dan")
		self.assertEqual((person["goes_alone"], person["adults"], person["stops"]), (True, [], []))
		self.assertEqual(len(self.let_go(names)["released"]), 2)
		self.assert_left(names[0], collected_by_name=None, released_by=self.users[GATE])

	def test_a_counselor_under_the_adult_age(self):
		titus = make_person("Titus", 17)
		home = make_household("Elmwood", {make_person("Vera", 50).name: ADULT, titus.name: CHILD}).name
		name = self.bring(self.register(titus, selection="Counselor", household=home))
		restriction = restrict(titus.name, restricted_name=WANTED, description="Tall")
		result = self.let_go(name)
		self.assertEqual(result["stopped"][0]["why"], "Choose who takes Titus Testfamily home.")
		[card] = self.call(self.users[GATE], find_departures, "Titus")["cards"]
		self.assertEqual(card["kind"], "staff")
		[person] = card["people"]
		self.assertEqual((len(person["stops"]), len(card["adults"])), (1, 1))
		restriction.db_set("valid_until", self.day(-1))
		self.assertEqual(len(self.let_go(name)["released"]), 1)

	def test_a_camper_whose_age_nobody_knows_is_a_child(self):
		who = make_person("Unknown", None)
		who.db_set("life_stage", None)
		name = self.bring(self.register(who))
		self.assertEqual(self.let_go(name)["stopped"][0]["why"], "Choose who takes Unknown Testfamily home.")

	def test_a_child_whom_the_office_gave_the_part_of_an_adult_is_a_child(self):
		junia = make_person("Junia", 9)
		home = make_household("Firwood", {self.make_parent(): ADULT, junia.name: "Other Adult"}).name
		name = self.bring(self.register(junia, household=home))
		restrict(junia.name, restricted_name=WANTED)
		self.assertEqual(self.let_go(name)["stopped"][0]["why"], "Choose who takes Junia Testfamily home.")
		[card] = self.call(self.users[GATE], find_departures, "Junia")["cards"]
		[person] = card["people"]
		self.assertEqual((person["goes_alone"], len(person["stops"]), len(card["adults"])), (False, 1, 1))
		junia.db_set("birth_date", None)
		self.assertEqual(len(self.let_go(name)["released"]), 1)

	def test_a_son_of_adult_age_goes_by_himself(self):
		grown = make_person("Joash", 19)
		home = make_household("Pinewood", {self.make_parent(): ADULT, grown.name: CHILD}).name
		name = self.bring(self.register(grown, household=home))
		self.assertEqual(len(self.let_go(name)["released"]), 1)

	def make_parent(self) -> str:
		return make_person("Vera", 50).name

	def test_check_out_all_of_a_camp_week_that_is_over(self):
		"""The staff have a card of their own, and the child who is still here stands in red."""
		cook_in = self.bring(self.place)
		with at(f"{self.day(6)} 09:00"):
			result = self.call(self.users[GATE], find_departures)
			[card] = result["cards"]
			self.assertEqual((card["kind"], card["title"]), ("staff", "Staff of Junior Week"))
			self.assertEqual([person["check_in"] for person in card["people"]], [cook_in])
			self.assertEqual([row["name"] for row in result["late"]], ["Ben Testfamily", "Mia Testfamily"])
			self.assertEqual(len(self.let_go(cook_in)["released"]), 1)
			self.assertEqual(self.call(self.users[GATE], find_departures)["cards"], [])
			self.assertTrue(self.get_person()["is_late"])
			self.assertEqual(len(self.give(self.ben_in, self.lea.name)["released"]), 1)


class TestTwice(DepartTestCase):
	def test_the_same_tap_after_an_answer_that_got_lost(self):
		names = [self.ben_in, self.mia_in]
		first = self.give(names, self.lea.name)
		before = [frappe.get_doc(CHECK_IN, name).as_dict() for name in names]
		with at(f"{nowdate()} 12:01"):
			self.assertEqual(self.give(names, self.lea.name), first)
		self.assertEqual([frappe.get_doc(CHECK_IN, name).as_dict() for name in names], before)

	def test_another_gate_reads_when_to_whom_and_by_whom(self):
		self.give(self.ben_in, self.rosa.name)
		result = self.give(self.ben_in, self.lea.name, DIRECTOR)
		self.assertEqual(result["released"], [])
		self.assertEqual(
			result["stopped"][0]["why"].replace("\u202f", " "),
			"Left at 12:00 PM with Rosa Diaz. Released by Joel Testfamily.",
		)
		self.assert_left(self.ben_in, collected_by_name="Rosa Diaz")
		# The same volunteer with another adult did not lose an answer.
		self.assertEqual(self.give(self.ben_in, self.lea.name)["released"], [])

	def test_an_old_screen_after_a_new_arrival(self):
		self.give(self.ben_in, self.lea.name)
		again = self.bring(self.bens, moment="12:00")
		result = self.give(self.ben_in, self.lea.name)
		self.assertEqual(result["stopped"][0]["why"], "This changed in the meantime. Please search again.")
		self.assertEqual(frappe.db.get_value(CHECK_IN, again, "status"), ON_SITE)

	def test_an_arrival_that_was_undone(self):
		self.call(self.users[DIRECTOR], undo, self.ben_in, "Not Ben", ON_SITE)
		result = self.give(self.ben_in, self.lea.name)
		self.assertEqual(result["stopped"][0]["why"], "This changed in the meantime. Please search again.")
		self.assertEqual(frappe.db.get_value(CHECK_IN, self.ben_in, "status"), UNDONE)
		person = self.get_person()
		self.assertEqual((person["check_in"], person["adults"]), (None, []))

	def test_a_camper_who_was_checked_in_on_monday_leaves_on_friday(self):
		"""The dentist on Wednesday makes two stays."""
		self.call(self.users[DIRECTOR], undo, self.ben_in, "Not today", ON_SITE)
		first = self.bring(self.bens, days=-2)
		with at(f"{self.day(1)} 09:00"):
			self.give(first, self.lea.name)
		second = self.bring(self.bens, days=1, moment="12:00")
		with at(f"{self.day(4)} 10:00"):
			self.give(second, self.dan.name)
		self.assertCountEqual(
			[status for _registration, status in self.get_stays(self.ben)], [UNDONE, RELEASED, RELEASED]
		)


class TestGroups(DepartTestCase):
	def setUp(self):
		super().setUp()
		self.leader = make_person("Timothy", 45)
		values = {"leader": self.leader.name, "travels_together": 1, "status": "Closed"}
		self.church = make_group(self.week, organization=make_organization("Hill Chapel").name, **values)
		self.names = {}
		for number in range(40):
			registration = self.register(
				make_person(f"Kid{number:02}", 9), group_reservation=self.church.name
			)
			self.names[registration.attendee_name] = registration
		result = self.arrive(*self.names.values())
		self.check_ins = {row["name"]: row["check_in"] for row in result["arrived"]}
		self.assertEqual(len(self.check_ins), 40)
		self.group = {"group_reservation": self.church.name}

	def find_group(self, user: str = GATE) -> dict:
		[card] = self.call(self.users[user], find_departures, "Hill Chapel")["cards"]
		return card

	def test_forty_children_leave_with_the_leader_and_one_does_not(self):
		kept = "Kid07 Testfamily"
		restrict(self.names[kept].attendee, restricted_name=WANTED, description="Tall", reason=REASON)
		card = self.find_group()
		self.assertEqual(
			(card["kind"], card["leader"], len(card["people"])), ("group", "Timothy Testfamily", 40)
		)
		self.assertEqual([person["name"] for person in card["people"] if person["stops"]], [kept])
		result = self.let_go(list(self.check_ins.values()), adult=self.group)
		self.assertEqual(len(result["released"]), 39)
		[stop] = result["stopped"]
		self.assertEqual(
			(stop["name"], stop["why"], stop["can_override"]),
			(kept, f"{kept} does not leave with the group. Open their own card.", False),
		)
		self.assert_left(
			self.check_ins["Kid00 Testfamily"],
			collected_by_name="Timothy Testfamily",
			collected_by=self.leader.name,
			group_reservation=self.church.name,
		)
		self.assertEqual(frappe.db.count(NOTICE, {"document_type": CHECK_IN}), 0)
		# Alone, by the red stop, the leader may take the child.
		self.assertEqual(len(self.give(self.check_ins[kept], self.leader.name)["released"]), 1)

	def test_the_leader_stands_on_the_card_of_each_child(self):
		[card] = self.call(self.users[GATE], find_departures, "Kid00")["cards"]
		[adult] = card["adults"]
		self.assertEqual(
			(adult["key"], adult["name"], adult["relationship"]),
			(self.leader.name, "Timothy Testfamily", "Leader of Hill Chapel"),
		)
		self.assertEqual(card["people"][0]["travels_with"], "Hill Chapel")

	def test_a_group_that_does_not_travel_together(self):
		self.church.db_set("travels_together", 0)
		name = self.check_ins["Kid00 Testfamily"]
		self.assert_stays("Kid00 Testfamily does not travel with this group.", name, adult=self.group)
		self.assert_stays(CALL_THE_DIRECTOR.format("Kid00 Testfamily"), name, adult={"key": self.leader.name})
		self.church.db_set("travels_together", 1)
		self.church.db_set("status", "Cancelled")
		self.assert_stays("Kid00 Testfamily does not travel with this group.", name, adult=self.group)

	def test_a_child_of_another_group(self):
		self.assert_stays("Ben Testfamily does not travel with this group.", self.ben_in, adult=self.group)

	def test_a_leader_who_must_not_take_one_of_them(self):
		kept = "Kid07 Testfamily"
		restrict(self.names[kept].attendee, self.leader.name, reason=REASON)
		name = self.check_ins[kept]
		self.assertEqual(self.let_go(name, adult=self.group)["released"], [])
		self.assert_stays(CALL_THE_DIRECTOR.format(kept), name, adult={"key": self.leader.name})

	def test_somebody_else_drives_the_bus(self):
		frappe.db.delete(NOTICE)
		other = self.give_login(make_person("Hanna", 50), "Camp Office")
		kept = "Kid07 Testfamily"
		restrict(self.names[kept].attendee, restricted_name=WANTED, reason=REASON)
		adult = {**self.group, "name": "Deacon Ed"}
		names = list(self.check_ins.values())
		self.assert_refused(self.users[GATE], ONLY_A_MANAGER, release, names, adult, "The pastor is ill")
		result = self.let_go(names, DIRECTOR, adult=adult, override_reason="The pastor is ill")
		self.assertEqual([row["name"] for row in result["stopped"]], [kept])
		self.assert_left(
			self.check_ins["Kid00 Testfamily"],
			collected_by_name="Deacon Ed",
			collected_by=None,
			group_reservation=self.church.name,
			overridden_by=self.users[DIRECTOR],
			override_reason="The pastor is ill",
		)
		# One notice for the whole bus.
		self.assertEqual(frappe.db.count(NOTICE, {"for_user": other, "document_type": CHECK_IN}), 1)


class TestNotReleased(DepartTestCase):
	def setUp(self):
		super().setUp()
		self.set_switch("security_codes", 1)
		self.camp = self.make_day_camp()
		self.anna = self.register(make_person("Abigail", 9), self.camp)
		self.anna_in = self.bring(self.anna, days=-1)

	def test_a_camp_manager_ends_the_days_that_nobody_recorded(self):
		result = self.call(self.users[GATE], find_departures)
		self.assertEqual([row["name"] for row in result["not_released"]], ["Abigail Testfamily"])
		self.assertEqual(result["not_released"][0]["check_in"], self.anna_in)
		self.assert_refused(self.users[GATE], ONLY_A_MANAGER, end_stays, [self.anna_in], "Forgotten")
		director = self.users[DIRECTOR]
		self.assertRaises(frappe.ValidationError, self.call, director, end_stays, [self.anna_in], " ")
		with self.assertRaisesRegex(frappe.ValidationError, "leaves with an adult"):
			self.call(director, end_stays, [self.ben_in], "Forgotten")
		self.call(director, end_stays, [self.anna_in], "Forgotten")
		self.call(director, end_stays, [self.anna_in], "Again")
		self.assert_left(
			self.anna_in,
			notes="The release was not recorded",
			override_reason="Forgotten",
			overridden_by=director,
			collected_by_name=None,
		)
		self.assertEqual(self.call(self.users[GATE], find_departures)["not_released"], [])
		self.assertEqual([row for row in get_not_released() if row.event == self.camp.name], [])

	def test_it_does_not_leave_as_if_it_were_today(self):
		day = frappe.utils.format_date(self.day(-1), "medium")
		why = f"Nobody released Abigail Testfamily on {day}. Check them in for today first."
		self.assert_stays(why, self.anna_in, adult={"key": "x"})

	def test_after_the_last_day_it_names_what_can_still_be_done(self):
		with at(f"{self.day(5)} 09:00"):
			[card] = self.call(self.users[GATE], find_departures, "Abigail")["cards"]
			self.assertTrue(card["people"][0]["is_over"])
			[answer] = self.let_go(self.anna_in, adult={"key": "x"})["stopped"]
			self.assertIn("A Camp Manager taps They Went Home.", answer["why"])
			self.assertNotIn("Check them in", answer["why"])

	def test_who_must_not_collect_a_child_does_not_end_their_day(self):
		restrict(self.anna.attendee, self.people[DIRECTOR].name)
		with self.assertRaisesRegex(frappe.ValidationError, "Another Camp Manager"):
			self.call(self.users[DIRECTOR], end_stays, [self.anna_in], "Forgotten")
		self.assertEqual(frappe.db.get_value(CHECK_IN, self.anna_in, "status"), ON_SITE)

	def test_the_day_code_finds_the_card_and_proves_nothing(self):
		person = make_person("Bezalel", 9)
		home = make_household("Birchwood", {make_person("Vera", 50).name: ADULT, person.name: CHILD}).name
		registration = self.register(person, self.camp, household=home)
		with at(f"{nowdate()} 09:00"):
			[row] = self.arrive(registration)["arrived"]
		for values in ({"search": row["code"].lower()}, {"code": row["code"]}):
			[card] = self.call(self.users[GATE], find_departures, **values)["cards"]
			self.assertEqual(card["title"], "Birchwood")
		self.assert_stays("Choose who takes Bezalel Testfamily home.", row["check_in"])
		with at(f"{self.day(1)} 09:00"):
			self.assertEqual(self.call(self.users[GATE], find_departures, code=row["code"])["cards"], [])


class TestTheNurse(DepartTestCase):
	def accept(self, name: str) -> None:
		medicine = make_medication(self.ben.name, medication_name=name)
		medicine.db_set({"registration": self.bens.name, "status": "Accepted"})

	def test_what_the_gate_reads(self):
		self.assertEqual(self.get_person()["nurse"], [])
		self.accept("Zebrafishazole")
		self.assertEqual(self.get_person()["nurse"], ["1 medicine is with the nurse"])
		self.accept("Zebrafishine")
		self.assertEqual(self.get_person()["nurse"], ["2 medicines are with the nurse"])
		visit = {"doctype": "Cmp Health Visit", "person": self.ben.name, "event": self.week.name}
		visit = {**visit, "visit_on": f"{nowdate()} 11:00:00", "complaint": "Zebrafishache", "status": "Open"}
		frappe.get_doc(visit).insert()
		with at(f"{self.day(4)} 10:00"):
			self.assertEqual(
				self.get_person()["nurse"],
				["Please ask the nurse first", "Please get 2 medicines from the nurse"],
			)
			text = answer(lambda: self.call(self.users[DIRECTOR], find_departures, "Ben"))
			self.assertNotIn("Zebrafish", text)
			# Neither stops a release.
			self.assertEqual(len(self.give(self.ben_in, self.lea.name)["released"]), 1)
		self.set_switch("enable_health_center", 0)
		self.call(self.users[DIRECTOR], undo, self.ben_in, "Not yet", RELEASED)
		self.assertEqual(self.get_person()["nurse"], [])


class TestWhoMay(DepartTestCase):
	def test_only_the_gate_and_the_director(self):
		for method, arguments in (
			(find_departures, ("Ben",)),
			(get_collector_photo, (self.ben_in, self.rosa.name)),
			(release, ([self.ben_in], {"key": self.rosa.name})),
			(end_stays, ([self.ben_in], "Forgotten")),
		):
			with self.subTest(method.__name__):
				self.assert_only((GATE, DIRECTOR), method, *arguments)

	def test_the_photo_of_an_adult(self):
		file = {"doctype": "File", "file_name": "rosa.jpg", "is_private": 1}
		photo = frappe.get_doc({**file, "content": get_picture((40, 40))}).insert().file_url
		self.rosa.db_set("photo", photo)
		adults = {adult["name"]: adult for adult in self.get_card()["adults"]}
		self.assertIn("campit.depart.get_collector_photo", adults["Rosa Diaz"]["photo"])
		self.call(self.users[GATE], get_collector_photo, self.ben_in, self.rosa.name)
		self.assertEqual(frappe.local.response.content_type, "image/jpeg")
		frappe.local.response = frappe._dict()
		for key in ("x", self.ben.name):
			with self.assertRaises(frappe.DoesNotExistError):
				self.call(self.users[GATE], get_collector_photo, self.ben_in, key)
		self.give(self.ben_in, self.rosa.name)
		self.assert_refused(self.users[GATE], NOT_FOUND, get_collector_photo, self.ben_in, self.rosa.name)

	def test_a_parent_who_works_at_the_gate(self):
		"""The role shows them their own child like any other."""
		grant_camp_access(self.users[COUNSELOR], "Camp Gate Volunteer")
		self.assertEqual(len(self.give(self.ben_in, self.lea.name, COUNSELOR)["released"]), 1)


class TestAfterADeletion(DepartTestCase):
	def test_a_parent_who_was_forgotten_breaks_no_tab(self):
		"""Frappe empties their address and their phone, while their child is still here."""
		forget_user(self.give_login(self.lea, "Camp Family"))
		self.assertEqual((self.lea.reload().primary_email, self.lea.primary_phone), (None, None))

		for text in ("Ben", "0199"):
			[card] = [card for card in self.find_all(text) if "Dan" in str(card["adults"])]
			self.assertEqual(len(card["people"]), 2)
		self.assertEqual(self.find_all("0101"), [])
		camper = self.call(self.users[NURSE], get_camper, self.ben.name)
		self.assertEqual([phone["name"] for phone in camper["phones"]], ["Dan Testfamily"])
		self.assertEqual(len(self.give(self.ben_in, self.dan.name)["released"]), 1)

	def find_all(self, search: str) -> list[dict]:
		return self.call(self.users[GATE], find_departures, search)["cards"]
