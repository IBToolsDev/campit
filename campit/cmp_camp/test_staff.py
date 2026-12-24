# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Placing staff in camp weeks: who does it, whom it takes, who reads about it, and what a family never sees."""

import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.audiences import GROUP, SEASON, SESSION, STAFF, get_subjects
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.recipients import get_reach
from campit.cmp_camp.sending import send_again, send_change, send_order
from campit.cmp_camp.staff import (
	RESTRICTION,
	UNDER_AGE,
	add_staff,
	get_staff_registrations,
	get_staff_warnings,
)
from campit.cmp_camp.test_sending import SendingTestCase, get_queued, make_address
from campit.cmp_staff.doctype.cmp_background_check_type.test_cmp_background_check_type import CHECK_TYPE
from campit.groups import get_groups
from campit.home import CANCEL_REASONS, cancel_registration, get_home, get_pass
from campit.office import approve_registrations, get_exceptions, register_camper
from campit.orders import place_order
from campit.register import get_register
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_orders import make_key

COUNSELOR = {"selection": "Counselor", "is_staff": 1}
SELECTIONS = [{"selection": "Camper"}, COUNSELOR, {"selection": "Cook", "is_staff": 1}]


class StaffTestCase(SendingTestCase):
	"""Ruth with her children Anna and Ben, and Micah of 30, who serves."""

	def setUp(self):
		super().setUp()
		# The people of each test have the same names.
		frappe.db.delete("Cmp Pickup Restriction")
		# The staff checks are in campit/cmp_staff/test_staff_readiness.py.
		frappe.db.set_value(CHECK_TYPE, {"is_active": 1}, "is_active", 0)
		self.manager = make_user("Camp Office")
		self.micah = make_person("Micah", 30, primary_email=make_address())

	def make_staff_week(self, title: str = "Junior Week", first: int = 30, **values):
		return self.make_week(title, first, **{"selections": SELECTIONS, **values})

	def add(self, person, *sessions, selection: str = "Counselor", confirmed=(), key: str | None = None):
		"""Place *person* as the office does. Returns the names of the registrations."""
		names = [session.name for session in sessions]
		with self.set_user(self.manager):
			return add_staff(person.name, json.dumps(names), selection, key or make_key(), list(confirmed))

	def ask(self, person, *sessions, selection: str = "Counselor") -> dict:
		with self.set_user(self.manager):
			return get_staff_warnings(person.name, [session.name for session in sessions], selection)

	def assert_refused(self, words: str, method, *args, **kwargs) -> str:
		with self.assertRaises(frappe.ValidationError) as refusal:
			method(*args, **kwargs)
		self.assertIn(words, str(refusal.exception))
		return str(refusal.exception)

	def make_member(self, first_name: str, age: int, role: str, **values):
		"""Someone in the household of Ruth, with a login."""
		person = make_person(
			first_name, age, primary_email=make_address(), user=make_user("Camp Family"), **values
		)
		self.household.append("members", {"member": person.name, "household_role": role})
		self.household.save()
		return person.reload()

	def give_login(self, person) -> str:
		person.reload().user = make_user("Camp Family")
		person.save()
		return person.user

	def call(self, user: str, method, *args, **kwargs):
		with self.set_user(user):
			return method(*args, **kwargs)

	def get(self, registration: str):
		return frappe.get_doc("Cmp Registration", registration)


class TestAddStaff(StaffTestCase):
	def test_one_counselor_in_eight_weeks_is_eight_registrations_and_one_email(self):
		weeks = [self.make_staff_week(f"Week {number}", 30 + 7 * number) for number in range(8)]
		key = make_key()
		with patch("frappe.enqueue") as enqueue:
			names = self.add(self.micah, *weeks, key=key)
			# A second tap, or the same request again after the connection broke.
			self.assertEqual(self.add(self.micah, *weeks, key=key), names)

		rows = [self.get(name) for name in names]
		self.assertEqual([row.event for row in rows], [week.name for week in weeks])
		self.assertEqual(
			{(row.attendee, row.person, row.selection, row.is_staff, row.status, row.source) for row in rows},
			{(self.micah.name, self.micah.name, "Counselor", 1, "Confirmed", "Office")},
		)
		self.assertEqual(len({row.pass_key for row in rows}), 8)
		self.assertEqual(frappe.db.count("Cmp Registration", {"attendee": self.micah.name}), 8)

		[order] = [call for call in enqueue.call_args_list if "send_order" in call.args[0]]
		send_order(order.kwargs["order_key"])
		[email] = get_queued(self.micah.primary_email)
		for week in weeks:
			self.assertIn(week.title, email["html"])
		self.assertIn("You are on the staff of Week 0, Week 1", email["text"])
		self.assertIn("Counselor", email["text"])

	def test_one_refused_week_refuses_all_and_each_reason_names_its_week(self):
		free, over = self.make_staff_week("Free Week"), self.make_staff_week("Old Week", -20)
		full = self.make_staff_week("Full Week", 50, selections=[{**COUNSELOR, "capacity": 1}])
		without = self.make_week("Quiet Week", 60)
		twice = self.make_staff_week("Twice Week", 70)
		self.add(make_person("Omar", 40), full)
		self.add(self.micah, twice, selection="Cook")
		weeks = (free, over, full, without, twice)
		sentences = [
			"Old Week is over.",
			"Full Week has no free place for Counselor.",
			"Quiet Week has no position Counselor.",
			"Micah Testfamily is registered for Twice Week already.",
		]
		warnings = self.ask(self.micah, *weeks)
		self.assertEqual(warnings["refusals"], sentences)
		message = self.assert_refused("Old Week", self.add, self.micah, *weeks)
		self.assertEqual(message.count("<br>"), 3)
		for sentence in (sentences[1], "This camp week has no place for Counselor.", sentences[3]):
			self.assertIn(sentence, message)
		self.assertFalse(frappe.db.exists("Cmp Registration", {"event": free.name}))
		# Never on a waitlist, and the week that was refused with the others is free still.
		self.assertFalse(frappe.db.exists("Cmp Registration", {"status": "Waitlisted", "is_staff": 1}))
		self.add(self.micah, free)

	def test_a_closed_a_hidden_and_a_running_week_take_staff(self):
		weeks = [
			self.make_staff_week("Hidden Week", 30, publish=0),
			self.make_staff_week("Closed Week", 40, allow_sign_ups=0),
			self.make_staff_week("Girls Week", 50, gender="Female", max_age=12, sign_up_requires_approval=1),
			self.make_staff_week("Running Week", -2),
			self.make_staff_week("Last Day Week", -5),
		]
		self.assertEqual(self.ask(self.micah, *weeks)["refusals"], [])
		names = self.add(self.micah, *weeks)
		self.assertEqual({self.get(name).status for name in names}, {"Confirmed"})

	def test_two_weeks_on_the_same_days_are_only_mentioned(self):
		first, second = self.make_staff_week("Junior Week"), self.make_staff_week("Canoe Trip", 32)
		self.assertEqual(
			self.ask(self.micah, first, second)["notes"], ["Junior Week and Canoe Trip are on the same days."]
		)
		self.add(self.micah, first)
		self.assertEqual(
			self.ask(self.micah, second)["notes"],
			["Micah is also in Junior Week, on the same days as Canoe Trip."],
		)
		self.add(self.micah, second)
		self.assertEqual(self.ask(self.micah, self.make_staff_week("Late Week", 90))["notes"], [])

	def test_staff_take_no_place_of_a_camper(self):
		week = self.make_staff_week(capacity=1)
		self.add(self.micah, week)
		self.assertEqual(make_registration(week, self.anna).status, "Confirmed")

	def test_a_person_without_a_birth_date_and_without_a_household(self):
		guest = make_person("Omar")
		week = self.make_staff_week()
		self.assertFalse(self.ask(guest, week)["is_under_age"])
		[name] = self.add(guest, week)
		registration = self.get(name)
		self.assertEqual((registration.person, registration.household), (guest.name, None))

	def test_someone_under_age_needs_a_tick(self):
		week = self.make_staff_week()
		joel = self.make_member("Joel", 16, CHILD)
		warnings = self.ask(joel, week)
		self.assertTrue(warnings["is_under_age"])
		self.assertEqual(warnings["questions"], {UNDER_AGE: "Joel is 16. Take Joel anyway."})
		self.assert_refused("Something changed", self.add, joel, week)
		self.assert_refused("Something changed", self.add, joel, week, confirmed=[RESTRICTION])
		[name] = self.add(joel, week, confirmed=[UNDER_AGE])
		# As for a camper, a guardian speaks for them.
		self.assertEqual(self.get(name).person, self.mother.name)

		# A child whose age nobody knows is a child too.
		unknown = make_person("Eli")
		make_household("Reed", {make_person("Dan", 40).name: ADULT, unknown.name: CHILD})
		self.assertIn("no birth date", self.ask(unknown, week)["questions"][UNDER_AGE])
		self.assert_refused("Something changed", self.add, unknown, week)

	def test_a_grown_child_of_a_household_is_an_adult(self):
		noah = self.make_member("Noah", 20, CHILD)
		week = self.make_staff_week()
		self.assertEqual(self.ask(noah, week)["questions"], {})
		[name] = self.add(noah, week)
		self.assertEqual((self.get(name).person, self.get(name).registrant_name), (noah.name, noah.full_name))

	def test_only_the_office_places_staff(self):
		week = self.make_staff_week()
		for profile in (
			"Camp Family",
			"Camp Counselor",
			"Camp Nurse",
			"Camp Finance",
			"Camp Safeguarding Lead",
		):
			if not frappe.db.exists("Role Profile", profile):
				continue
			user = make_user(profile)
			with self.subTest(profile), self.set_user(user):
				self.assertRaises(
					frappe.PermissionError,
					add_staff,
					self.micah.name,
					[week.name],
					"Counselor",
					make_key(),
					[],
				)
				self.assertRaises(
					frappe.PermissionError, get_staff_warnings, self.micah.name, [week.name], "Counselor"
				)

	def test_a_request_without_a_week_is_refused(self):
		self.assert_refused("Choose a camp week", self.add, self.micah)

	def test_the_list_for_other_code_has_the_confirmed_staff(self):
		week, later = self.make_staff_week(), self.make_staff_week("Teen Week", 40)
		make_registration(week, self.anna)
		staff, cancelled = self.add(self.micah, week, later)
		self.get(cancelled).cancel("Sick")
		rows = get_staff_registrations({"event": ("in", [week.name, later.name])})
		self.assertEqual(
			[(row.name, row.session_title, row.selection) for row in rows],
			[(staff, "Junior Week", "Counselor")],
		)


class TestTheOfficeAfterwards(StaffTestCase):
	def setUp(self):
		super().setUp()
		self.week = self.make_staff_week()
		self.registration = self.get(self.add(self.micah, self.week)[0])

	def test_nobody_goes_from_the_campers_to_the_staff_or_back(self):
		"""A camper on the staff would pass the tick for their age and for a restriction."""
		camper = make_registration(self.week, self.anna)
		teens = self.make_staff_week("Teen Week", 40)
		for registration, selection in ((camper, "Counselor"), (self.registration, "Camper")):
			with self.subTest(selection):
				registration.reload().selection = selection
				self.assert_refused("Choose one of these", registration.save)
				self.assert_refused(
					"Choose one of these", registration.reload().move, teens.name, selection, "Please"
				)
				# While it is cancelled the form checks nothing.
				registration.reload().cancel("Sick")
				registration.selection = selection
				registration.save()
				self.assert_refused("Choose one of these", registration.reinstate)
		self.assertEqual(self.get(camper.name).is_staff, 0)

	def test_the_flag_cannot_be_typed(self):
		week = self.make_staff_week("Teen Week", 40)
		with self.set_user(self.manager):
			self.assert_refused(
				"Add Staff",
				make_registration,
				week,
				self.micah,
				by_code=False,
				selection="Counselor",
				is_staff=1,
			)
			camper = make_registration(week, self.anna, by_code=False, is_staff=1)
			self.assertFalse(camper.is_staff)
			self.assert_refused(
				"Add Staff", register_camper, week.name, self.ben.name, make_key(), selection="Counselor"
			)

	def test_the_office_moves_staff_without_a_reason(self):
		closed = self.make_staff_week("Teen Week", 40, publish=0)
		full = self.make_staff_week("Full Week", 50, selections=[{**COUNSELOR, "capacity": 1}])
		self.add(make_person("Omar", 40), full)
		over = self.make_staff_week("Old Week", -20)
		with self.set_user(self.manager):
			for week, words in ((full, "no free place for Counselor"), (over, "is over")):
				found = get_exceptions(week.name, self.micah.name, "Counselor", self.registration.name)
				self.assertIn(words, found["refusal"])
				# No reason passes it.
				self.assert_refused(words, self.registration.reload().move, week.name, None, "Please")
			found = get_exceptions(closed.name, self.micah.name, "Cook", self.registration.name)
			self.assertEqual(found, {"refusal": None, "passes": [], "is_reason_required": False})
			self.registration.reload().move(closed.name, "Cook")
		moved = self.get(self.registration.name)
		self.assertEqual((moved.event, moved.selection, moved.status), (closed.name, "Cook", "Confirmed"))

	def test_a_cancelled_place_can_be_taken_back_until_the_week_is_over(self):
		self.registration.cancel("Sick")
		self.registration.reinstate()
		self.assertEqual(self.get(self.registration.name).status, "Confirmed")
		self.registration.cancel("Sick")
		self.add(self.micah, self.week, selection="Cook")
		self.assert_refused("registered for Junior Week already", self.registration.reinstate)

	def test_one_that_waited_from_before_can_still_be_approved(self):
		self.registration.db_set("status", "Pending")
		with self.set_user(self.manager):
			self.assertEqual(approve_registrations([self.registration.name])["approved"], 1)
		self.assertEqual(self.get(self.registration.name).status, "Confirmed")


class TestTheFamilyApp(StaffTestCase):
	"""Noah of 20 lives with his mother, and the household calls him a Child."""

	def setUp(self):
		super().setUp()
		self.week = self.make_staff_week(selections=[{"selection": "Camper"}, COUNSELOR])
		self.noah = self.make_member("Noah", 20, CHILD)
		self.ruth = self.give_login(self.mother)

	def test_an_order_never_takes_a_staff_selection(self):
		alone = self.make_staff_week("Work Week", 60, selections=[COUNSELOR])
		for week in (self.week, alone):
			for person in (self.mother, self.anna, self.noah):
				with self.subTest(week.title, person=person.first_name):
					line = {"attendee": person.name, "session": week.name, "selection": "Counselor"}
					for more in ({}, {"is_staff": 1}):
						cart = {"lines": [{**line, **more}]}
						self.assertRaises(
							frappe.ValidationError, self.call, self.ruth, place_order, cart, make_key()
						)
			self.assertFalse(frappe.db.exists("Cmp Registration", {"event": week.name}))

	def test_a_refusal_names_no_staff_selection(self):
		cart = {"lines": [{"attendee": self.anna.name, "session": self.week.name, "selection": "Rider"}]}
		words = self.assert_refused("Camper", self.call, self.ruth, place_order, cart, make_key())
		self.assertNotIn("Counselor", words)

	def test_a_week_with_only_staff_selections_takes_campers_without_one(self):
		week = self.make_staff_week("Retreat", 60, selections=[COUNSELOR])
		register = self.call(self.ruth, get_register)
		self.assertNotIn("Counselor", json.dumps(register, default=str))
		choice = register["choices"][self.anna.name][week.name]
		self.assertEqual((choice["state"], choice["selections"]), ("Open", []))
		cart = {"lines": [{"attendee": self.anna.name, "session": week.name, "selection": None}]}
		[registration] = self.call(self.ruth, place_order, cart, make_key())["registrations"]
		self.assertEqual((registration["selection"], registration["status"]), (None, "Confirmed"))
		self.add(self.micah, week)

	def test_the_parents_of_a_grown_child_see_nothing(self):
		[name] = self.add(self.noah, self.week)
		self.assertEqual(self.call(self.ruth, get_home)["cards"], [])
		self.assertRaises(frappe.PermissionError, self.call, self.ruth, get_pass, name)
		self.assertRaises(
			frappe.PermissionError, self.call, self.ruth, cancel_registration, name, CANCEL_REASONS[0]
		)

		register = json.dumps(self.call(self.ruth, get_register), default=str)
		self.assertNotIn("Counselor", register)
		choice = json.loads(register)["choices"][self.noah.name][self.week.name]
		self.assertEqual(
			(choice["state"], choice["reason"]),
			("Not eligible", "Noah cannot be registered for these days. Please call the camp."),
		)
		cart = {"lines": [{"attendee": self.noah.name, "session": self.week.name, "selection": "Camper"}]}
		words = self.assert_refused("call the camp", self.call, self.ruth, place_order, cart, make_key())
		for word in ("registered for this", "staff", "Counselor"):
			self.assertNotIn(word, words)

		[card] = self.call(self.noah.user, get_home)["cards"]
		self.assertEqual((card["registration"], card["position"]), (name, "Counselor"))

	def test_a_spouse_sees_nothing_either(self):
		peter = self.make_member("Peter", 41, ADULT)
		[name] = self.add(self.mother, self.week)
		self.assertEqual(self.call(peter.user, get_home)["cards"], [])
		self.assertRaises(frappe.PermissionError, self.call, peter.user, get_pass, name)
		self.assertEqual([card["registration"] for card in self.call(self.ruth, get_home)["cards"]], [name])

	def test_a_guardian_sees_a_junior_counselor(self):
		joel = self.make_member("Joel", 16, CHILD)
		[name] = self.add(joel, self.week, confirmed=[UNDER_AGE])
		for user in (self.ruth, joel.user):
			self.assertEqual([card["registration"] for card in self.call(user, get_home)["cards"]], [name])

	def test_a_staff_member_does_not_cancel_in_the_app(self):
		[name] = self.add(self.noah, self.week)
		self.week.reload().start_time = "15:00:00"
		self.week.save()
		card = self.call(self.noah.user, get_pass, name)
		self.assertEqual(
			(card["can_cancel"], card["position"], card["start_time"]), (False, "Counselor", None)
		)
		self.assertTrue(card["qr_code"])
		self.assert_refused(
			"Please call the camp", self.call, self.noah.user, cancel_registration, name, CANCEL_REASONS[0]
		)
		self.assertEqual(self.get(name).status, "Confirmed")

	def test_the_leader_of_a_group_sees_no_staff(self):
		group = make_group(self.week, 3, leader=self.mother.name)
		make_registration(self.week, self.anna, group_reservation=group.name)
		registration = self.get(self.add(self.micah, self.week)[0])
		registration.group_reservation = group.name
		registration.save()
		[shown] = self.call(self.ruth, get_groups)
		self.assertEqual([camper["attendee_name"] for camper in shown["campers"]], ["Anna Testfamily"])
		self.assertEqual(shown["spots_used"], 1)


class TestEmails(StaffTestCase):
	def place(self, person, *weeks, **values) -> list:
		names = self.add(person, *weeks, **values)
		send_order(self.get(names[0]).order_key)
		return [self.get(name) for name in names]

	def test_only_a_grown_child_reads_about_their_place(self):
		noah = self.make_member("Noah", 20, CHILD)
		week = self.make_staff_week(confirmation_text="Bring a teddy bear.", start_time="15:00:00")
		[registration] = self.place(noah, week)
		send_change(registration.name, "Reinstated")
		self.assertEqual(send_again(registration.name), [noah.primary_email])
		registration.cancel("He is needed at home")
		send_change(registration.name, "Cancelled")

		self.assertEqual(get_queued(self.address), [])
		placed, back, _again, cancelled = get_queued(noah.primary_email)
		self.assertIn("On the staff of", placed["subject"])
		for email in (placed, back):
			self.assertIn("You are on the staff of Junior Week.", email["text"])
		self.assertIn("You are no longer on the staff of Junior Week.", cancelled["text"])
		# The words, the note and the times of the families of campers, and the reason of the office.
		for email in (placed, back, cancelled):
			for words in (
				"Thank you for registering",
				"your registration",
				"teddy",
				"Arrive",
				"needed at home",
			):
				self.assertNotIn(words, email["text"])

	def test_a_guardian_reads_about_a_junior_counselor(self):
		joel = make_person("Joel", 16, primary_email=make_address())
		self.household.append("members", {"member": joel.name, "household_role": CHILD})
		self.household.save()
		week, later = self.make_staff_week(), self.make_staff_week("Teen Week", 40)
		[registration] = self.place(joel, week, confirmed=[UNDER_AGE])
		registration.move(later.name)
		send_change(registration.name, "Moved")

		self.assertEqual(get_queued(joel.primary_email), [])
		placed, moved = get_queued(self.address)
		self.assertIn("Joel Testfamily is on the staff of Junior Week.", placed["text"])
		self.assertIn("on the staff of another camp week now: Teen Week.", moved["text"])

	def test_a_message_to_the_staff_reaches_the_placed_staff_only(self):
		noah = self.make_member("Noah", 20, CHILD)
		week, other = self.make_staff_week(), self.make_staff_week("Teen Week", 40)
		make_registration(week, self.anna)
		self.add(noah, week)
		self.add(self.micah, week)
		self.get(self.add(make_person("Omar", 40, primary_email=make_address()), week)[0]).cancel("Sick")
		self.add(make_person("Lea", 40, primary_email=make_address()), other)

		def get_addresses(send_to: str, name: str | None = week.name, roles=None) -> set[str]:
			reach = get_reach(get_subjects(send_to, name), "Email", "Camp Updates", roles)
			return {recipient.address for recipient in reach.waiting}

		staff = {noah.primary_email, self.micah.primary_email}
		self.assertEqual(get_addresses(STAFF), staff)
		# Their households get no copy, also not when the office ticks that.
		self.assertEqual(get_addresses(STAFF, roles=[ADULT]), staff)
		self.assertEqual(get_addresses(SESSION), {self.address})
		self.assertLessEqual({*staff, self.address}, get_addresses(SEASON, None))
		group = make_group(other, 1)
		self.assertFalse(get_addresses(GROUP, group.name) & staff)
