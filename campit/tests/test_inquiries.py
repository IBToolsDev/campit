# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A guest asks for places for a group at /camp/inquire, and the office makes a reservation of it."""

from unittest.mock import patch

import frappe
from frappe.utils import set_request

from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_open_session
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.inquiries import INQUIRIES_FROM_ONE_PLACE, get_form, send_inquiry, send_reply
from campit.public_pages import CALLS_FOR_ONE_EMAIL
from campit.tests.people import make_person, make_user
from campit.tests.test_public_pages import PageTestCase
from campit.tests.test_sample_data import make_email_account


class InquiryTestCase(PageTestCase):
	def setUp(self):
		super().setUp()
		make_email_account()
		# The forms of this site, which the test finds in use.
		for name in frappe.get_all("Cmp Question Set", filters={"kind": "Inquiry"}, pluck="name"):
			frappe.db.set_value("Cmp Question Set", name, "kind", "Form")
		self.enqueue = self.enterContext(patch("campit.inquiries.frappe.enqueue"))
		# The notice to the office has its own test, and it is queued too.
		self.enterContext(patch("campit.inquiries.tell_of_new_inquiry"))
		self.email = make_address()
		self.church = f"{frappe.generate_hash(length=6)} Chapel"
		self.arrive_from_another_place()

	def arrive_from_another_place(self):
		set_request(path="/", method="POST")
		frappe.local.request_ip = frappe.generate_hash(length=10)

	def send(self, email: str | None = None, session: str | None = None, **answers) -> str:
		"""An inquiry of a guest. Returns the response."""
		answers = {"organization": self.church, "phone": "+1 555 010 0123", "group_size": "30", **answers}
		with self.set_user("Guest"):
			send_inquiry("Sam Hill", email or self.email, answers, session)
		return frappe.get_last_doc("Cmp Form Response")

	def count_responses(self) -> int:
		return frappe.db.count("Cmp Form Response", {"email": self.email})

	def make_week(self):
		return make_open_session(title="Junior Week")


class TestInquiry(InquiryTestCase):
	def test_an_inquiry_makes_one_response_and_one_reply_a_day(self):
		"""The second one of the day is kept too, and gets no reply."""
		week = self.make_week()
		response = self.send(session=week.name, notes="We have a bus.")
		self.assertEqual(
			(response.full_name, response.email, response.event, response.status),
			("Sam Hill", self.email, week.name, "New"),
		)
		answers = {row.label: row.answer for row in response.answers}
		self.assertEqual(answers["Church or group"], self.church)
		self.assertEqual(answers["What else should we know?"], "We have a bus.")

		self.send(self.email.upper())
		self.assertEqual(self.count_responses(), 2)
		self.enqueue.assert_called_once()

	def test_the_reply_repeats_nothing_that_the_guest_typed(self):
		response = self.send(notes="Win a prize at evil.example")
		_method, options = self.enqueue.call_args
		self.assertTrue(options.pop("enqueue_after_commit"))
		send_reply(**options)
		[email] = get_queued(self.email)
		for typed in ("Sam", "Hill", self.church, "evil.example", response.name):
			for part in ("subject", "html", "text"):
				self.assertNotIn(typed, email[part])
		self.assertIn("We got your request", email["subject"])

	def test_too_many_from_one_place_or_for_one_address_are_refused(self):
		for number in range(CALLS_FOR_ONE_EMAIL + 1):
			self.arrive_from_another_place()
			if number < CALLS_FOR_ONE_EMAIL:
				self.send()
			else:
				self.assertRaises(frappe.RateLimitExceededError, self.send)
		self.assertEqual(self.count_responses(), CALLS_FOR_ONE_EMAIL)

		self.arrive_from_another_place()
		for _number in range(INQUIRIES_FROM_ONE_PLACE):
			self.send(make_address())
		self.assertRaises(frappe.RateLimitExceededError, self.send, make_address())

	def test_an_inquiry_that_cannot_be_right_is_refused(self):
		hidden = make_open_session(title="Staff Week")
		hidden.db_set("publish", 0)
		for case in (
			{"organization": ""},
			{"group_size": "many"},
			{"phone": "call me"},
			{"is_admin": "1"},
			{"notes": "x" * 20_000},
			{"session": hidden.name},
			{"session": "CSES-9999"},
			{"email": "sam@example"},
		):
			with self.subTest(case=str(case)[:40]):
				self.arrive_from_another_place()
				self.assertRaises(frappe.ValidationError, self.send, **{"email": make_address(), **case})
		self.enqueue.assert_not_called()


class TestInquiryPage(InquiryTestCase):
	def test_the_page_asks_the_questions_and_offers_the_camp_weeks_that_guests_see(self):
		week, hidden = self.make_week(), make_open_session(title="Staff Week")
		hidden.db_set("publish", 0)
		status, html = self.open_as_guest("camp/inquire", f"session={week.name}")
		self.assertEqual(status, 200)
		self.assertIn("How many campers, about?", html)
		self.assertRegex(html, f'value="{week.name}" selected')
		self.assertNotIn(hidden.name, html)
		self.assertFalse(frappe.db.exists("Cmp Question Set", {"kind": "Inquiry"}))

	def test_the_camp_asks_its_own_questions_or_takes_no_inquiries(self):
		question = {"label": "Is <b>Anna</b> your pastor?", "question_type": "Check"}
		form = {"doctype": "Cmp Question Set", "title": "Our Groups", "kind": "Inquiry"}
		form = frappe.get_doc({**form, "questions": [question]}).insert()
		self.assertIn("Is &lt; b&gt;Anna&lt; /b&gt; your pastor?", self.open_as_guest("camp/inquire")[1])
		week = self.make_week()
		self.assertIn(
			f"/camp/inquire?session={week.name}", self.open_as_guest(f"camp/sessions/{week.name}")[1]
		)

		form.is_active = 0
		form.save()
		self.assertEqual(self.open_as_guest("camp/inquire")[0], 404)
		for path in ("camp/sessions", f"camp/sessions/{week.name}"):
			self.assertNotIn("/camp/inquire", self.open_as_guest(path)[1])
		self.assertRaises(frappe.ValidationError, self.send)

	def test_a_guest_can_add_no_file(self):
		form = get_form()
		form.append("questions", {"label": "Your list", "question_type": "Attach"})
		self.assertRaises(frappe.ValidationError, form.insert)


class TestMakeReservation(InquiryTestCase):
	def test_the_office_makes_a_reservation_of_it(self):
		week = self.make_week()
		response = self.send(session=week.name)
		with self.set_user(make_user("Camp Office")):
			response = frappe.get_doc("Cmp Form Response", response.name)
			name = response.make_reservation(week.name, 30)
			# A second tap.
			self.assertEqual(response.make_reservation(week.name, 5), name)

		group = frappe.get_doc("Cmp Group Reservation", name)
		self.assertEqual((group.event, group.spots_held, group.status), (week.name, 30, "Requested"))
		self.assertEqual((response.group_reservation, response.status), (name, "Processed"))
		church = frappe.get_doc("Cmp Organization", group.organization)
		self.assertEqual(
			(church.organization_name, church.email, church.primary_contact),
			(self.church, self.email, group.leader),
		)
		leader = frappe.db.get_value("Cmp Person", group.leader, ["full_name", "primary_email"])
		self.assertEqual(leader, ("Sam Hill", self.email))

	def test_a_church_and_a_leader_whom_the_camp_knows_are_not_made_again(self):
		values = {"doctype": "Cmp Organization", "organization_name": self.church}
		church = frappe.get_doc(values).insert()
		make_person("Ruth", 40, primary_email=self.email)
		sam = make_person("Sam", 41, last_name="Hill", primary_email=self.email)
		make_person("Ben", 10, primary_email=self.email)
		response = self.send(organization=self.church.upper())
		name = response.make_reservation(self.make_week().name, 30)
		group = frappe.db.get_value("Cmp Group Reservation", name, ["organization", "leader"])
		self.assertEqual(group, (church.name, sam.name))

	def test_only_the_office_can(self):
		response, week = self.send(), self.make_week()
		for profile in ("Camp Family", "Camp Nurse"):
			with self.subTest(profile=profile), self.set_user(make_user(profile)):
				self.assertRaises(frappe.PermissionError, response.make_reservation, week.name, 30)
		self.assertFalse(frappe.db.exists("Cmp Organization", {"organization_name": self.church}))
