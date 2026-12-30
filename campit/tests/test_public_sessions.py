# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/sessions and its pages: what a guest sees of the camp weeks, and what stays hidden."""

from unittest.mock import patch

import frappe
from frappe import client
from frappe.utils import add_days, nowdate
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from campit import public_sessions
from campit.cmp_camp.cabins import get_schedule
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.doctype.cmp_session.test_cmp_session import CAN_SEND, make_session
from campit.home import get_home
from campit.register import get_register
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_public_pages import PageTestCase

SPOTS = "campit.public_sessions.get_spots"
# The smallest picture there is: one dot of a GIF.
DOT = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x00\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"


def make_week(**values):
	return make_session(**{"publish": 1, "capacity": 40, **values}).insert()


def make_file(content: bytes = DOT, **values):
	name = f"{frappe.generate_hash(length=8)}.gif"
	file = {"doctype": "File", "file_name": name, "content": content, "is_private": 1, **values}
	return frappe.get_doc(file).insert()


def have_spots(**spot):
	"""Every camp week has this much room."""
	spot = {"left": None, "is_full": False, "is_few": False, **spot}
	spot = {"selections": {}, "genders": {}, "items": {}, **spot}
	return patch(SPOTS, lambda names, group=None: {name: frappe._dict(spot) for name in names})


class TestSessionPages(PageTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(patch(CAN_SEND, return_value=True))

	def open_week(self, session) -> str:
		status, html = self.open_as_guest(f"camp/sessions/{session.name}")
		self.assertEqual(status, 200)
		return html

	def test_a_guest_sees_only_published_weeks_that_are_not_over(self):
		shown = make_week()
		draft = make_week(publish=0)
		past = make_week()
		past.db_set({"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -2)})

		status, html = self.open_as_guest("camp/sessions")

		self.assertEqual(status, 200)
		self.assertIn(shown.title, html)
		for hidden in (draft, past):
			self.assertNotIn(hidden.title, html)

	def test_an_address_of_a_hidden_week_is_the_friendly_page(self):
		draft = make_week(publish=0)
		past = make_week()
		past.db_set({"start_date": add_days(nowdate(), -9), "end_date": add_days(nowdate(), -2)})

		for name in (draft.name, past.name, "CSES-9999"):
			with self.subTest(name=name):
				status, html = self.open_as_guest(f"camp/sessions/{name}")
				self.assertEqual(status, 404)
				self.assertIn("This page is not here", html)
				self.assertNotIn(draft.title, html)

	def test_a_guest_registers_after_the_sign_in(self):
		session = make_week()
		register = f"/camp/register?session={session.name}"

		self.assertIn(
			f'href="/camp/sign-in?redirect-to=/camp/register%3Fsession%3D{session.name}"',
			self.open_week(session),
		)
		with self.set_user("Administrator"):
			self.assertEqual(public_sessions.get_page(session.name)["register"], register)

	def test_the_page_shows_who_can_come_and_what_is_extra_and_no_staff(self):
		session = make_week(
			min_grade="Grade 3",
			max_grade="Grade 5",
			min_age=8,
			description="Swim <b>daily</b>",
			selections=[
				{"selection": "Camper", "description": "Sleeps in a cabin"},
				{"selection": "Secret Counselor", "is_staff": 1},
			],
			items=[{"item": "Camp Shirt"}],
		)

		html = self.open_week(session)

		for text in ("Grade 3 to Grade 5", "Ages 8 and up", "Sleeps in a cabin", "Camp Shirt"):
			self.assertIn(text, html)
		self.assertIn("Swim &lt; b&gt;daily&lt; /b&gt;", html)
		self.assertNotIn("Secret Counselor", html)

	def test_no_guest_and_no_family_reads_the_schedule(self):
		"""Which children are where at which time is for the staff of the camp week alone."""
		line = {"start": f"{add_days(nowdate(), 30)} 10:00:00", "audience": "Everyone"}
		session = make_week(schedule=[{**line, "description": "Secret Canoeing"}])
		self.assertNotIn("Secret Canoeing", self.open_week(session))
		self.assertNotIn("Secret Canoeing", self.open_as_guest("camp/sessions")[1])

		parent = make_user("Camp Family")
		make_household("Testfamily", {make_person("Ruth", 40, user=parent).name: "Adult"})
		with self.set_user(parent):
			register = get_register()
			self.assertIn(session.name, frappe.as_json(register))
			self.assertNotIn("Secret Canoeing", frappe.as_json([register, get_home()]))
		for user in ("Guest", parent):
			with self.subTest(user=user), self.set_user(user):
				for ask in (
					lambda: client.get("Cmp Session", session.name),
					lambda: client.get_list("Cmp Session", fields=["schedule.description"]),
					lambda: client.get_list("Cmp Session Schedule", parent="Cmp Session"),
					lambda: get_schedule(session.name, line["start"][:10]),
				):
					self.assertRaises(frappe.PermissionError, ask)

	def test_the_title_and_text_for_a_shared_link_are_escaped(self):
		session = make_week(title='Week "Fun" & Games', description="Bring a towel")

		html = self.open_week(session)

		self.assertIn('property="og:title" content="Week &#34;Fun&#34; &amp; Games"', html)
		self.assertIn("Bring a towel", html.split('property="og:description"')[1].split(">")[0])
		self.assertNotIn("noindex", html)

	def test_the_number_of_places_shows_only_when_few_are_left(self):
		session = make_week(selections=[{"selection": "Camper"}])
		for spot, shown, hidden in (
			({"left": 2, "is_few": True}, "Places left: 2", "Full: join"),
			({"left": 0, "is_full": True}, "Full: join the waitlist", "Places left"),
			({"left": 314159}, "Register", "314159"),
		):
			with self.subTest(spot=spot), have_spots(**spot):
				html = self.open_week(session)
				self.assertIn(shown, html)
				self.assertNotIn(hidden, html)

		# The list says that few are left, without the number.
		with have_spots(left=2, is_few=True):
			html = self.open_as_guest("camp/sessions")[1]
		self.assertIn("Few left", html)
		self.assertNotIn("Places left", html)

	def test_a_selection_or_a_gender_with_less_room_than_the_week_says_so(self):
		session = make_week(selections=[{"selection": "Camper"}])
		few, full = {"left": 3, "is_full": False}, {"left": 0, "is_full": True}
		with have_spots(left=20, selections={"Camper": few}, genders={"Female": full, "Male": few}):
			html = self.open_week(session)

		self.assertIn("Girls and women: Full: join the waitlist", html)
		self.assertIn("Boys and men: Places left: 3", html)
		self.assertEqual(html.count("Places left: 3"), 2)

	def test_a_week_with_every_place_taken_takes_the_waitlist(self):
		session = make_week(capacity=1, session_type="Retreat", selections=[{"selection": "Camper"}])
		make_registration(session, make_person("Anna", 10))

		html = self.open_week(session)

		self.assertIn("Full: join the waitlist", html)
		self.assertIn("/camp/sign-in?redirect-to=", html)

	def test_a_week_that_takes_no_registration_now_says_why_and_has_no_button(self):
		tomorrow, yesterday = add_days(nowdate(), 1), add_days(nowdate(), -1)
		for values, words in (
			({"sign_ups_open_on": f"{tomorrow} 09:00:00"}, "Opens on"),
			({"sign_ups_close_on": f"{yesterday} 09:00:00"}, "Registration is closed"),
			({"allow_sign_ups": 0}, "Call the camp to register"),
		):
			session = make_week(**values)
			with self.subTest(words=words):
				html = self.open_week(session)
				self.assertIn(words, html)
				self.assertNotIn("/camp/register", html)
				if words == "Opens on":
					self.assertRegex(html, r"Opens on [^<]+ at 0?9:00")

	def test_a_long_list_has_a_title_for_each_month(self):
		def titles():
			return [month for month, _sessions in public_sessions.get_list()]

		week = make_week()
		with patch.object(public_sessions, "get_public_sessions") as get_sessions:
			rows = [frappe._dict(week.as_dict())] * (public_sessions.MONTHS_FROM - 1)
			get_sessions.return_value = rows
			self.assertEqual(titles(), [None])
			get_sessions.return_value = [*rows, rows[0]]
			self.assertEqual(titles(), [frappe.utils.format_date(week.start_date, "MMMM yyyy")])

	def test_the_link_to_give_shows_when_the_camp_set_one(self):
		with self.change_settings("Cmp Settings", give_url="https://give.example.com/camp"):
			self.assertIn('href="https://give.example.com/camp"', self.open_as_guest("camp/sessions")[1])
		with self.change_settings("Cmp Settings", give_url=None):
			self.assertNotIn("Help another camper", self.open_as_guest("camp/sessions")[1])


class TestSessionPicture(PageTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.enterClassContext(patch(CAN_SEND, return_value=True))

	def get_picture(self, name: str):
		frappe.local.request = Request(EnvironBuilder().get_environ())
		with self.set_user("Guest"):
			return public_sessions.get_picture(name)

	def make_week_with_picture(self, **values):
		week = make_week(**values)
		file = make_file(attached_to_doctype="Cmp Session", attached_to_name=week.name)
		week.db_set("image", file.file_url)
		return week

	def test_a_guest_gets_the_private_picture_of_a_published_week(self):
		week = self.make_week_with_picture()

		self.assertIn("get_picture", public_sessions.get_page(week.name)["picture"])
		response = self.get_picture(week.name)
		response.direct_passthrough = False
		self.assertEqual(response.get_data(), DOT)

	def test_no_other_private_file_is_given_out(self):
		draft = self.make_week_with_picture(publish=0)
		borrowed = make_week()
		# A file of another record, typed into the Picture field.
		borrowed.db_set("image", make_file(DOT + b"x").file_url)

		for name in (draft.name, borrowed.name, "CSES-9999", ""):
			with self.subTest(name=name):
				self.assertRaises(frappe.DoesNotExistError, self.get_picture, name)

	def test_a_drawing_that_can_run_code_is_not_shown(self):
		week = make_week()
		week.db_set("image", "/files/camp.svg")

		self.assertIsNone(public_sessions.get_page(week.name)["picture"])
