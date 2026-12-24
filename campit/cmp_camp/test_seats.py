# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who gets a place, who waits, and what is left. Two orders at once are in tests/test_order_races.py."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

from campit.cmp_camp.doctype.cmp_registration.cmp_registration import HOLD_OVER
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.seats import FEW_LEFT, get_spots, promote_waitlist, refresh_waitlists
from campit.tests.people import make_person, make_user

SELECTIONS = [
	{"selection": "Camper", "capacity": 2},
	{"selection": "Leader"},
	{"selection": "Counselor", "capacity": 1, "is_staff": 1},
]


class SeatsTestCase(RegistrationTestCase):
	def register(self, session, selection: str = "Camper", age: int = 10, **values):
		"""The registration of someone new, who has the *values* that belong to a person."""
		gender = values.pop("gender", "Unverified")
		return make_registration(
			session, make_person("Anna", age, gender=gender), selection=selection, **values
		)

	def get_status(self, *args, **values) -> str:
		return self.register(*args, **values).status


class TestStatusOfANewRegistration(SeatsTestCase):
	def test_the_camp_week_is_full_for_every_camper_selection(self):
		session = make_open_session(capacity=3, selections=SELECTIONS)
		statuses = [
			self.get_status(session, name) for name in ("Camper", "Camper", "Camper", "Leader", "Leader")
		]

		self.assertEqual(statuses, ["Confirmed", "Confirmed", "Waitlisted", "Confirmed", "Waitlisted"])

	def test_staff_take_only_the_places_of_their_selection_and_wait_for_nothing(self):
		selections = [{"selection": "Camper"}, SELECTIONS[2]]
		session = make_open_session(capacity=1, sign_up_requires_approval=1, selections=selections)
		self.assertEqual(self.get_status(session, "Counselor", age=20), "Confirmed")
		self.assertEqual(self.get_status(session, "Camper"), "Pending")
		self.assertEqual(self.get_status(session, "Camper"), "Waitlisted")
		with self.assertRaises(frappe.ValidationError) as refusal:
			self.register(session, "Counselor", age=20)
		self.assertIn("no free place for Counselor", str(refusal.exception))

	def test_girls_and_boys_have_their_own_places(self):
		session = make_open_session(capacity=10, female_capacity=1, male_capacity=1)
		self.assertEqual(self.get_status(session, gender="Female"), "Confirmed")
		self.assertEqual(self.get_status(session, gender="Female"), "Waitlisted")
		self.assertEqual(self.get_status(session, gender="Male"), "Confirmed")
		# The office asks first.
		self.assertEqual(self.get_status(session, gender="Unverified"), "Pending")
		self.assertEqual(self.get_status(make_open_session(), gender="Unverified"), "Confirmed")

	def test_who_holds_a_place(self):
		for status, hold, is_taken in (
			("Confirmed", None, True),
			("Pending", None, True),
			("Pending", add_to_date(now_datetime(), hours=1), True),
			("Pending", add_to_date(now_datetime(), hours=-1), False),
			("Waitlisted", None, False),
			("Cancelled", None, False),
		):
			session = make_open_session(capacity=1)
			self.register(session).db_set({"status": status, "hold_expires_on": hold})
			with self.subTest(status=status, hold=hold):
				self.assertEqual(self.get_status(session), "Waitlisted" if is_taken else "Confirmed")

	def test_a_full_extra_is_a_refusal_that_names_it(self):
		session = make_open_session(
			capacity=1,
			items=[{"item": "Before Care", "is_limited": 1, "quantity_needed": 2}, {"item": "Shirt"}],
		)
		self.register(session, items=[{"item": "Before Care", "my_quantity": 1}])
		for item, quantity, words in (
			("Before Care", 2, "Only 1 more of Before Care"),
			("Pony", 1, "Pony is not an extra"),
			("Shirt", 0, "quantity must be 1"),
		):
			with self.subTest(item=item), self.assertRaises(frappe.ValidationError) as refusal:
				self.register(session, items=[{"item": item, "my_quantity": quantity}])
			self.assertIn(words, str(refusal.exception))

		# Someone who waits holds none of it.
		for _number in range(2):
			items = [{"item": "Before Care", "my_quantity": 1}, {"item": "Shirt", "my_quantity": 30}]
			self.assertEqual(self.register(session, items=items).status, "Waitlisted")

	def test_a_selection_of_another_camp_week_is_refused(self):
		session = make_open_session(selections=SELECTIONS)
		for selection in ("Adult", "", None):
			with self.subTest(selection=selection), self.assertRaises(frappe.ValidationError) as refusal:
				self.register(session, selection)
			self.assertIn("Camper, Leader.", str(refusal.exception))

	def test_a_closed_camp_week_needs_a_reason(self):
		session = make_open_session(publish=0, capacity=1, max_age=9)
		self.assertRaises(frappe.ValidationError, self.register, session)
		office = make_user("Camp Office")
		with self.set_user(office):
			for _number in range(2):
				registration = self.register(session, override_reason="The director said yes")
				self.assertEqual((registration.status, registration.overridden_by), ("Confirmed", office))


class TestOfficeChanges(SeatsTestCase):
	def test_another_selection_or_more_extras_need_a_place(self):
		items = [{"item": "Before Care", "is_limited": 1, "quantity_needed": 3}]
		session = make_open_session(selections=SELECTIONS, items=items)
		self.register(session)
		self.register(session, items=[{"item": "Before Care", "my_quantity": 1}])
		leader = self.register(session, "Leader", items=[{"item": "Before Care", "my_quantity": 1}])

		leader.selection = "Camper"
		self.assertRaises(frappe.ValidationError, leader.save)
		leader.reload().selection = "Counselor"
		self.assertRaises(frappe.ValidationError, leader.save)
		leader.reload().items[0].my_quantity = 3
		self.assertRaises(frappe.ValidationError, leader.save)
		leader.reload().items[0].my_quantity = 2
		leader.save()

		# A camp week that shrank refuses no other change.
		session.reload().capacity = 2
		session.save()
		leader.notes = "Called on Monday"
		leader.save()

	def test_the_office_finds_out_the_gender_and_then_approves(self):
		session = make_open_session(female_capacity=1)
		self.register(session, gender="Female")
		registration = self.register(session)
		self.assertEqual(registration.status, "Pending")
		self.assertRaises(frappe.ValidationError, registration.approve)

		frappe.db.set_value("Cmp Person", registration.attendee, "gender", "Female")
		registration.approve()
		self.assertEqual(registration.status, "Waitlisted")

		girls = make_open_session(gender="Female", start_date=add_days(nowdate(), 60), end_date=None)
		registration = self.register(girls)
		frappe.db.set_value("Cmp Person", registration.attendee, "gender", "Male")
		self.assertRaises(frappe.ValidationError, registration.approve)


class TestWaitlist(SeatsTestCase):
	def get_stored_status(self, registration) -> str:
		return frappe.db.get_value("Cmp Registration", registration.name, "status")

	def test_a_freed_place_goes_to_the_oldest_who_fits(self):
		session = make_open_session(capacity=2, female_capacity=1, male_capacity=1)
		girl, _boy = self.register(session, gender="Female"), self.register(session, gender="Male")
		waiting = [self.register(session, gender=gender) for gender in ("Male", "Female", "Female")]
		self.assertEqual({registration.status for registration in waiting}, {"Waitlisted"})

		girl.cancel("Sick")
		statuses = [self.get_stored_status(registration) for registration in waiting]
		self.assertEqual(statuses, ["Waitlisted", "Confirmed", "Waitlisted"])

	def test_decline_frees_a_place_and_the_next_one_waits_for_the_office(self):
		session = make_open_session(capacity=1, sign_up_requires_approval=1)
		first, second = self.register(session), self.register(session)
		self.assertEqual(second.status, "Waitlisted")

		first.decline()
		self.assertEqual(self.get_stored_status(second), "Pending")

	def test_someone_whose_extra_is_gone_waits_and_the_next_one_comes(self):
		session = make_open_session(
			capacity=2, items=[{"item": "Before Care", "is_limited": 1, "quantity_needed": 1}]
		)
		care = [{"item": "Before Care", "my_quantity": 1}]
		first = self.register(session)
		holder = self.register(session)
		needs_care, next_one = self.register(session, items=care), self.register(session)
		holder.append("items", care[0])
		holder.save()

		first.cancel("Sick")
		self.assertEqual(self.get_stored_status(needs_care), "Waitlisted")
		self.assertEqual(self.get_stored_status(next_one), "Confirmed")

	def test_more_places_are_given_out_and_none_in_a_week_that_has_begun(self):
		session = make_open_session(capacity=1)
		self.register(session)
		waiting = [self.register(session) for _number in range(3)]
		session.reload().update({"capacity": 3, "start_date": add_days(nowdate(), -1)})
		session.save()
		promote_waitlist(session.name)
		self.assertEqual({self.get_stored_status(registration) for registration in waiting}, {"Waitlisted"})

		session.update({"start_date": nowdate()})
		session.save()
		promote_waitlist(session.name)
		statuses = [self.get_stored_status(registration) for registration in waiting]
		self.assertEqual(statuses, ["Confirmed", "Confirmed", "Waitlisted"])

	def test_a_reinstated_camper_waits_when_the_place_is_gone(self):
		session = make_open_session(capacity=1)
		first, second = self.register(session), self.register(session)
		first.cancel("Sick")
		self.assertEqual(self.get_stored_status(second), "Confirmed")

		first.reinstate()
		self.assertEqual(first.status, "Waitlisted")


class TestRefreshWaitlists(SeatsTestCase):
	def setUp(self):
		# The job looks at every camp week of the site.
		frappe.db.delete("Cmp Registration")

	def refresh(self):
		"""Run the job, and return how often it stored its changes."""
		with patch.object(frappe.db, "commit") as commit, patch.object(frappe.db, "rollback") as rollback:
			refresh_waitlists()
			rollback.assert_not_called()
		return commit.call_count

	def hold(self, registration, hours: int):
		values = {"status": "Pending", "hold_expires_on": add_to_date(now_datetime(), hours=hours)}
		registration.db_set(values)

	def test_a_hold_that_ran_out_gives_its_place_to_the_waitlist(self):
		session = make_open_session(capacity=2)
		over, live, first, second = (self.register(session) for _number in range(4))
		self.hold(over, hours=-1)
		self.hold(live, hours=1)
		for_office = self.register(make_open_session(sign_up_requires_approval=1))

		self.assertEqual(self.refresh(), 1)
		statuses = [registration.reload().status for registration in (over, live, first, second, for_office)]
		self.assertEqual(statuses, ["Cancelled", "Pending", "Confirmed", "Waitlisted", "Pending"])
		self.assertEqual((over.cancel_reason, over.hold_expires_on), (HOLD_OVER, None))
		self.assertTrue(over.cancelled_on)

	def test_a_deleted_registration_and_a_raised_capacity_free_places(self):
		session = make_open_session(capacity=1)
		first, *waiting = (self.register(session) for _number in range(4))
		first.delete()
		session.reload().capacity = 2
		session.save()

		self.refresh()
		statuses = [registration.reload().status for registration in waiting]
		self.assertEqual(statuses, ["Confirmed", "Confirmed", "Waitlisted"])

	def test_a_camp_week_that_is_over_is_left_alone(self):
		session = make_open_session(capacity=1)
		self.register(session)
		self.register(session)
		frappe.db.set_value(
			"Cmp Session", session.name, {"start_date": add_days(nowdate(), -1), "capacity": 2}
		)
		self.assertEqual(self.refresh(), 0)

	def test_one_camp_week_that_fails_does_not_stop_the_others(self):
		sessions = [make_open_session(capacity=1) for _number in range(2)]
		for session in sessions:
			for _number in range(2):
				self.register(session)
		for error, logs in ((frappe.QueryDeadlockError, 0), (ValueError, 1)):
			with (
				self.subTest(error=error.__name__),
				patch.object(frappe.db, "commit") as commit,
				patch.object(frappe.db, "rollback") as rollback,
				patch.object(frappe, "log_error") as log_error,
				patch("campit.cmp_camp.seats.promote_waitlist", side_effect=[error, None]),
			):
				refresh_waitlists()
				counts = (commit.call_count, rollback.call_count, log_error.call_count)
				self.assertEqual(counts, (1, 1, logs))


class TestSpots(SeatsTestCase):
	def get_spots(self, session) -> frappe._dict:
		return get_spots([session.name])[session.name]

	def test_a_camp_week_without_limits(self):
		session = make_open_session(items=[{"item": "Shirt"}])
		self.register(session)
		spots = self.get_spots(session)

		self.assertEqual((spots.left, spots.is_full, spots.is_few), (None, False, False))
		self.assertEqual(spots.selections, {"Camper": {"left": None, "is_full": False}})
		self.assertEqual((spots.genders, spots["items"]), ({}, {"Shirt": {"left": None, "is_full": False}}))

	def test_each_part_shows_what_is_left_of_it(self):
		session = make_open_session(
			capacity=4,
			female_capacity=3,
			selections=SELECTIONS,
			items=[{"item": "Before Care", "is_limited": 1, "quantity_needed": 2}],
		)
		self.register(session, gender="Female", items=[{"item": "Before Care", "my_quantity": 2}])
		self.register(session, "Leader", gender="Male")
		self.register(session, "Counselor", age=20, gender="Female")
		spots = self.get_spots(session)

		self.assertEqual((spots.left, spots.is_full, spots.is_few), (2, False, True))
		self.assertEqual(
			{name: part["left"] for name, part in spots.selections.items()},
			{
				"Camper": 1,
				"Leader": 2,
				"Counselor": 0,
			},
		)
		self.assertTrue(spots.selections["Counselor"]["is_full"])
		self.assertEqual(spots.genders, {"Female": {"left": 2, "is_full": False}})
		self.assertEqual(spots["items"], {"Before Care": {"left": 0, "is_full": True}})
		self.assertEqual(frappe.get_doc("Cmp Session", session.name).items[0].quantity_signed_up, 2)

	def test_a_week_whose_selections_are_full_is_full(self):
		session = make_open_session(capacity=60, selections=[SELECTIONS[0], SELECTIONS[2]])
		self.assertEqual(self.get_spots(session).left, 2)
		for _number in range(2):
			self.register(session)
		self.assertTrue(self.get_spots(session).is_full)
		self.assertEqual(self.get_spots(session).selections["Counselor"]["left"], 1)

	def test_a_week_of_places_for_girls_and_for_boys_is_as_large_as_both(self):
		session = make_open_session(capacity=60, female_capacity=20, male_capacity=10)
		self.assertEqual(self.get_spots(session).left, 30)
		self.assertFalse(self.get_spots(session).is_few)
		girls = make_open_session(capacity=60, gender="Female", female_capacity=FEW_LEFT)
		self.assertTrue(self.get_spots(girls).is_few)

	def test_nothing_is_left_below_zero(self):
		session = make_open_session(capacity=2)
		for _number in range(2):
			self.register(session)
		session.reload().capacity = 1
		session.save()
		self.assertEqual(self.get_spots(session).left, 0)
