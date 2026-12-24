# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the leader of a church group sees and does in the web app, and the emails with the link to join."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from campit.accounts import get_address, link_or_ask
from campit.cmp_camp import email_templates
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import (
	change_group,
	make_group,
	on_day,
)
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.test_sending import SendingTestCase, get_queued, make_address
from campit.groups import (
	INVITATIONS_A_DAY,
	get_groups,
	hold_fewer,
	invite_families,
	save_cabin_notes,
	send_join_link,
)
from campit.tests.people import make_person, make_user
from campit.www import camp_app


class GroupScreenTestCase(SendingTestCase):
	"""A group with ten places of a camp week for twelve, and its leader."""

	def setUp(self):
		super().setUp()
		self.leader = make_user("Camp Family")
		self.person = make_person("Sam", 40, user=self.leader, primary_email=get_address(self.leader))
		self.week = self.make_week(capacity=12)
		self.group = make_group(self.week, 10, leader=self.person.name)

	def call(self, method, *args, user: str | None = None, **kwargs):
		with self.set_user(user or self.leader):
			return method(*args, **kwargs)

	def join(self, *names: str, **values) -> list:
		values = {"group_reservation": self.group.name, **values}
		return [make_registration(self.week, make_person(name, 10), **values) for name in names]


class TestGroupScreen(GroupScreenTestCase):
	def test_a_leader_reads_who_comes_and_nothing_else_about_them(self):
		"""No contact, birth date, health or money: these keys, and no more."""
		[anna] = self.join("Anna")
		anna.db_set({"forms_status": "Missing", "missing_items": "Health form\nWaiver"})
		[group] = self.call(get_groups)
		self.assertEqual(
			set(group),
			{
				"name",
				"organization",
				"session_title",
				"start_date",
				"end_date",
				"status",
				"join_code",
				"release_on",
				"spots_held",
				"spots_used",
				"spots_free",
				"cabin_notes",
				"campers",
			},
		)
		self.assertEqual((group["spots_held"], group["spots_used"], group["spots_free"]), (10, 1, 9))
		self.assertEqual(
			group["campers"],
			[
				{
					"attendee_name": "Anna Testfamily",
					"selection": anna.selection,
					"status": "Confirmed",
					"has_all_forms": False,
					"missing_items": ["Health form", "Waiver"],
				}
			],
		)

	def test_a_leader_hears_nothing_of_a_confidential_form(self):
		"""Its name is not among the missing items (campit/cmp_camp/readiness.py), and nothing hints at it."""
		anna, ben, cara = self.join("Anna", "Ben", "Cara")
		anna.db_set({"forms_status": "Complete", "missing_items": None})
		ben.db_set({"forms_status": "Missing", "missing_items": None})
		cara.db_set({"status": "Pending", "forms_status": None, "missing_items": None})
		[group] = self.call(get_groups)
		found = [(camper["has_all_forms"], camper["missing_items"]) for camper in group["campers"]]
		self.assertEqual(found, [(True, []), (True, []), (False, [])])

	def test_a_leader_sees_only_the_groups_that_they_lead_now(self):
		for values in (
			{"leader": make_person("Joan", 40).name},
			{},
			{"leader": self.person.name, "status": "Cancelled"},
		):
			make_group(self.week, **values)
		over = make_group(self.week, leader=self.person.name)
		over.db_set("event", self.make_week("Winter Camp", -20).name)
		later = make_group(self.make_week("Canoe Trip", 60), leader=self.person.name)
		self.assertEqual([group["name"] for group in self.call(get_groups)], [self.group.name, later.name])

		parent = make_user("Camp Family")
		self.assertEqual(self.call(get_groups, user=parent), [])
		make_person("Ruth", 40, user=parent)
		self.assertEqual(self.call(get_groups, user=parent), [])

	def test_a_cancelled_camper_and_the_code_of_a_closed_group_are_not_shown(self):
		[anna, _ben] = self.join("Anna", "Ben")
		anna.cancel("Our plans changed")
		change_group(self.group, status="Closed")
		[group] = self.call(get_groups)
		self.assertEqual([camper["attendee_name"] for camper in group["campers"]], ["Ben Testfamily"])
		self.assertEqual((group["join_code"], group["spots_free"]), (None, 0))

	def test_the_app_shows_the_group_only_to_its_leader(self):
		for user, leads_group in ((self.leader, True), (make_user("Camp Family"), False)):
			context = frappe._dict()
			self.call(camp_app.get_context, context, user=user)
			self.assertIs(context.boot["campit"]["leads_group"], leads_group)

	def test_a_leader_whose_age_the_camp_does_not_know_gets_into_the_app(self):
		"""The office typed only a name and an address."""
		user = make_user("Camp Family")
		person = make_person("Joan", primary_email=get_address(user))
		self.assertEqual(self.call(link_or_ask, user=user)["state"], "office")
		make_group(self.week, leader=person.name)
		self.assertEqual(self.call(link_or_ask, user=user)["state"], "ready")
		self.assertEqual(person.reload().user, user)

	def test_a_child_leads_no_group(self):
		self.assertRaises(frappe.ValidationError, make_group, self.week, leader=make_person("Ben", 12).name)


class TestGiveBack(GroupScreenTestCase):
	def test_giving_back_five_places_promotes_five(self):
		waiting = self.join(
			*("Anna", "Ben", "Clara", "Dan", "Eve", "Finn", "Grace", "Hugo"), group_reservation=None
		)
		self.assertEqual([row.status for row in waiting], ["Confirmed"] * 2 + ["Waitlisted"] * 6)
		self.call(hold_fewer, self.group.name, 5)
		self.assertEqual([row.reload().status for row in waiting], ["Confirmed"] * 7 + ["Waitlisted"])

		# A second tap, and a leader who wants more.
		for spots_held in (5, 10):
			self.call(hold_fewer, self.group.name, spots_held)
		self.assertEqual(self.group.reload().spots_held, 5)
		self.assertRaises(frappe.ValidationError, self.call, hold_fewer, self.group.name, -1)

	def test_a_closed_group_has_nothing_to_give_back(self):
		change_group(self.group, status="Closed")
		self.assertRaises(frappe.ValidationError, self.call, hold_fewer, self.group.name, 5)

	def test_the_notes_are_the_leaders_to_write(self):
		self.call(save_cabin_notes, self.group.name, " Anna and Clara stay together. ")
		self.assertEqual(self.group.reload().cabin_notes, "Anna and Clara stay together.")

	def test_nobody_else_changes_the_group_or_learns_that_it_exists(self):
		"""Not the leader of another group, and in the same words as for no group at all."""
		user = make_user("Camp Family")
		make_group(self.week, leader=make_person("Joan", 40, user=user).name)
		words = set()
		for method, value in ((hold_fewer, 0), (save_cabin_notes, "x"), (invite_families, [make_address()])):
			for group in (self.group.name, "CGRP-9999"):
				with self.subTest(method=method.__name__, group=group):
					with self.assertRaises(frappe.PermissionError) as refusal:
						self.call(method, group, value, user=user)
					words.add(str(refusal.exception))
		self.assertEqual(len(words), 1)
		self.assertEqual(self.group.reload().spots_held, 10)


class TestJoinLink(GroupScreenTestCase):
	def invite(self, *emails: str) -> list[str]:
		"""Invite, do the background job, and return the addresses that it got."""
		with patch("campit.groups.frappe.enqueue") as enqueue:
			self.call(invite_families, self.group.name, list(emails))
		self.assertTrue(enqueue.call_args.kwargs.pop("enqueue_after_commit"))
		send_join_link(**enqueue.call_args.kwargs)
		return enqueue.call_args.kwargs["addresses"]

	def test_an_invitation_goes_to_the_typed_addresses_only(self):
		blocked = make_address()
		self.unsubscribe(blocked)
		before = set(frappe.get_all("Email Queue Recipient", pluck="name"))
		self.invite(f" {self.address.upper()} ", self.address, self.other_address, blocked)
		rows = frappe.get_all("Email Queue Recipient", fields=["name", "recipient"])
		new = sorted(row.recipient for row in rows if row.name not in before)
		self.assertEqual(new, sorted([self.address, self.other_address]))

		[email] = get_queued(self.address)
		link = f"/camp/join/{self.group.join_code}"
		self.assertEqual(email["subject"], "Hill Chapel: register for Junior Week")
		for text in (link, self.group.join_code):
			self.assertIn(text, email["html"])
			self.assertIn(text, email["text"])
		# Who invites them is a name that a user can change to anything.
		for text in ("Sam", "You lead this group"):
			self.assertNotIn(text, email["html"])

	def test_a_mistake_in_one_address_sends_nothing(self):
		with patch("campit.groups.frappe.enqueue") as enqueue:
			for emails in ([self.address, "ruth@example"], ["Ruth <ruth@example.com>"], [" "], []):
				with self.subTest(emails=emails), self.assertRaises(frappe.ValidationError):
					self.call(invite_families, self.group.name, emails)
			change_group(self.group, status="Closed")
			self.assertRaises(
				frappe.ValidationError, self.call, invite_families, self.group.name, [self.address]
			)
		enqueue.assert_not_called()

	def test_a_leader_invites_only_so_many_a_day(self):
		"""Over all calls of the day. One call too many does not use up the rest."""
		many = [f"family{number}@example.com" for number in range(INVITATIONS_A_DAY)]
		with patch("campit.groups.frappe.enqueue"):
			self.call(invite_families, self.group.name, many[:-1])
			self.assertRaises(frappe.ValidationError, self.call, invite_families, self.group.name, many[:2])
			self.call(invite_families, self.group.name, many[:1])
			self.assertRaises(frappe.ValidationError, self.call, invite_families, self.group.name, many[:1])

	def test_the_leader_gets_the_link_when_the_office_opens_the_group_or_names_them(self):
		joan = make_person("Joan", 40, primary_email=self.other_address).name
		for before, after, is_sent in (
			({"status": "Requested"}, {"status": "Open"}, True),
			({"status": "Requested"}, {"spots_held": 1}, False),
			({"leader": None}, {"leader": joan}, True),
			({}, {"spots_held": 1}, False),
			({}, {"status": "Closed"}, False),
		):
			group = make_group(self.week, **{"leader": self.person.name, **before})
			with self.subTest(before=before, after=after), patch("frappe.enqueue") as enqueue:
				change_group(group, **after)
				self.assertEqual(
					"campit.groups.send_join_link" in [call.args[0] for call in enqueue.mock_calls], is_sent
				)

	def test_the_leader_reads_how_to_go_on_and_the_office_keeps_a_copy(self):
		send_join_link(self.group.name)
		[email] = get_queued(get_address(self.leader))
		for text in ("You lead this group", "/camp/group", f"/camp/join/{self.group.join_code}"):
			self.assertIn(text, email["html"])
		[copy] = frappe.get_all(
			"Communication", {"recipients": get_address(self.leader)}, ["name", "email_template"]
		)
		self.assertEqual(copy.email_template, email_templates.JOIN_LINK)
		link = {"parent": copy.name, "link_doctype": "Cmp Group Reservation", "link_name": self.group.name}
		self.assertTrue(frappe.db.exists("Communication Link", link))

	def test_no_link_goes_out_for_a_group_that_closed_in_the_meantime(self):
		change_group(self.group, status="Closed")
		send_join_link(self.group.name, [self.address])
		send_join_link(self.group.name)
		self.assertEqual(get_queued(self.address) + get_queued(get_address(self.leader)), [])
