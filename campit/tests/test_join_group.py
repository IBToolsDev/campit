# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Joining a group by its code: in an order, on Register and on the page of the link."""

import frappe
from frappe.utils import set_request

from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import (
	CODES_IN_AN_HOUR,
	find_open_group,
)
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group, on_day
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.register import get_register
from campit.tests.people import make_person, make_user
from campit.tests.test_orders import OrderTestCase, make_line
from campit.tests.test_public_pages import PageTestCase


class TestOrderWithACode(OrderTestCase):
	def join(self, code: str | None, *lines: dict) -> list[tuple]:
		"""(status, reservation) of each registration that an order with *code* made."""
		rows = self.order(*lines, join_code=code)["registrations"]
		return [
			frappe.db.get_value("Cmp Registration", row["name"], ["status", "group_reservation"])
			for row in rows
		]

	def test_a_child_takes_a_held_place_and_the_next_one_waits(self):
		session = self.make_session(capacity=1)
		group = make_group(session, 1)
		lines = make_line(self.anna, session), make_line(self.ben, session)
		self.assertEqual(
			self.join(group.join_code, *lines), [("Confirmed", group.name), ("Waitlisted", group.name)]
		)

	def test_one_more_than_the_group_holds_takes_a_normal_place(self):
		"""The 31st camper of a group of 30 places."""
		session = self.make_session(capacity=2)
		group = make_group(session, 1)
		make_registration(session, make_person("Carl", 10), group_reservation=group.name)
		self.assertEqual(
			self.join(group.join_code, make_line(self.anna, session)), [("Confirmed", group.name)]
		)

	def test_only_the_camp_week_of_the_group_is_joined(self):
		session, other = self.make_session(30), self.make_session(40)
		group = make_group(session, 5)
		lines = make_line(self.anna, session), make_line(self.anna, other)
		self.assertEqual(self.join(group.join_code, *lines), [("Confirmed", group.name), ("Confirmed", None)])

	def test_a_code_is_read_as_people_type_it(self):
		session = self.make_session()
		group = make_group(session, 5)
		typed = f" {group.join_code[:4].lower()}-{group.join_code[4:]} "
		self.assertEqual(self.join(typed, make_line(self.anna, session)), [("Confirmed", group.name)])

	def test_a_wrong_code_and_a_closed_group_are_refused_in_the_same_words(self):
		session = self.make_session()
		words = set()
		for status in ("Requested", "Closed", "Cancelled", None):
			code = make_group(session, 1, status=status).join_code if status else "ABCDEFGH"
			with self.subTest(status=status), self.assertRaises(frappe.ValidationError) as refusal:
				self.order(make_line(self.anna, session), join_code=code)
			words.add(str(refusal.exception))
		self.assertEqual(len(words), 1)
		self.assertFalse(frappe.db.exists("Cmp Registration", {"event": session.name}))
		self.assertRaises(
			frappe.ValidationError, self.order, make_line(self.anna, session), join_code={"like": "%"}
		)

	def test_an_order_that_is_in_stays_in_after_the_group_closed(self):
		session, key = self.make_session(), frappe.generate_hash(length=32)
		group = make_group(session, 1)
		line = make_line(self.anna, session)
		first = self.order(line, key=key, join_code=group.join_code)
		group.reload().status = "Closed"
		group.save()
		self.assertEqual(self.order(line, key=key, join_code=group.join_code), first)

	def test_register_shows_the_places_of_the_group_as_free(self):
		session = self.make_session(capacity=1)
		group = make_group(session, 1)
		with self.change_settings("Cmp Settings", payment_mode="Free"), self.set_user(self.user):
			alone, joined = get_register(), get_register(join_code=group.join_code)
			wrong = get_register(join_code="ABCDEFGH")
		states = [
			register["choices"][self.anna.name][session.name]["state"] for register in (alone, joined, wrong)
		]
		self.assertEqual(states, ["Waitlist", "Few left", "Waitlist"])
		self.assertEqual(
			joined["group"],
			{
				"join_code": group.join_code,
				"organization": "Hill Chapel",
				"session": session.name,
				"travels_together": False,
			},
		)
		self.assertEqual((alone["group"], wrong["group"]), (None, None))
		self.assertIn("No open group", wrong["notice"])


class TestJoinPage(PageTestCase):
	def test_the_page_leads_to_register_with_the_code(self):
		session = make_open_session(title="Junior Week", capacity=1, **on_day(30))
		group = make_group(session, 1)
		status, html = self.open_as_guest(f"camp/join/{group.join_code}")
		self.assertEqual(status, 200)
		self.assertIn("With Hill Chapel", html)
		self.assertIn(f"join%3D{group.join_code}", html)
		self.assertNotIn("join the waitlist", html)

	def test_the_family_reads_that_the_group_travels_together(self):
		session = make_open_session(**on_day(30))
		leader = make_person("Paul", 44).name
		for travels_together in (0, 1):
			group = make_group(session, 1, leader=leader, travels_together=travels_together)
			_status, html = self.open_as_guest(f"camp/join/{group.join_code}")
			with self.subTest(travels_together=travels_together), self.set_user(make_user("Camp Family")):
				self.assertEqual("its leader takes each camper home" in html, bool(travels_together))
				joined = get_register(join_code=group.join_code)["group"]
				self.assertEqual(joined["travels_together"], bool(travels_together))

	def test_a_wrong_code_and_a_closed_group_show_the_same_page(self):
		session = make_open_session(**on_day(30))
		closed = make_group(session, 1, status="Closed").join_code
		pages = {self.open_as_guest(f"camp/join/{code}") for code in (closed, "ABCDEFGH", "%25")}
		[(status, html)] = pages
		self.assertEqual(status, 404)
		self.assertIn("ask your group leader", html)

	def test_guesses_are_limited(self):
		set_request(path="/")
		with self.set_user("Guest"):
			for _number in range(CODES_IN_AN_HOUR):
				self.assertIsNone(find_open_group("ABCDEFGH"))
			self.assertRaises(frappe.RateLimitExceededError, find_open_group, "ABCDEFGH")
