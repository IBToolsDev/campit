# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Someone on the staff of a camp week must not collect a child who comes there: the Camp Managers hear of it whatever
came last, and nobody else finds a trace."""

import json

import frappe
from frappe.utils import add_days, nowdate

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.sending import send_order
from campit.cmp_camp.staff import RESTRICTION, UNDER_AGE, add_staff, get_staff_warnings
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.home import get_home, get_pass
from campit.office import register_camper
from campit.orders import place_order
from campit.tests.people import make_household, make_person
from campit.tests.test_orders import make_key
from campit.tests.test_restrictions import RestrictionTestCase
from campit.tests.test_sample_data import make_email_account

SELECTIONS = [
	{"selection": "Camper"},
	{"selection": "Commuter"},
	{"selection": "Counselor", "is_staff": 1},
	{"selection": "Cook", "is_staff": 1},
]
# No text for anyone else has one of these.
TRACES = ("restrict", "collect", "Ben", "court")


class MeetingTestCase(RestrictionTestCase):
	"""Omar, who has nothing to do with the Smiths, must not collect Ben."""

	def setUp(self):
		super().setUp()
		self.omar = make_person("Omar", 45, primary_email=make_address())
		self.week, self.other = self.make_week("Junior Week", 100), self.make_week("Teen Week", 120)

	def make_week(self, title: str, first: int):
		dates = {"start_date": add_days(nowdate(), first), "end_date": add_days(nowdate(), first + 5)}
		return make_open_session(title=title, selections=SELECTIONS, **dates)

	def add(self, person, *sessions, confirmed=(RESTRICTION,), selection: str = "Counselor") -> list:
		names = [session.name for session in sessions]
		names = self.call(self.manager, add_staff, person.name, names, selection, make_key(), list(confirmed))
		return [frappe.get_doc("Cmp Registration", name) for name in names]

	def take_notices(self) -> list[str]:
		"""The new notices of a Camp Manager."""
		notices = self.get_notices()
		frappe.db.delete("Notification Log")
		return notices

	def assert_told(self, title: str = "Junior Week", staff: str = "Omar"):
		self.assertEqual(
			self.take_notices(),
			[
				f"<strong>{staff} Testfamily</strong> is on the staff of <strong>{title}</strong> and must not"
				" collect <strong>Ben Testfamily</strong>, who comes there too."
			],
		)


class TestAddStaff(MeetingTestCase):
	def test_the_office_ticks_it_and_the_managers_hear_of_it_once(self):
		restrict(self.ben, self.omar.name, reason="The court said so")
		self.register(self.ben, self.week)
		self.register(self.ben, self.other)
		names = [self.week.name, self.other.name]
		found = self.call(self.manager, get_staff_warnings, self.omar.name, names, "Counselor")
		self.assertTrue(found["meets_restricted_child"])
		self.assertEqual(
			found["questions"],
			{
				RESTRICTION: "Omar Testfamily must not collect Ben Testfamily, and both would be in Junior Week"
				" and Teen Week. Take Omar anyway."
			},
		)
		for confirmed in ((), (UNDER_AGE,)):
			words = self.assert_refused(
				self.manager, add_staff, self.omar.name, names, "Counselor", make_key(), list(confirmed)
			)
			# The answer to a request can end in a log.
			for trace in TRACES:
				self.assertNotIn(trace, words)
		self.assertEqual(self.take_notices(), [])

		self.add(self.omar, self.week, self.other)
		self.assert_told("Junior Week and Teen Week")
		again = self.call(self.manager, get_staff_warnings, self.omar.name, names, "Counselor")
		self.assertEqual(again["questions"], found["questions"])

	def test_every_registration_of_the_child_counts_but_a_cancelled_one(self):
		restrict(self.ben, self.omar.name)
		registration = self.register(self.ben, self.week)
		for status, is_asked in (
			("Confirmed", True),
			("Pending", True),
			("Waitlisted", True),
			("Cancelled", False),
		):
			with self.subTest(status):
				registration.db_set("status", status)
				found = self.call(
					self.manager, get_staff_warnings, self.omar.name, [self.week.name], "Counselor"
				)
				self.assertEqual(found["meets_restricted_child"], is_asked)

	def test_nobody_is_asked_about_another_child_week_or_person(self):
		restrict(self.ben, self.omar.name)
		self.register(self.ben, self.week)
		self.register(self.lily, self.other)
		stranger = make_person("Micah", 30)
		for person, week in ((self.omar, self.other), (stranger, self.week)):
			self.add(person, week, confirmed=())
		self.assertEqual(self.take_notices(), [])

	def test_a_typed_name_means_him_too_until_the_restriction_is_over(self):
		restriction = restrict(self.ben, restricted_name="omar testfamily")
		self.register(self.ben, self.week)
		names = [self.week.name]
		args = (self.omar.name, names, "Counselor")
		self.assertTrue(self.call(self.manager, get_staff_warnings, *args)["meets_restricted_child"])
		restriction.db_set("valid_until", add_days(nowdate(), -1))
		self.assertFalse(self.call(self.manager, get_staff_warnings, *args)["meets_restricted_child"])

	def test_a_name_that_is_only_much_alike_stops_nobody(self):
		"""The Camp Managers look at it, as for a name on a pickup list."""
		restriction = restrict(self.ben, restricted_name="Mr. Omar T. Testfamily")
		self.register(self.ben, self.week)
		found = self.call(self.manager, get_staff_warnings, self.omar.name, [self.week.name], "Counselor")
		self.assertEqual((found["meets_restricted_child"], found["questions"]), (False, {}))
		self.add(self.omar, self.week, confirmed=())
		words = (
			"<strong>Omar Testfamily</strong> is on the staff of <strong>Junior Week</strong>, and"
			" <strong>Ben Testfamily</strong> comes there too. Look whether this is"
			" <strong>Mr. Omar T. Testfamily</strong>, who must not collect them."
		)
		self.assertEqual(self.take_notices(), [words])
		# Whatever comes last.
		restriction.save()
		self.assertEqual(self.take_notices(), [words])

		# The office looked, and he is somebody else.
		restriction.reload().namesake = self.omar.name
		restriction.save()
		self.assertEqual(self.take_notices(), [])

	def test_a_child_whose_name_is_much_like_it_is_nobody_else(self):
		"""A junior counselor has the name of the father who must not collect him."""
		joel = make_person("Joel", 16)
		make_household("Reed", {make_person("Lea", 40).name: ADULT, joel.name: CHILD})
		restrict(joel.name, restricted_name="Joel Testfamily Sr.")
		self.add(joel, self.week, confirmed=(UNDER_AGE,))
		self.assertEqual(self.take_notices(), [])

	def test_a_junior_counselor_can_be_the_child(self):
		"""Someone who must not collect the junior counselor serves there already."""
		joel = make_person("Joel", 16)
		make_household("Reed", {make_person("Lea", 40).name: ADULT, joel.name: CHILD})
		restrict(joel.name, self.omar.name)
		self.add(self.omar, self.week, confirmed=())
		self.assertEqual(self.take_notices(), [])
		found = self.call(self.manager, get_staff_warnings, joel.name, [self.week.name], "Counselor")
		self.assertEqual(set(found["questions"]), {UNDER_AGE, RESTRICTION})
		self.add(joel, self.week, confirmed=(UNDER_AGE, RESTRICTION))
		[notice] = self.take_notices()
		self.assertIn("Omar Testfamily", notice)
		self.assertIn("Joel Testfamily", notice)


class TestWhateverComesLast(MeetingTestCase):
	def setUp(self):
		super().setUp()
		restrict(self.ben, self.omar.name)

	def test_the_child_is_registered(self):
		self.add(self.omar, self.week, confirmed=())
		key = make_key()
		self.call(self.manager, register_camper, self.week.name, self.ben, key, selection="Camper")
		self.assert_told()

	def test_the_child_moves_comes_back_or_gets_another_selection(self):
		self.add(self.omar, self.week, confirmed=())
		camper = self.register(self.ben, self.other)
		self.assertEqual(self.take_notices(), [])
		camper.move(self.week.name)
		self.assert_told()
		camper.cancel("Sick")
		self.assertEqual(self.take_notices(), [])
		camper.reinstate()
		self.assert_told()
		camper.reload().selection = "Commuter"
		camper.save()
		self.assert_told()
		camper.reload().notes = "Called on Monday"
		camper.save()
		self.assertEqual(self.take_notices(), [])

	def test_the_staff_member_moves_comes_back_or_gets_another_position(self):
		self.register(self.ben, self.week)
		[place] = self.add(self.omar, self.other, confirmed=())
		self.assertEqual(self.take_notices(), [])
		place.move(self.week.name)
		self.assert_told()
		place.cancel("Sick")
		self.assertEqual(self.take_notices(), [])
		place.reinstate()
		self.assert_told()
		place.reload().selection = "Cook"
		place.save()
		self.assert_told()

	def test_a_refused_order_tells_nothing(self):
		self.add(self.omar, self.week, confirmed=())
		full = self.make_week("Full Week", 140)
		full.update({"capacity": 1, "selections": [{"selection": "Camper"}]}).save()
		cart = self.make_cart(self.week, self.ben)
		cart["lines"].append({**cart["lines"][0], "session": "CSES-NONE"})
		self.assert_refused(self.parent, place_order, cart, make_key())
		self.assertEqual(self.take_notices(), [])


class TestANewRestriction(MeetingTestCase):
	def test_most_are_written_after_the_staff_is_placed(self):
		self.register(self.ben, self.week)
		self.register(self.ben, self.other)
		[place, _other] = self.add(self.omar, self.week, self.other, confirmed=())
		self.assertEqual(self.take_notices(), [])
		before = place.reload().as_dict()
		restriction = restrict(self.ben, self.omar.name)
		self.assert_told("Junior Week and Teen Week")
		self.assertEqual(place.reload().as_dict(), before)

		# A second save of the same tells it again only when the managers have deleted the notice.
		restriction.save()
		restriction.save()
		self.assertEqual(len(self.take_notices()), 1)

	def test_a_camp_week_that_is_over_is_not_named(self):
		self.register(self.ben, self.week)
		self.add(self.omar, self.week, confirmed=())
		dates = {"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -4)}
		frappe.db.set_value("Cmp Session", self.week.name, dates)
		restrict(self.ben, self.omar.name)
		self.assertEqual(self.take_notices(), [])


class TestNoTrace(MeetingTestCase):
	def test_nothing_that_anyone_else_reads_tells_about_it(self):
		make_email_account()
		restrict(self.ben, self.omar.name, reason="The court said so")
		omar = self.lodger
		frappe.db.set_value("Cmp Person", {"user": omar}, "user", None)
		self.omar.user = omar
		self.omar.save()

		# A family registers the child after the staff was placed, and reads the same as every family.
		[place] = self.add(self.omar, self.week, confirmed=())
		frappe.clear_messages()
		order = self.call(self.parent, place_order, self.make_cart(self.week, self.ben), make_key())
		self.assert_told()
		self.assertEqual(frappe.local.message_log, [])
		for trace in ("restrict", "collect", "Omar", "staff"):
			self.assertNotIn(trace, json.dumps(order))

		# What the staff member reads, in the app and in the email.
		answers = [
			self.call(omar, get_home),
			# The picture of the code can hold any three letters.
			{**self.call(omar, get_pass, place.name), "qr_code": None},
		]
		send_order(place.order_key)
		answers += get_queued(self.omar.primary_email)
		self.assertEqual(len(answers), 3)

		# What everyone with a right to the registration reads: its fields, its history and its comments.
		about = {"ref_doctype": "Cmp Registration", "docname": place.name}
		# The history of a deleted registration stays, and its number can come again.
		frappe.db.delete("Version", about)
		place.reload().selection = "Cook"
		place.save(ignore_version=False)
		versions = frappe.get_all("Version", filters=about, pluck="data")
		self.assertEqual(len(versions), 1)
		about = {"reference_doctype": "Cmp Registration", "reference_name": place.name}
		answers += [versions, place.as_dict(), frappe.get_all("Comment", filters=about, fields=["content"])]
		for answer in answers:
			text = json.dumps(answer, default=str)
			for trace in TRACES:
				with self.subTest(trace):
					self.assertNotIn(trace, text)
