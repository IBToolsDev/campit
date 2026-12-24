# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Several requests for the same places at the same moment, each with its own connection to the database.

These tests store real records and delete them at the end.
"""

import threading
from collections import Counter
from collections.abc import Callable
from functools import partial
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import lock_group
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_camp.seats import promote_waitlist, refresh_waitlists
from campit.cmp_camp.staff import add_staff
from campit.home import CANCEL_REASONS, cancel_registration
from campit.orders import place_order, retry_when_busy
from campit.setup.sample_data import delete_documents
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_orders import make_key

# Since version 11.6, MariaDB refuses a locking read of a row that changed after the first read of the request. A
# server can turn this off, so a test sets the mode that it means.
STRICT = "innodb_snapshot_isolation"


def has_strict_mode() -> bool:
	return bool(frappe.db.sql("show variables like %s", STRICT))


def run_at_once(*calls: Callable, is_strict: bool = True, starts_over: bool = True) -> list:
	"""Run each of *calls* like a request of its own, all at once. Returns what each gave, or its exception.

	A call starts over when the database stops it, as every method for the web app does. Without *starts_over* it
	does so only by itself, and the save of a form does not.
	"""
	site, sites_path = frappe.local.site, frappe.local.sites_path
	start = threading.Barrier(len(calls), timeout=30)
	results = [None] * len(calls)

	def run(number: int, call: Callable):
		frappe.init(site, sites_path=sites_path)
		frappe.connect()
		try:
			if has_strict_mode():
				frappe.db.sql(f"set session {STRICT} = {int(is_strict)}")
			# From here on a plain read answers from before the others stored anything.
			frappe.db.get_value("Cmp Registration", {}, "name")
			start.wait()
			results[number] = retry_when_busy(call)() if starts_over else call()
			frappe.db.commit()
		except Exception as error:
			results[number] = error
			# The end of the connection alone frees its locks a moment later, when the test deletes its records.
			frappe.db.rollback()
		finally:
			frappe.destroy()

	threads = [threading.Thread(target=run, args=arguments) for arguments in enumerate(calls)]
	for thread in threads:
		thread.start()
	for thread in threads:
		thread.join(timeout=60)
	return results


class RaceTestCase(IntegrationTestCase):
	def setUp(self):
		# The messages of these orders would go to a queue that outlives the test.
		self.enqueue = self.enterContext(patch.object(frappe, "enqueue"))
		self.sessions, self.people, self.households, self.users = [], [], [], []
		self.addCleanup(self.delete_all)

	def delete_all(self):
		frappe.db.rollback()
		groups = {"event": ("in", self.sessions)}
		organizations = frappe.get_all("Cmp Group Reservation", filters=groups, pluck="organization")
		delete_documents("Cmp Registration", {"event": ("in", self.sessions)})
		delete_documents("Cmp Group Reservation", groups)
		delete_documents("Cmp Organization", {"name": ("in", organizations)})
		delete_documents("Cmp Session", {"name": ("in", self.sessions)})
		delete_documents("Cmp Household", {"name": ("in", self.households)})
		delete_documents("Cmp Person", {"name": ("in", self.people)})
		delete_documents("Notification Settings", {"name": ("in", self.users)})
		delete_documents("User", {"name": ("in", self.users)})
		frappe.db.commit()

	def make_session(self, **values):
		session = make_open_session(**values)
		self.sessions.append(session.name)
		return session

	def make_people(self, *first_names: str) -> list:
		people = [make_person(first_name, 10) for first_name in first_names]
		self.people += [person.name for person in people]
		return people

	def make_family(self, *first_names: str) -> tuple[str, list]:
		"""The login of a mother, and her children."""
		user = make_user("Camp Family")
		mother, children = make_person("Ruth", 40, user=user), self.make_people(*first_names)
		roles = {mother.name: "Adult", **{child.name: "Child" for child in children}}
		self.households.append(make_household("Testfamily", roles).name)
		self.people.append(mother.name)
		self.users.append(user)
		return user, children

	def register_at_once(self, *registrations: tuple) -> list:
		"""The status that each (session, person, values) gets, or its refusal, when all are made at once."""
		frappe.db.commit()

		def register(session, person, values):
			return make_registration(session, person, **values).status

		return run_at_once(*(partial(register, *values) for values in registrations))

	def run_in_each_mode(self, test: Callable):
		for is_strict in (False, True) if has_strict_mode() else (False,):
			with self.subTest(is_strict=is_strict):
				test(is_strict)

	def assert_one_refused(self, results: list, words: str):
		refusals = [result for result in results if result != "Confirmed"]
		self.assertEqual(len(refusals), len(results) - 1, results)
		for refusal in refusals:
			self.assertIsInstance(refusal, frappe.ValidationError)
			self.assertIn(words, str(refusal))


class TestAddingStaff(RaceTestCase):
	def add_at_once(self, *people, **values) -> tuple[list, str]:
		"""What two office users read who each place one of *people* as a counselor in one camp week."""
		counselor = {"selection": "Counselor", "is_staff": 1, **values}
		session = self.make_session(selections=[{"selection": "Camper"}, counselor])
		frappe.db.commit()
		calls = (
			partial(add_staff, person.name, [session.name], "Counselor", make_key(), []) for person in people
		)
		return run_at_once(*calls), session.name

	def test_the_last_place_of_a_position_goes_to_one(self):
		people = [make_person(first_name, 30) for first_name in ("Micah", "Omar")]
		self.people += [person.name for person in people]
		results, session = self.add_at_once(*people, capacity=1)
		[refusal] = [result for result in results if isinstance(result, Exception)]
		self.assertIn("no free place for Counselor", str(refusal))
		self.assertEqual(frappe.db.count("Cmp Registration", {"event": session}), 1)

	def test_two_users_place_one_person_once(self):
		person = make_person("Micah", 30)
		self.people.append(person.name)
		results, session = self.add_at_once(person, person)
		[refusal] = [result for result in results if isinstance(result, Exception)]
		self.assertIn("is registered for", str(refusal))
		self.assertEqual(frappe.db.count("Cmp Registration", {"event": session}), 1)


class TestLastPlace(RaceTestCase):
	def test_the_last_place_goes_to_one_and_the_other_waits(self):
		session = self.make_session(capacity=1)
		statuses = self.register_at_once(
			*((session, person, {}) for person in self.make_people("Anna", "Ben"))
		)
		self.assertCountEqual(statuses, ["Confirmed", "Waitlisted"])

	def test_the_last_before_care_place_goes_to_one_and_the_other_is_refused(self):
		session = self.make_session(items=[{"item": "Before Care", "is_limited": 1, "quantity_needed": 1}])
		care = {"items": [{"item": "Before Care", "my_quantity": 1}]}
		results = self.register_at_once(
			*((session, person, care) for person in self.make_people("Anna", "Ben"))
		)
		self.assert_one_refused(results, "Before Care")

	def test_a_camper_is_registered_for_one_of_two_camp_weeks_on_the_same_days(self):
		[anna] = self.make_people("Anna")
		sessions = [self.make_session(), self.make_session()]
		self.assert_one_refused(
			self.register_at_once(*((session, anna, {}) for session in sessions)), "another camp week"
		)


class TestWaitlist(RaceTestCase):
	def test_one_free_place_goes_to_one_camper(self):
		"""Two runs of the job at once, and two promotions as after two cancellations."""
		for is_job in (True, False):
			with self.subTest(is_job=is_job):
				session = self.make_session(capacity=1)
				people = self.make_people("Anna", "Ben", "Carl")
				first, *waiting = (make_registration(session, person) for person in people)
				first.delete()
				self.enqueue.reset_mock()
				frappe.db.commit()

				promote = refresh_waitlists if is_job else partial(promote_waitlist, session.name)
				self.assertEqual(run_at_once(promote, promote), [None, None])
				frappe.db.rollback()
				statuses = [registration.reload().status for registration in waiting]
				self.assertEqual(statuses, ["Confirmed", "Waitlisted"])
				self.enqueue.assert_called_once()


class TestGroups(RaceTestCase):
	def test_a_group_and_families_compete_for_the_last_places(self):
		"""Two places are free, and one more is held for the group."""
		session = self.make_session(capacity=3)
		group = make_group(session, 1)
		families, campers = self.make_people("Anna", "Ben", "Carl"), self.make_people("Dora", "Emma")
		statuses = self.register_at_once(
			*((session, person, {}) for person in families),
			*((session, person, {"group_reservation": group.name}) for person in campers),
		)
		frappe.db.rollback()
		self.assertCountEqual(statuses, ["Confirmed"] * 3 + ["Waitlisted"] * 2)
		self.assertGreaterEqual(group.reload().spots_used, 1)

	def test_places_are_held_or_given_to_families_and_never_both(self):
		session = self.make_session(capacity=30)
		church = make_group(session).organization
		families = self.make_people("Anna", "Ben")
		frappe.db.commit()
		*statuses, reservation = run_at_once(
			*(lambda person=person: make_registration(session, person).status for person in families),
			lambda: make_group(session, 30, organization=church).name,
		)

		frappe.db.rollback()
		is_held = frappe.db.exists("Cmp Group Reservation", {"event": session.name, "spots_held": 30})
		if is_held:
			self.assertEqual((statuses, reservation), (["Waitlisted"] * 2, is_held))
		else:
			self.assertIsInstance(reservation, frappe.ValidationError)
			self.assertIn("Confirmed", statuses)

	def test_a_place_that_a_group_gives_back_goes_to_the_waitlist_first(self):
		session = self.make_session(capacity=1)
		group = make_group(session, 1)
		waiting, late = self.make_people("Anna", "Ben")
		waiting = make_registration(session, waiting)
		frappe.db.commit()

		def give_back():
			lock_group(group.name).update({"spots_held": 0}).save()

		results = run_at_once(give_back, lambda: make_registration(session, late).status)
		frappe.db.rollback()
		self.assertEqual(results, [None, "Waitlisted"])
		self.assertEqual(waiting.reload().status, "Confirmed")


class TestOrders(RaceTestCase):
	def order_at_once(self, *orders: tuple, is_strict: bool) -> list:
		"""What each (user, order key, lines) gives when all are sent at once."""

		def place(user: str, order_key: str, lines: list[dict]) -> dict:
			frappe.set_user(user)
			return place_order({"lines": lines}, order_key)

		frappe.db.commit()
		return run_at_once(*(partial(place, *order) for order in orders), is_strict=is_strict)

	def test_three_taps_make_one_order(self):
		def tap(is_strict: bool):
			user, children = self.make_family("Anna", "Ben")
			session, key = self.make_session(), frappe.generate_hash(length=32)
			lines = [
				{"attendee": child.name, "session": session.name, "selection": "Camper"} for child in children
			]
			self.enqueue.reset_mock()
			first, *others = self.order_at_once(*[(user, key, lines)] * 3, is_strict=is_strict)

			self.assertEqual(others, [first, first])
			self.assertEqual([row["status"] for row in first["registrations"]], ["Confirmed", "Confirmed"])
			self.assertEqual(frappe.db.count("Cmp Registration", {"event": session.name}), 2)
			self.assertEqual(self.enqueue.call_count, 1)

		self.run_in_each_mode(tap)

	def test_orders_for_other_camp_weeks_do_not_stop_each_other(self):
		def order(is_strict: bool):
			"""Each family names the camp weeks in another order, and the first one has two places for four."""
			dates = [add_days(nowdate(), days) for days in (30, 40, 50)]
			sessions = [
				self.make_session(start_date=date, end_date=date, capacity=capacity).name
				for date, capacity in zip(dates, (2, 0, 0), strict=True)
			]
			orders = []
			for number, first_name in enumerate(("Anna", "Ben", "Carl", "Dora")):
				user, [child] = self.make_family(first_name)
				names = sessions[number % 3 :] + sessions[: number % 3]
				line = {"attendee": child.name, "selection": "Camper"}
				lines = [{**line, "session": session} for session in names]
				orders.append((user, frappe.generate_hash(length=32), lines))
			results = self.order_at_once(*orders, is_strict=is_strict)

			statuses = [
				(row["session"] == sessions[0], row["status"])
				for result in results
				for row in (
					result["registrations"]
					if isinstance(result, dict)
					else [{"session": None, "status": result}]
				)
			]
			self.assertCountEqual(
				statuses,
				[(True, "Confirmed")] * 2 + [(True, "Waitlisted")] * 2 + [(False, "Confirmed")] * 8,
			)

		self.run_in_each_mode(order)


class TestOpeningDay(RaceTestCase):
	"""Twelve families send two children each to two of three camp weeks, all at once.

	So 16 campers want the 9 places of each camp week. A church holds 4 places of the first one for 6 of them, 8
	families want one of 3 places in Before Care in the second one, and 2 families cancel right after their order.
	"""

	CAPACITY, HELD, CARE = 9, 4, 3
	IN_GROUP, CANCEL = (0, 3, 9), (5, 8)

	def test_each_place_goes_to_one_camper_and_everyone_else_waits(self):
		families = [self.make_family(f"Anna {number}", f"Ben {number}") for number in range(12)]
		self.run_in_each_mode(partial(self.open_registration, families))

	def open_registration(self, families: list, is_strict: bool):
		care = {"item": "Before Care", "is_limited": 1, "quantity_needed": self.CARE}
		first_day = 60 if is_strict else 30
		dates = [add_days(nowdate(), first_day + days) for days in (0, 7, 14)]
		weeks = [
			self.make_session(start_date=date, end_date=date, capacity=self.CAPACITY, items=items).name
			for date, items in zip(dates, ([], [care], []), strict=True)
		]
		group = make_group(frappe.get_doc("Cmp Session", weeks[0]), self.HELD)
		frappe.db.commit()
		results = run_at_once(
			*(
				partial(self.sign_up, number, *family, weeks, group.join_code)
				for number, family in enumerate(families)
			),
			is_strict=is_strict,
		)
		frappe.db.rollback()

		self.assertEqual([result for result in results if not isinstance(result, bool)], [])
		self.assertEqual(results.count(True), self.CARE)
		for week, cancelled in zip(weeks, (2, 0, 2), strict=True):
			statuses = frappe.get_all("Cmp Registration", filters={"event": week}, pluck="status")
			waiting = 16 - self.CAPACITY - cancelled
			expected = Counter(Confirmed=self.CAPACITY, Waitlisted=waiting, Cancelled=cancelled)
			self.assertEqual(Counter(statuses), expected)
		self.assertGreaterEqual(group.reload().spots_used, self.HELD)

	def sign_up(self, number: int, user: str, children: list, weeks: list[str], join_code: str) -> bool:
		"""What family *number* does on its phone, each tap a request. Returns whether it got Before Care."""
		frappe.set_user(user)
		lines = [
			{"attendee": child.name, "session": week, "selection": "Camper"}
			for week in (weeks[number % 3], weeks[(number + 1) % 3])
			for child in children
		]
		cart = {"lines": lines, "join_code": join_code if number in self.IN_GROUP else None}
		order_key = frappe.generate_hash(length=32)
		wishes = [line for line in lines if line["session"] == weeks[1]][:1]
		for line in wishes:
			line["items"] = {"Before Care": 1}
		try:
			order = place_order(cart, order_key)
		except frappe.ValidationError as refusal:
			if "Before Care" not in str(refusal):
				raise
			frappe.db.rollback()
			wishes.pop().pop("items")
			order = place_order(cart, order_key)
		frappe.db.commit()

		if number in self.CANCEL:
			for row in order["registrations"]:
				if row["attendee"] == children[0].name:
					cancel_registration(row["name"], CANCEL_REASONS[0])
					frappe.db.commit()
		return bool(wishes)
