# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Places held for a group: who gets them, and when they are free again.

Several requests at once are in campit/tests/test_order_races.py.
"""

from unittest.mock import patch

import frappe
import frappe.client
from frappe.utils import add_days, getdate, nowdate

from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import (
	CODE_LENGTH,
	CODE_SIGNS,
	close_due_groups,
	get_groups_that_travel,
)
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.seats import get_spots
from campit.tests.people import make_person, make_user


def on_day(days: int) -> dict:
	"""The dates of a camp of one day, *days* from today."""
	return {"start_date": add_days(nowdate(), days), "end_date": add_days(nowdate(), days)}


def make_organization(name: str = "Hill Chapel"):
	organization = {"doctype": "Cmp Organization", "organization_name": name, "organization_type": "Church"}
	return frappe.get_doc(organization).insert(ignore_permissions=True)


def make_group(session, spots_held: int = 0, **values):
	"""A reservation of *spots_held* places in *session*, for a new church unless *values* name one."""
	group = {
		"doctype": "Cmp Group Reservation",
		"organization": values.pop("organization", None) or make_organization().name,
		"event": session.name,
		"spots_held": spots_held,
		**values,
	}
	return frappe.get_doc(group).insert(ignore_permissions=True)


def change_group(group, **values):
	group.reload().update(values)
	group.save()


class GroupTestCase(RegistrationTestCase):
	def register(self, session, group=None, **values):
		"""A registration of someone new, with *group* as one of its campers."""
		if group:
			values["group_reservation"] = group.name
		return make_registration(session, make_person("Anna", 10), **values)

	def get_statuses(self, session, *groups) -> list[str]:
		return [self.register(session, group).status for group in groups]


class TestTravelsTogether(GroupTestCase):
	def test_only_with_a_leader(self):
		leader = make_person("Paul", 44).name
		group = make_group(make_open_session(), 2, leader=leader, travels_together=1)
		self.assertEqual(get_groups_that_travel([group.name]), {group.name: "Hill Chapel"})
		change_group(group, leader=None)
		self.assertEqual(group.reload().travels_together, 0)
		change_group(group, travels_together=1)
		self.assertEqual(group.reload().travels_together, 0)
		change_group(group, leader=leader, travels_together=1)
		change_group(group, status="Closed")
		self.assertEqual(get_groups_that_travel([group.name]), {group.name: "Hill Chapel"})
		change_group(group, status="Cancelled")
		self.assertEqual(get_groups_that_travel([group.name]), {})


class TestHeldPlaces(GroupTestCase):
	def test_only_the_group_gets_the_places_that_it_holds(self):
		session = make_open_session(capacity=3)
		group = make_group(session, 2)
		self.assertEqual(get_spots([session.name])[session.name].left, 1)
		self.assertEqual(self.get_statuses(session, None, None), ["Confirmed", "Waitlisted"])
		# The third camper of the group finds no other place.
		self.assertEqual(
			self.get_statuses(session, group, group, group), ["Confirmed", "Confirmed", "Waitlisted"]
		)
		self.assertEqual(group.reload().spots_used, 2)

	def test_one_more_camper_of_the_group_takes_a_normal_place(self):
		session = make_open_session(capacity=2)
		group = make_group(session, 1)
		self.assertEqual(
			self.get_statuses(session, group, group, None), ["Confirmed", "Confirmed", "Waitlisted"]
		)

	def test_a_place_that_a_camper_of_the_group_leaves_stays_with_the_group(self):
		session = make_open_session(capacity=1)
		group = make_group(session, 1)
		camper = self.register(session, group)
		other, waiting = self.register(session), self.register(session, group)
		camper.cancel("Sick")

		self.assertEqual(other.reload().status, "Waitlisted")
		self.assertEqual(waiting.reload().status, "Confirmed")

	def test_staff_of_the_group_take_none_of_its_places(self):
		selections = [{"selection": "Camper"}, {"selection": "Counselor", "is_staff": 1}]
		session = make_open_session(capacity=1, selections=selections)
		group = make_group(session, 1)
		leader = make_person("Ben", 30)
		make_registration(session, leader, selection="Counselor", group_reservation=group.name)

		self.assertEqual(group.reload().spots_used, 0)
		self.assertEqual(self.get_statuses(session, group), ["Confirmed"])

	def test_a_registration_brings_its_church_and_only_the_right_group(self):
		session = make_open_session()
		group = make_group(session, 1)
		self.assertEqual(self.register(session, group).organization, group.organization)
		with self.assertRaises(frappe.ValidationError) as refusal:
			self.register(make_open_session(), group)
		self.assertIn("another camp week", str(refusal.exception))

	def test_the_office_moves_a_camper_out_of_the_group_only_when_there_is_a_place(self):
		session = make_open_session(capacity=1)
		group = make_group(session, 1)
		camper = self.register(session, group)
		camper.group_reservation = None
		self.assertRaises(frappe.ValidationError, camper.save)
		session.capacity = 2
		session.save()
		camper.reload().group_reservation = None
		camper.save()
		self.assertEqual((camper.status, group.reload().spots_used), ("Confirmed", 0))

	def test_a_camper_who_moves_to_another_camp_week_leaves_the_group(self):
		session = make_open_session()
		camper = self.register(session, make_group(session, 1))
		camper.save_by_code(event=make_open_session().name)
		self.assertIsNone(camper.reload().group_reservation)


class TestReservation(GroupTestCase):
	def test_it_starts_with_a_code_a_title_and_a_day(self):
		session = make_open_session(title="Junior Week", **on_day(40))
		group = make_group(session, join_code="GUESS")
		self.assertEqual(group.title, "Hill Chapel, Junior Week")
		self.assertEqual(getdate(group.release_on), getdate(add_days(nowdate(), 26)))
		self.assertEqual(len(group.join_code), CODE_LENGTH)
		self.assertLessEqual(set(group.join_code), set(CODE_SIGNS))
		self.assertFalse(set("01IO") & set(CODE_SIGNS))

		soon = make_open_session(**on_day(5))
		self.assertEqual(getdate(make_group(soon).release_on), getdate(soon.start_date))

	def test_a_new_name_reaches_the_title(self):
		session = make_open_session(title="Junior Week")
		church = make_organization()
		group = make_group(session, organization=church.name)
		church.organization_name = "Valley Chapel"
		church.save()
		session.title = "Teen Week"
		session.save()
		self.assertEqual(group.reload().title, "Valley Chapel, Teen Week")

	def test_it_holds_no_more_places_than_are_free(self):
		session = make_open_session(capacity=10)
		self.register(session)
		make_group(session, 4)
		with self.assertRaises(frappe.ValidationError) as refusal:
			make_group(session, 6)
		self.assertIn("room for 5 places", str(refusal.exception))

		group = make_group(session, 6, status="Requested")
		self.assertRaises(frappe.ValidationError, change_group, group, status="Open")
		change_group(group, status="Open", spots_held=5)
		self.assertRaises(frappe.ValidationError, change_group, group, spots_held=6)

	def test_the_office_may_hold_fewer_places_in_a_camp_week_that_is_too_full(self):
		session = make_open_session(capacity=5)
		group = make_group(session, 5)
		self.register(session, override_reason="The director said yes")
		change_group(group, spots_held=4)
		self.assertEqual(group.reload().spots_held, 4)

	def test_the_day_is_not_after_camp_starts_and_not_over(self):
		session = make_open_session(**on_day(20))
		for day in (21, 0, -1):
			with self.subTest(day=day):
				self.assertRaises(
					frappe.ValidationError, make_group, session, release_on=add_days(nowdate(), day)
				)

	def test_a_family_has_no_access(self):
		group = make_group(make_open_session(), 1)
		with self.set_user(make_user("Camp Family")):
			self.assertRaises(frappe.PermissionError, frappe.get_list, "Cmp Group Reservation")
			self.assertRaises(frappe.PermissionError, frappe.client.get, "Cmp Group Reservation", group.name)


class TestFreedPlaces(GroupTestCase):
	def test_places_go_to_the_waitlist_when_the_group_holds_fewer(self):
		session = make_open_session(capacity=3)
		group = make_group(session, 3)
		waiting = [self.register(session) for _number in range(4)]
		for change, places in (({"spots_held": 2}, 1), ({"spots_held": 1}, 2), ({"status": "Cancelled"}, 3)):
			change_group(group, **change)
			with self.subTest(change=change):
				statuses = [registration.reload().status for registration in waiting]
				self.assertEqual(statuses, ["Confirmed"] * places + ["Waitlisted"] * (4 - places))

	def test_more_places_let_the_waiting_campers_of_the_group_in(self):
		session = make_open_session(capacity=1)
		self.register(session)
		group = make_group(session, 0)
		waiting = self.register(session, group)
		session.capacity = 2
		session.save()
		change_group(group, spots_held=1)
		self.assertEqual(waiting.reload().status, "Confirmed")

	def test_the_daily_job_closes_a_group_on_its_day(self):
		session = make_open_session(capacity=2, **on_day(20))
		due, later = make_group(session, 1), make_group(session, 1)
		waiting = [self.register(session) for _number in range(2)]
		self.assertEqual([row.status for row in waiting], ["Waitlisted", "Waitlisted"])
		due.db_set("release_on", nowdate())
		with patch.object(frappe.db, "commit"):
			close_due_groups()

		self.assertEqual((due.reload().status, later.reload().status), ("Closed", "Open"))
		self.assertEqual([row.reload().status for row in waiting], ["Confirmed", "Waitlisted"])
