# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The visits to the health center, what stays open after the camp week, and joining and deleting with all of it."""

import frappe
from frappe import client
from frappe.model.document import Document

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_health.after_camp import count_still_open, get_still_open
from campit.cmp_health.as_needed import record_as_needed
from campit.cmp_health.counts import get_people_in_health_center
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_profile
from campit.cmp_health.doctype.cmp_health_visit.cmp_health_visit import CLOSED, OPEN
from campit.cmp_health.doctype.cmp_medication.cmp_medication import RETURNED
from campit.cmp_health.doses import get_last
from campit.cmp_health.med_pass import get_pass, record_dose
from campit.cmp_health.medicines import give_back
from campit.cmp_health.records import delete_health_records, join_profiles
from campit.cmp_health.test_medicines import HealthTestCase
from campit.cmp_health.visits import get_person, get_visits, save_visit
from campit.cmp_staff.duty import DIRECTOR, NURSE
from campit.tests.clock import at
from campit.tests.people import make_person, make_user

VISIT = "Cmp Health Visit"
NOT_OPEN = "This is not open to you right now. Please ask the camp office."


class VisitTestCase(HealthTestCase):
	def add(self, person: str | None = None, key: str | None = None, **values) -> Document:
		values = {"complaint": "Tired", **values}
		name = self.nurse_does(
			save_visit, None, person or self.person, values, key or frappe.generate_hash(length=20), None
		)
		return frappe.get_doc(VISIT, name)

	def change(self, visit: Document, modified: str | None = None, **values) -> str:
		return self.nurse_does(
			save_visit, visit.name, None, values, None, modified or str(visit.reload().modified)
		)


class TestVisits(VisitTestCase):
	def setUp(self):
		super().setUp()
		self.arrive()

	def test_it_is_open_until_it_has_an_outcome(self):
		visit = self.add(assessment="Fever", vitals="38.2")
		self.assertEqual(
			(visit.status, visit.seen_by, visit.event, visit.registration),
			(OPEN, self.nurse, self.week.name, self.anna.name),
		)
		self.assertEqual(get_people_in_health_center([self.week.name]), {self.person})
		self.change(visit, treatment="Rest")
		self.assertEqual((visit.reload().status, visit.assessment, visit.treatment), (OPEN, "Fever", "Rest"))
		self.change(visit, outcome="Returned to Activity")
		self.assertEqual(visit.reload().status, CLOSED)
		self.assertEqual(get_people_in_health_center([self.week.name]), set())

	def test_a_second_tap_makes_one_visit(self):
		visit = self.add(key=self.key)
		self.assertEqual(self.add(key=self.key).name, visit.name)
		self.assertEqual(frappe.db.count(VISIT, {"person": self.person}), 1)
		seen = str(visit.modified)
		for _tap in range(2):
			self.change(visit, seen, outcome="Other")

	def test_a_closed_visit_stays_as_it_is(self):
		visit = self.add(outcome="Other")
		self.refuse("This visit is closed", self.change, visit, treatment="Rest")
		with self.assertRaisesRegex(frappe.ValidationError, "This visit is closed"):
			self.nurse_does(client.set_value, VISIT, visit.name, "outcome", None)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc(VISIT, visit.name)
		self.nurse_does(visit.add_comment, "Comment", "Her mother called again")

	def test_another_nurse_changed_it_meanwhile(self):
		visit = self.add()
		seen = str(visit.modified)
		visit.update({"vitals": "38.2"}).save()
		self.refuse("look at it again", self.change, visit, seen, treatment="Rest")

	def test_who_leaves_camp_needs_a_word_about_the_parent(self):
		for outcome in ("Sent Home", "Sent to Doctor or Hospital"):
			self.refuse("what you told the parent", self.add, outcome=outcome, parent_contacted=1)
			visit = self.add(
				outcome=outcome, parent_contacted=1, parent_contact_notes="Her mother comes at six"
			)
			self.assertTrue(visit.parent_contacted_on)
		visit = self.add(outcome=outcome, parent_contacted=0, parent_contact_notes="Nobody answered")
		self.assertIsNone(visit.parent_contacted_on)

		counselor = make_registration(self.week, make_person("Omar", 30), selection="Counselor")
		self.assertEqual(self.add(counselor.attendee, outcome="Sent Home").status, CLOSED)

	def test_what_can_be_typed(self):
		for field in ("status", "event", "send_key", "incident"):
			self.refuse("load the page again", self.add, **{field: "x"})
		with at(self.moment("09:00")):
			self.refuse("in the future", self.add, visit_on=str(self.moment("09:30")))
			self.assertEqual(self.add(visit_on=str(self.moment("08:30"))).visit_on, self.moment("08:30"))
			# A phone that is a little fast.
			self.assertEqual(self.add(visit_on=str(self.moment("09:04"))).visit_on, self.moment("09:00"))
		self.assertRaises(frappe.MandatoryError, self.add, complaint=" ")
		self.refuse("load the page again", self.add, key="1")

	def test_the_office_page_keeps_the_same_rules(self):
		"""Written there from paper, on the day after."""
		visit = {
			"doctype": VISIT,
			"person": self.person,
			"complaint": "Tired",
			"status": CLOSED,
			"event": self.make_running_week("Canoe Trip", 6, 9).name,
		}
		with at(self.moment("10:00")):
			visit = self.nurse_does(client.insert, {**visit, "visit_on": str(self.moment("09:00"))})
		self.assertEqual(
			(visit.status, visit.event, visit.registration), (OPEN, self.week.name, self.anna.name)
		)
		with self.assertRaisesRegex(frappe.ValidationError, "belongs to one person"):
			self.nurse_does(client.set_value, VISIT, visit.name, "person", make_person("Omar", 9).name)

	def test_what_the_list_has(self):
		frappe.db.delete(VISIT)
		visit = self.add()
		order = {"doctype": "Cmp Standing Order", "medication_name": "Ibuprofen", "dose": "200 mg"}
		order = frappe.get_doc(order).insert()
		make_profile(self.person, otc_permission="Yes", food_allergies="Peanuts")
		give = {"standing_order": order.name, "health_visit": visit.name}
		self.nurse_does(record_as_needed, self.person, "Headache", self.key, **give)
		other = self.make_camper("Ben").attendee
		self.arrive(frappe.get_doc("Cmp Registration", {"attendee": other}))
		self.refuse("belongs to somebody else", record_as_needed, other, "Headache", self.key[::-1], **give)

		closed = self.add(other, outcome="Other")
		found = self.nurse_does(get_visits)
		[row] = found["open"]
		self.assertEqual((row["visit"], row["complaint"], row["is_here"]), (visit.name, "Tired", True))
		self.assertEqual([dose["medication_name"] for dose in row["doses"]], ["Ibuprofen"])
		self.assertEqual([row["visit"] for row in found["closed"]], [closed.name])
		self.assertEqual(found["people"][self.person]["food_allergies"], "Peanuts")
		self.assertEqual([row["person"] for row in found["campers"]], [self.person, other])
		with at(self.moment("00:00", 2)):
			self.assertEqual(self.nurse_does(get_visits)["closed"], [])

	def test_only_the_nurse(self):
		visit = self.add()
		methods = (
			(get_visits,),
			(get_person, self.person),
			(save_visit, None, self.person, {"complaint": "Tired"}, self.key, None),
			(save_visit, visit.name, None, {"outcome": "Other"}, None, str(visit.modified)),
			(get_still_open,),
		)
		for method, *args in methods:
			with self.subTest(method.__name__):
				self.assert_only(NURSE, method, *args)
				self.set_switch("enable_health_center", 0)
				self.assert_refused(self.nurse, NOT_OPEN, method, *args)
				self.set_switch("enable_health_center", 1)


class TestNextCampWeek(VisitTestCase):
	def stay(self) -> tuple[Document, Document]:
		anna = self.make_camper(week=self.make_running_week("Hiking Week", -6, 0))
		following = make_registration(
			self.make_running_week("Canoe Trip", 0, 5),
			frappe.get_doc("Cmp Person", anna.attendee),
			override_reason="Yes",
		)
		return anna, following

	def test_an_open_visit_goes_along(self):
		anna, following = self.stay()
		check_in = self.arrive(anna, days=-2)
		with at(self.moment("10:00")):
			visit, closed = self.add(anna.attendee), self.add(anna.attendee, outcome="Other")
		with at(self.moment("13:00")):
			self.release(check_in, "13:00")
			self.arrive(following, "13:00")
		self.assertEqual((visit.reload().registration, visit.event), (following.name, following.event))
		self.assertEqual(closed.reload().event, anna.event)
		self.assertEqual(get_people_in_health_center([following.event]), {anna.attendee})

	def test_one_that_nobody_closed_does_not(self):
		"""Or a missing child would seem to be with the nurse."""
		anna, following = self.stay()
		self.release(self.arrive(anna, days=-2), "09:00")
		with at(self.moment("08:00")):
			visit = self.add(anna.attendee)
		with at(self.moment("13:00")):
			self.arrive(following, "13:00")
		self.assertEqual(visit.reload().event, anna.event)


class TestAfterTheCampWeek(VisitTestCase):
	def test_medicines_go_home_and_visits_are_closed(self):
		check_in = self.arrive()
		copy, carried = self.make_copy(count=5), self.make_copy(self_carry=1)
		visit = self.add()
		self.assertEqual(self.call(self.nurse, count_still_open), 0, "The camp week goes on")
		with at(self.moment("09:00", 6)):
			self.assertEqual(self.call(self.nurse, count_still_open), 0, "She is still here")
			self.release(check_in, "10:00", 5)
			self.assertEqual(self.call(self.nurse, count_still_open), 2)
			self.assertEqual(self.call(self.users[DIRECTOR], count_still_open), 0)
			found = self.nurse_does(get_still_open)
			self.assertEqual(
				[
					(row["medication"], row["week"], row["count_per_dose"], row["count_left"])
					for row in found["medicines"]
				],
				[(copy.name, "Junior Week", 1, 5)],
			)
			self.assertEqual(
				[(row["visit"], row["name"]) for row in found["visits"]], [(visit.name, "Anna Testfamily")]
			)

			self.nurse_does(give_back, copy.name)
			self.refuse("The camp week is over", self.change, visit, treatment="Rest")
			self.change(visit, outcome="Other")
			for method, *args in (
				(get_visits,),
				(get_pass,),
				(save_visit, None, self.person, {}, self.key, None),
			):
				self.assert_refused(self.nurse, NOT_OPEN, method, *args)
			self.assertEqual(self.nurse_does(get_still_open), {"medicines": [], "visits": []})
		self.assertEqual(carried.reload().status, "Accepted")


class TestRecords(VisitTestCase):
	def setUp(self):
		super().setUp()
		self.check_in = self.arrive()
		self.copy = self.make_copy(at_breakfast=1)
		with at(self.moment("08:05")):
			self.nurse_does(record_dose, self.copy.name, self.day(0), "Breakfast")
		self.visit = self.add()
		self.profile = make_profile(self.person)

	def test_joining_moves_the_doses_and_the_visits_with_the_medicines(self):
		"""Both forms belong to somebody who has a place in this camp week."""
		ann = self.make_camper("Ann").attendee
		kept = make_profile(ann, takes_medications="No")
		self.release(self.check_in, "10:00")
		self.copy.save_by_code(status=RETURNED)
		self.nurse_does(join_profiles, kept.name, self.profile.name, self.profile.version)
		self.assertEqual({self.copy.reload().person, self.visit.reload().person}, {ann})
		self.assertEqual(self.copy.person_name, "Ann Testfamily")
		self.assertEqual([row.medication for row in get_last({"person": ann})], [self.copy.name])
		self.assertEqual(self.copy.dose, "1 tablet")

	def test_nothing_is_deleted_while_the_camper_is_here(self):
		with self.assertRaisesRegex(frappe.ValidationError, "This camper is at camp"):
			self.nurse_does(delete_health_records, self.person)
		self.release(self.check_in, "09:00")
		self.nurse_does(delete_health_records, self.person)
		for doctype in ("Cmp Medication", "Cmp Medication Dose", VISIT, "Cmp Health Profile"):
			with self.subTest(doctype):
				self.assertFalse(frappe.db.exists(doctype, {"person": self.person}))
				self.assertFalse(frappe.db.exists("Deleted Document", {"deleted_doctype": doctype}))
