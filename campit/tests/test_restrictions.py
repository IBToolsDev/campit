# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a pickup restriction changes for the restricted person: they neither see, change, register nor read about
the child, whichever way they ask, and nothing tells anyone that there is a restriction."""

import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_years, nowdate

from campit.accounts import answer_invitation, get_address, link_or_ask
from campit.cmp_camp.audiences import GROUP, get_subjects
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_camp.household import OTHER_ADULT, can_edit, get_editable_children
from campit.cmp_camp.pickup import report_refusal
from campit.cmp_camp.recipients import Subject, get_email_problems, get_reach, get_readers
from campit.cmp_camp.test_pickup import restrict
from campit.family import add_person, get_family, save_household, save_person
from campit.groups import get_groups
from campit.health_form import get_health_form, save_health_form
from campit.home import CANCEL_REASONS, cancel_registration, get_home, get_pass
from campit.office import register_camper
from campit.orders import place_order
from campit.photos import get_photo, remove_photo, save_photo
from campit.pickup_list import add_pickup
from campit.register import get_register
from campit.roles import grant_camp_access
from campit.tests.people import forget_people, make_household, make_person, make_user
from campit.tests.test_home import HomeTestCase
from campit.tests.test_orders import make_key

NOT_HERE = "We can't add this child here. Please call the camp."


class RestrictionTestCase(HomeTestCase):
	"""The Smiths: Anna and Dan with Ben and Lily. Dan, a guardian too, must not collect Ben."""

	def setUp(self):
		forget_people()
		super().setUp()
		frappe.db.delete("Notification Log")
		self.father = make_user("Camp Family")
		self.dan = make_person("Dan", 41, user=self.father, primary_email=get_address(self.father)).name
		self.lily = make_person("Lily", 7, gender="Female").name
		home = frappe.get_doc("Cmp Household", self.home)
		home.append("members", {"member": self.dan, "household_role": ADULT, "is_guardian": 1})
		home.append("members", {"member": self.lily, "household_role": CHILD})
		home.address_line1 = "12 Hidden Lane"
		home.save()
		self.manager = make_user("Camp Office")

	def make_later_week(self):
		dates = {"start_date": add_days(nowdate(), 60), "end_date": add_days(nowdate(), 65)}
		return make_open_session(title="Canoe Trip", **dates)

	def make_cart(self, session, *people: str) -> dict:
		line = {"session": session.name, "selection": "Camper"}
		return {"lines": [{"attendee": person, **line} for person in people]}

	def get_notices(self) -> list[str]:
		filters = {"document_type": "Cmp Pickup Restriction", "for_user": self.manager}
		return frappe.get_all("Notification Log", filters=filters, pluck="subject", order_by="creation")

	def assert_refused(self, user: str, method, *args, **kwargs) -> str:
		with self.assertRaises((frappe.PermissionError, frappe.ValidationError)) as refusal:
			self.call(user, method, *args, **kwargs)
		return str(refusal.exception)


class TestTheRestrictedGuardian(RestrictionTestCase):
	def test_before_the_restriction_both_parents_have_the_same_say(self):
		"""What the tests below take away was there."""
		self.assertTrue(can_edit(self.father, self.ben))
		self.assertEqual([card["attendee"] for card in self.get_cards(self.father)], [self.ben])
		self.assertTrue(self.call(self.father, get_family)["can_edit"])

	def test_the_child_is_nowhere_in_the_app(self):
		restrict(self.ben, self.dan, reason="The court said so")
		self.assertFalse(can_edit(self.father, self.ben))
		self.assertEqual(get_editable_children(self.father), [self.lily])
		for method in (get_family, get_home, get_register, link_or_ask):
			with self.subTest(method.__name__):
				answer = json.dumps(self.call(self.father, method), default=str)
				for text in (self.ben, "Ben", "restrict", "court", "Hidden Lane", "Pine Hollow"):
					self.assertNotIn(text, answer)
		self.assertIn("Ben", json.dumps(self.call(self.parent, get_family), default=str))
		self.assertEqual(len(self.get_cards(self.parent)), 1)

	def test_each_way_to_the_child_is_refused_as_for_a_stranger(self):
		restrict(self.ben, self.dan)
		calls = (
			(get_pass, self.registration.name),
			(cancel_registration, self.registration.name, CANCEL_REASONS[0]),
			(save_person, self.ben),
			(get_photo, self.ben),
			(save_photo, self.ben),
			(remove_photo, self.ben),
			(place_order, self.make_cart(self.session, self.ben), make_key()),
		)
		for method, *args in calls:
			with self.subTest(method.__name__):
				words = self.assert_refused(self.father, method, *args)
				self.assertEqual(words, self.assert_refused(self.neighbor, method, *args))
		self.assertEqual(self.get_status(self.registration), "Confirmed")

	def test_the_eighteenth_birthday_of_the_child_opens_nothing(self):
		"""From then on a guardian still sees the registrations of a child of the household, and may register them."""
		frappe.get_doc("Cmp Person", self.ben).update({"birth_date": add_years(nowdate(), -18)}).save()
		self.assertEqual(len(self.get_cards(self.father)), 1)
		restrict(self.ben, self.dan)
		self.assertEqual(self.get_cards(self.father), [])
		self.assertEqual(len(self.get_cards(self.parent)), 1)
		self.assertNotIn(self.ben, json.dumps(self.call(self.father, get_register), default=str))
		self.assert_refused(self.father, get_pass, self.registration.name)
		self.assert_refused(self.father, get_photo, self.ben)
		cart = self.make_cart(self.make_later_week(), self.ben)
		self.assert_refused(self.father, place_order, cart, make_key())

	def test_the_other_children_stay_his_but_not_the_household(self):
		restrict(self.ben, self.dan)
		self.call(self.father, save_person, self.lily, nickname="Lil")
		self.assertEqual(frappe.db.get_value("Cmp Person", self.lily, "nickname"), "Lil")

		family = self.call(self.father, get_family)
		self.assertFalse(family["can_edit"])
		self.assertEqual([child["name"] for child in family["children"]], [self.lily])
		self.assertEqual(
			{value for key, value in family["household"].items() if key != "family_name"}, {None}
		)
		[anna] = [adult for adult in family["adults"] if adult["name"] == self.anna]
		self.assertNotIn("primary_phone", anna)
		self.assertFalse(self.call(self.father, get_register)["can_add_child"])

		born = add_years(nowdate(), -5)
		new = {"first_name": "Tom", "last_name": "Smith", "gender": "Male", "birth_date": born}
		words = self.assert_refused(self.father, add_person, **new)
		self.assertEqual(words, self.assert_refused(self.lodger, add_person, **new))
		self.assert_refused(self.father, save_household, city="Elsewhere")

	def test_the_other_parent_loses_nothing(self):
		restrict(self.ben, self.dan)
		self.assertEqual(set(get_editable_children(self.parent)), {self.ben, self.lily})
		self.call(self.parent, save_household, city="Cedar Falls")
		self.call(self.parent, save_person, self.ben, nickname="Benny")

	def test_everything_comes_back_when_the_restriction_is_over(self):
		restriction = restrict(self.ben, self.dan)
		restriction.valid_until = add_days(nowdate(), -1)
		restriction.save()
		self.assertTrue(can_edit(self.father, self.ben))
		self.assertEqual(self.call(self.father, get_family)["household"]["address_line1"], "12 Hidden Lane")

	def test_an_order_that_he_sent_before_shows_the_child_no_more(self):
		key = make_key()
		cart = self.make_cart(self.make_later_week(), self.ben, self.lily)
		first = self.call(self.father, place_order, cart, key)
		self.assertEqual(len(first["registrations"]), 2)
		restrict(self.ben, self.dan)
		frappe.db.set_value("Cmp Registration", {"order_key": key}, "person", self.dan)
		again = self.call(self.father, place_order, cart, key)
		self.assertEqual([row["attendee"] for row in again["registrations"]], [self.lily])


class TestMessages(RestrictionTestCase):
	def get_readers_of(self, *subject, **options) -> list[str]:
		[readers] = get_readers([Subject(*subject)], **options).values()
		return readers

	def test_he_reads_nothing_about_the_child_or_the_household(self):
		self.assertEqual(self.get_readers_of(self.ben, self.home), [self.anna, self.dan])
		self.assertEqual(self.get_readers_of(None, self.home), [self.anna, self.dan])
		restrict(self.ben, self.dan)
		self.assertEqual(self.get_readers_of(self.ben, self.home), [self.anna])
		self.assertEqual(self.get_readers_of(None, self.home), [self.anna])
		self.assertEqual(self.get_readers_of(self.lily, self.home), [self.anna, self.dan])
		roles = [ADULT, OTHER_ADULT]
		self.assertEqual(self.get_readers_of(self.ben, self.home, roles=roles), [self.anna, self.paul])

	def test_the_other_household_reads_when_his_has_nobody_left(self):
		mother = make_user("Camp Family")
		eve = make_person("Eve", 39, user=mother).name
		make_household("Reed", {eve: ADULT, self.clara: CHILD})
		alone = make_household("Alone", {make_person("Hal", 40).name: ADULT, self.clara: CHILD}).name
		hal = frappe.get_doc("Cmp Household", alone).members[0].member
		clara = frappe.get_doc("Cmp Person", self.clara)
		registration = make_registration(self.make_later_week(), clara, household=alone, person=hal)
		self.assertEqual(self.get_readers_of(self.clara, alone), [hal])
		self.assertEqual(self.get_cards(mother), [])

		restrict(self.clara, hal)
		self.assertEqual(self.get_readers_of(self.clara, alone), [self.ruth, eve])
		self.assertEqual([card["registration"] for card in self.get_cards(mother)], [registration.name])

	def test_a_message_about_a_child_goes_to_each_household(self):
		eve = make_person("Eve", 39).name
		make_household("Reed", {eve: ADULT, self.ben: CHILD})
		self.assertEqual(self.get_readers_of(self.ben, None), [self.anna, self.dan, eve])
		restrict(self.ben, self.dan)
		self.assertEqual(self.get_readers_of(self.ben, None), [self.anna, eve])

	def test_an_address_that_he_shares_gets_nothing_about_the_child(self):
		shared = get_address(self.father)
		frappe.db.set_value("Cmp Person", self.anna, "primary_email", shared.upper())
		restrict(self.ben, self.dan)
		self.assert_shared(shared)

	def test_nor_when_the_office_typed_only_his_name(self):
		shared = get_address(self.father)
		frappe.db.set_value("Cmp Person", self.anna, "primary_email", shared)
		restrict(self.ben, restricted_name="Dan Testfamily")
		self.assert_shared(shared)

	def assert_shared(self, shared: str):
		for subject in (Subject(self.ben, self.home), Subject(None, self.home)):
			with self.subTest(subject):
				reach = get_reach([subject], "Email", "Camp Updates")
				self.assertEqual((reach.waiting, reach.left_out), ([], {"no address": [self.anna]}))
				[problem] = get_email_problems([subject])
				self.assertEqual(problem, "Anna Testfamily: no email address of their own")
		waiting = get_reach([Subject(self.lily, self.home)], "Email", "Camp Updates").waiting
		self.assertEqual([recipient.address.lower() for recipient in waiting], [shared.lower()])


class TestGroupLeader(RestrictionTestCase):
	def setUp(self):
		super().setUp()
		week = self.make_later_week()
		self.group = make_group(week, 10, leader=self.dan)
		for person in (self.ben, self.clara):
			self.register(person, week, group_reservation=self.group.name)

	def test_a_leader_who_must_not_collect_a_camper_finds_no_trace_of_them(self):
		[group] = self.call(self.father, get_groups)
		self.assertEqual((group["spots_used"], group["spots_free"], len(group["campers"])), (2, 8, 2))
		restrict(self.ben, self.dan)
		[group] = self.call(self.father, get_groups)
		self.assertEqual([camper["attendee_name"] for camper in group["campers"]], ["Clara Testfamily"])
		self.assertEqual((group["spots_used"], group["spots_free"]), (1, 9))

	def test_he_hears_nothing_about_the_group(self):
		self.assertIn(Subject(self.dan, None), get_subjects(GROUP, self.group.name))
		restrict(self.ben, self.dan)
		self.assertNotIn(Subject(self.dan, None), get_subjects(GROUP, self.group.name))
		self.assertEqual(len(get_subjects(GROUP, self.group.name)), 2)


class TestSecondRecord(RestrictionTestCase):
	"""A second record of the child would have no restriction."""

	def setUp(self):
		super().setUp()
		restrict(self.ben, self.dan, reason="The court said so")
		born = frappe.db.get_value("Cmp Person", self.ben, "birth_date")
		self.child = {
			"first_name": "Ben",
			"last_name": "Testfamily",
			"birth_date": str(born),
			"gender": "Male",
		}

	def test_nobody_adds_the_child_to_another_household(self):
		new_account = make_user("Camp Family")
		make_person("Daniel", 41, user=new_account)
		partner = make_user("Camp Family")
		make_household("Partner", {make_person("Pat", 40, user=partner).name: ADULT})
		before = frappe.db.count("Cmp Person")
		for user in (new_account, partner, self.neighbor):
			for change in ({}, {"first_name": " BEN "}, {"first_name": "Testfamily", "last_name": "Ben"}):
				with self.subTest(user, **change):
					self.assertEqual(self.assert_refused(user, add_person, **self.child | change), NOT_HERE)
		self.assertEqual(frappe.db.count("Cmp Person"), before)
		self.assertIn("tried to add <strong>Ben Testfamily</strong>", " ".join(self.get_notices()))
		self.assertNotIn("court", " ".join(self.get_notices()))

	def test_nobody_renames_another_child_into_them(self):
		for change in (
			{"first_name": "Ben", "birth_date": self.child["birth_date"]},
			{"nickname": "Ben", "birth_date": self.child["birth_date"]},
		):
			with self.subTest(change):
				self.assertEqual(
					self.assert_refused(self.neighbor, save_person, self.clara, **change), NOT_HERE
				)

	def test_the_household_of_the_child_changes_them_as_before(self):
		self.call(self.parent, save_person, self.ben, first_name="Benjamin")
		self.call(self.parent, save_person, self.ben, first_name="Ben")
		found = self.call(self.parent, add_person, **self.child)
		self.assertEqual(found["name"], self.ben)

	def test_someone_who_looks_like_the_child_is_added_and_the_managers_look(self):
		for number, change in enumerate(
			({"last_name": "Miller"}, {"first_name": "Tom"}, {"birth_date": add_years(nowdate(), -8)}), 1
		):
			with self.subTest(change):
				self.assertTrue(self.call(self.neighbor, add_person, **self.child | change)["name"])
				self.assertEqual(len(self.get_notices()), number)
		self.call(self.neighbor, add_person, **self.child | {"first_name": "Tom", "last_name": "Miller"})
		self.assertEqual(len(self.get_notices()), 3)

	def test_the_managers_hear_of_a_second_record_that_nobody_refused(self):
		"""The office adds one, or a family did it before the restriction. Nobody else finds it."""
		[restriction] = frappe.get_all("Cmp Pickup Restriction", {"child": self.ben}, pluck="name")
		office_adds = frappe.get_doc({"doctype": "Cmp Person", **self.child})
		self.call(self.manager, office_adds.insert)
		[notice] = self.get_notices()
		self.assertIn("in Campit twice", notice)
		self.assertIn(office_adds.name, notice)
		frappe.get_doc("Cmp Pickup Restriction", restriction).save()
		self.assertEqual(len(self.get_notices()), 1, "Once is enough")

		frappe.db.delete("Notification Log")
		renewed = frappe.get_doc("Cmp Pickup Restriction", restriction)
		renewed.update({"valid_until": "2020-01-01"}).save()
		self.assertEqual(self.get_notices(), [])
		renewed.update({"valid_until": None}).save()
		self.assertEqual(self.get_notices(), [notice])

	def test_a_change_in_the_office_can_make_a_second_record_too(self):
		born = self.child["birth_date"]
		for number, (values, change) in enumerate(
			(
				({"first_name": "Tom", "birth_date": born}, {"first_name": "Ben"}),
				({"first_name": "Tim", "birth_date": born}, {"nickname": "ben"}),
				({"first_name": "Ben", "birth_date": "2001-01-01"}, {"birth_date": born}),
			),
			1,
		):
			with self.subTest(change):
				person = make_person(**values)
				self.assertEqual(len(self.get_notices()), number - 1)
				person.update(change).save()
				self.assertEqual(len(self.get_notices()), number)

	def test_a_twin_and_a_namesake_are_other_children(self):
		make_person("Finn", birth_date=self.child["birth_date"])
		make_person("Ben", 12)
		make_person("Ben")
		self.assertEqual(self.get_notices(), [])

	def test_it_is_over_with_the_restriction(self):
		frappe.db.set_value("Cmp Pickup Restriction", {"child": self.ben}, "valid_until", "2020-01-01")
		self.assertTrue(self.call(self.neighbor, add_person, **self.child)["name"])
		self.assertEqual(self.get_notices(), [])


class TestWhoWorksInCampit(RestrictionTestCase):
	"""The Camp Managers read once that someone who must not collect a child has a role that shows them the campers."""

	WORKS = "<strong>{}</strong> must not collect <strong>Ben Testfamily</strong>, and works in Campit. Decide whether they should keep this access."

	def setUp(self):
		super().setUp()
		# Those of the other tests have the same name.
		frappe.db.set_value("User", {"full_name": "Omar Stone"}, "enabled", 0)
		self.login = self.make_login()

	def make_login(self, *profiles: str) -> str:
		"""A login of Omar Stone, who is nobody in Campit."""
		user = make_user(profiles[0] if profiles else "Camp Family")
		frappe.get_doc("User", user).update({"first_name": "Omar", "last_name": "Stone"}).save()
		return user

	def assert_notices(self, *names: str):
		self.assertEqual(self.get_notices(), [self.WORKS.format(name) for name in names])

	def test_when_the_role_is_given(self):
		restrict(self.ben, restricted_name="Omar Stone")
		for profile in ("Camp Counselor", "Camp Treasurer"):
			grant_camp_access(self.login, profile)
		self.assert_notices()
		for profile in ("Camp Gate Volunteer", "Camp Nurse", "Camp Office"):
			with self.subTest(profile):
				frappe.db.delete("Notification Log")
				grant_camp_access(self.login, profile)
				self.assert_notices("Omar Stone")
		frappe.db.delete("Notification Log")
		frappe.get_doc("User", self.login).save()
		self.assert_notices()

	def test_when_the_restriction_is_saved(self):
		for profile in ("Camp Gate Volunteer", "Camp Nurse", "Camp Office"):
			with self.subTest(profile):
				frappe.db.delete("Cmp Pickup Restriction")
				self.make_login(profile)
				frappe.db.delete("Notification Log")
				restriction = restrict(self.ben, restricted_name="omar stone")
				# Everyone reads the same words once, however many have this name.
				restriction.save()
				self.assert_notices("Omar Stone")

	def test_when_the_login_belongs_to_the_restricted_person(self):
		restrict(self.ben, self.dan, restricted_name="Somebody")
		grant_camp_access(self.login, "Camp Nurse")
		self.assert_notices()
		frappe.get_doc("Cmp Person", self.dan).update({"user": self.login}).save()
		self.assert_notices("Omar Stone")

	def test_an_account_that_is_off_waits_until_it_is_on(self):
		restrict(self.ben, restricted_name="Omar Stone")
		user = frappe.get_doc("User", self.login)
		user.enabled = 0
		user.save()
		grant_camp_access(self.login, "Camp Nurse")
		self.assert_notices()
		user.reload()
		user.enabled = 1
		user.save()
		self.assert_notices("Omar Stone")

	def test_nothing_about_a_restriction_that_is_over_or_means_a_namesake(self):
		person = make_person("Omar", 40, last_name="Stone", user=self.login).name
		restriction = restrict(self.ben, restricted_name="Omar Stone", valid_until=add_days(nowdate(), -1))
		grant_camp_access(self.login, "Camp Nurse")
		self.assert_notices()
		restriction.db_set({"valid_until": None, "namesake": person})
		grant_camp_access(self.login, "Camp Office")
		self.assert_notices()

	def test_who_gives_the_role_reads_it_only_as_a_camp_manager(self):
		restrict(self.ben, restricted_name="Omar Stone")
		system_manager = make_user("Camp Family")
		frappe.get_doc("User", system_manager).add_roles("System Manager")
		for user, reads in ((system_manager, False), (self.manager, True)):
			with self.subTest(reads=reads):
				login = self.make_login()
				frappe.clear_messages()
				self.call(user, grant_camp_access, login, "Camp Gate Volunteer")
				self.assertEqual("must not collect" in str(frappe.get_message_log()), reads)


class TestNoticesAndJobs(RestrictionTestCase):
	"""Every System Manager reads the arguments of a job, so a notice is written without one."""

	def setUp(self):
		super().setUp()
		self.restriction = restrict(self.ben, self.dan, restricted_name="Omar Testfamily").name
		frappe.db.delete("Notification Log")
		self.child = {
			"first_name": "Ben",
			"last_name": "Testfamily",
			"birth_date": str(frappe.db.get_value("Cmp Person", self.ben, "birth_date")),
			"gender": "Male",
		}

	def serve(self):
		week = self.make_later_week()
		week.append("selections", {"selection": "Cook", "is_staff": 1})
		week.save()
		self.register(self.ben, week)
		self.register(self.dan, week, selection="Cook")

	def bring_together(self):
		home = frappe.get_doc("Cmp Household", self.home)
		home.append("members", {"member": make_person("Omar", 45).name, "household_role": OTHER_ADULT})
		home.save()

	def rename(self):
		omar = make_person("Omar", 50)
		omar.first_name = "Peter"
		omar.save()

	def test_no_job_is_given_a_name(self):
		other = self.child | {"last_name": "Miller"}
		for words, call in {
			"to their household": lambda: self.call(self.neighbor, add_person, **other),
			"emergency contact": lambda: self.call(
				self.parent, save_health_form, self.ben, DAN_AS_CONTACT, None
			),
			"must not collect them. The camp": lambda: self.call(self.parent, add_pickup, "Dan Testfamily"),
			"who must not collect them.": lambda: self.call(self.parent, add_pickup, "Omari K. Testfamily"),
			"has the new name": self.rename,
			"is on the staff of": self.serve,
			"are in one household": self.bring_together,
			"in Campit twice": lambda: make_person("Ben", birth_date=self.child["birth_date"]),
			"works in Campit": lambda: grant_camp_access(self.father, "Camp Gate Volunteer"),
		}.items():
			with self.subTest(words), patch.object(frappe, "enqueue") as enqueue:
				frappe.db.delete("Notification Log")
				call()
				self.assertIn(words, " ".join(self.get_notices()))
				for job in enqueue.call_args_list:
					for name in ("Ben", "Dan", "Omar", "Peter", "Testfamily", "Canoe"):
						self.assertNotIn(name, str(job))

	def test_the_job_of_a_refusal_gets_the_restriction_alone(self):
		"""The refusal takes back what the request stores, so here a job writes the notice."""
		with patch.object(frappe, "enqueue") as enqueue:
			self.assert_refused(self.neighbor, add_person, **self.child)
		[job] = enqueue.call_args_list
		self.assertEqual(
			(job.args, job.kwargs), ((report_refusal,), {"restriction": self.restriction, "now": True})
		)


class TestInvitation(RestrictionTestCase):
	def test_an_invitation_into_the_household_of_the_child_waits_for_the_office(self):
		"""His partner adds him again, under the name that the restriction knows."""
		restrict(self.ben, restricted_name="Daniel Smith")
		user = make_user("Camp Family")
		new = self.call(
			self.parent,
			add_person,
			"Daniel",
			"Smith",
			household_role=ADULT,
			primary_email=get_address(user),
		)["name"]
		self.assertEqual(self.call(user, link_or_ask)["state"], "office")
		self.call(user, answer_invitation, new, True)
		self.assertIsNone(frappe.db.get_value("Cmp Person", new, "user"))


class TestOffice(RestrictionTestCase):
	def test_the_office_registers_the_child_for_the_other_guardian(self):
		frappe.db.set_value("Cmp Household", self.home, "primary_contact", self.dan)
		restrict(self.ben, self.dan)
		frappe.db.set_value("Cmp Registration", self.registration.name, "status", "Cancelled")
		name = self.call(
			self.manager, register_camper, self.session.name, self.ben, make_key(), selection="Camper"
		)
		self.assertEqual(frappe.db.get_value("Cmp Registration", name, "person"), self.anna)

	def test_a_registration_never_names_him_as_who_registered(self):
		restrict(self.ben, self.dan)
		self.registration.reload().person = self.dan
		self.registration.save()
		self.assertEqual(self.registration.person, self.anna)


CONTACT_NOTICE = "The health form names this person as an emergency contact. Ask the nurse to change it."
DAN_AS_CONTACT = {"emergency_contact_name": "Dan Testfamily", "emergency_contact_phone": "555-0172"}


class TestEmergencyContacts(RestrictionTestCase):
	"""The health form can name someone who must not collect the child. Only the nurse can open it."""

	def save_contacts(self, **contacts) -> None:
		"""Anna fills in the contacts of Ben in the camp app."""
		modified = self.call(self.parent, get_health_form, self.ben)["modified"]
		self.call(self.parent, save_health_form, self.ben, contacts, modified)

	def test_the_office_hears_of_it_when_the_family_saves_the_contacts(self):
		restrict(self.ben, self.dan, reason="The court said so")
		self.save_contacts(emergency_contact_name="Aunt Carol", emergency_contact_phone="555-0173")
		self.assertEqual(self.get_notices(), [])
		self.save_contacts(**DAN_AS_CONTACT)
		self.assertEqual(self.get_notices(), [CONTACT_NOTICE])
		# The family reads nothing about it.
		self.assertEqual(frappe.get_all("Notification Log", {"for_user": self.parent}), [])

	def test_the_second_contact_and_the_phone_alone_count_too(self):
		frappe.db.set_value("Cmp Person", self.dan, "primary_phone", "+1 555 234 0199")
		restrict(self.ben, self.dan)
		self.save_contacts(
			emergency_contact_name="Aunt Carol",
			emergency_contact_phone="555-0173",
			emergency_contact_2_name="Grandpa",
			emergency_contact_2_phone="(555) 234-0199",
		)
		self.assertEqual(self.get_notices(), [CONTACT_NOTICE])

	def test_the_office_hears_of_it_when_it_saves_the_restriction(self):
		self.save_contacts(**DAN_AS_CONTACT)
		self.assertEqual(self.get_notices(), [])
		with self.set_user(self.manager):
			restrict(self.ben, self.dan)
		self.assertIn(CONTACT_NOTICE, self.get_notices())

	def test_the_contacts_of_a_brother_or_sister_mean_nothing(self):
		restrict(self.ben, self.dan)
		modified = self.call(self.parent, get_health_form, self.lily)["modified"]
		self.call(self.parent, save_health_form, self.lily, DAN_AS_CONTACT, modified)
		self.assertEqual(self.get_notices(), [])
