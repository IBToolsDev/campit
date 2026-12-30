# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The thank-you after the season: one draft for each season, for those who were at camp in it on whatever day it goes
out."""

from functools import partial

import frappe
from frappe.utils import format_date, get_url, strip_html

from campit.cmp_camp.consent import record
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	CAMP_APP,
	EMAIL,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import CAMP_UPDATES
from campit.cmp_camp.doctype.cmp_message.cmp_message import get_summary
from campit.cmp_camp.doctype.cmp_message.test_cmp_message import DeliveryTestCase
from campit.cmp_camp.email_templates import SEASON_THANK_YOU, insert_starter_templates
from campit.cmp_camp.season_close import write_thank_you
from campit.cmp_camp.test_seasons import SeasonTestCase
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.roles import APP_ROLES, DESK_ROLES
from campit.tests.clock import at
from campit.tests.people import make_person, make_user
from campit.tests.test_order_races import RaceTestCase, run_at_once

AFTER_CAMP = "2027-08-10 12:00:00"
SEASON = "2026-09-01"


class ThankYouTestCase(SeasonTestCase, DeliveryTestCase):
	"""August 2027, after Junior Week, for the Camp Manager `office`. The season of 2028 starts in September."""

	def setUp(self):
		self.enterContext(at(AFTER_CAMP))
		super().setUp()
		self.office = make_user("Camp Office")
		self.junior = self.make_week("2027-07-04", title="Junior Week")
		self.register(self.anna, self.junior)
		# Each season has one, also over the tests of a class.
		frappe.db.delete("Cmp Message", {"send_key": ("is", "set")})

	def write(self, season: str = SEASON, user: str | None = None):
		with self.set_user(user or self.office):
			return frappe.get_doc("Cmp Message", write_thank_you(season))


class TestThankYou(ThankYouTestCase):
	def test_it_is_a_draft_with_the_words_of_the_template(self):
		message = self.write()
		template = frappe.get_doc("Email Template", SEASON_THANK_YOU)
		self.assertEqual(
			(message.send_to, message.purpose, message.status, message.owner),
			("Everyone This Season", CAMP_UPDATES, "Draft", self.office),
		)
		self.assertEqual(message.subject, template.subject)
		# Frappe 17 adds an attribute to the link when the message is saved.
		self.assertEqual(strip_html(message.message), strip_html(template.response_))
		self.assertFalse(message.is_text)
		self.queue.assert_not_called()

	def test_it_has_the_words_of_the_office(self):
		template = frappe.get_doc("Email Template", SEASON_THANK_YOU)
		self.addCleanup(template.db_set, {"subject": template.subject, "response": template.response})
		template.update({"subject": "Thanks", "response": "<p>Come back, {{ first_name }}!</p>"}).save()
		message = self.write()
		self.assertEqual(message.subject, "Thanks")
		self.assertIn("Come back", message.message)

	def test_a_second_tap_and_a_second_person_open_the_same_one(self):
		message = self.write()
		self.assertEqual(self.write(user=make_user("Camp Office")).name, message.name)
		# Another day of the same season.
		self.assertEqual(self.write("2027-08-31").name, message.name)

		with self.set_user(self.office):
			self.send(message)
		self.assertEqual(message.status, "Sent")
		self.assertEqual(self.write().name, message.name)

	def test_it_goes_to_campers_and_staff_and_names_no_child_and_no_money(self):
		counselor = make_person("Micah", 25, primary_email=make_address())
		self.register(counselor, self.junior, selection="Counselor")
		cancelled = make_person("Lydia", 30, primary_email=make_address())
		self.register(cancelled, self.junior, "Cancelled")
		message = self.write()
		self.assertCountEqual(self.get_waiting(message), [self.mother.name, counselor.name])

		self.send(message)
		[email] = get_queued(self.address)
		self.assertIn("Hello Ruth", email["html"])
		self.assertNotIn("Anna", email["html"])
		self.assertNotRegex(email["text"], r"[$]|\bpa(y|id)\b|\bowe")
		# A link of a mail has to say where the camp is.
		address = get_url("/camp/family")
		self.assertIn(f'href="{address}"', email["html"])
		self.assertIn(f"Family screen ({address})", email["text"])

	def test_who_left_the_news_of_the_camp_hears_nothing(self):
		record(self.mother.name, EMAIL, CAMP_UPDATES, WITHDRAWN, CAMP_APP)
		self.assertEqual(self.get_waiting(self.write()), [])

	def test_written_in_august_and_sent_in_september_it_goes_to_the_same_people(self):
		with at("2027-08-31 20:00:00"):
			message = self.write()
			before = self.get_waiting(message)
		other = make_person("Joan", 38, primary_email=make_address())
		self.register(other, self.make_week("2027-10-08", "Retreat", title="Fall Retreat"))
		with at("2027-09-01 08:00:00"):
			message.reload().save()
			self.assertEqual(self.get_waiting(message), before)
			with self.set_user(self.office):
				self.assertEqual(get_summary(message.name)["audience"], "Everyone This Season (2027)")
			self.send(message)
		self.assertEqual(len(get_queued(self.address)), 1)
		self.assertEqual(get_queued(other.primary_email), [])

	def test_it_waits_for_the_first_day_of_the_last_camp_week(self):
		self.make_week("2027-08-20", title="Family Week")
		with at("2027-08-19 23:00:00"):
			self.assertRaisesRegex(frappe.ValidationError, "last camp week", self.write)
		with at("2027-08-20 07:00:00"):
			self.write()
		self.assertRaisesRegex(frappe.ValidationError, "last camp week", self.write, "2025-09-01")

	def test_the_summer_gets_its_own_after_the_retreat_of_october(self):
		with at("2027-10-20 12:00:00"):
			retreat = self.make_week("2027-10-08", "Retreat", title="Fall Retreat")
			joan, ruth = make_person("Joan", 38, primary_email=make_address()), self.mother
			for person in (joan, self.anna):
				self.register(person, retreat)
			first = self.write("2027-09-01")
			with self.set_user(self.office):
				self.send(first)
			self.assertEqual(self.write("2027-09-01").name, first.name)

		with at("2028-08-20 12:00:00"):
			summer = self.make_week("2028-07-02", title="Junior Week")
			lydia = make_person("Lydia", 30, primary_email=make_address())
			for person in (lydia, self.anna):
				self.register(person, summer)
			second = self.write("2027-09-01")
			self.assertNotEqual(second.name, first.name)
			self.assertEqual(self.write("2027-09-01").name, second.name)
			# Whoever was only at the retreat has a thank-you.
			self.assertCountEqual(self.get_waiting(second), [ruth.name, lydia.name])
			self.assert_audience(second, "2027-10-09", "2028-07-02")
			self.assert_audience(first.reload(), "2027-09-01", "2027-10-08")

			# The first one has nobody left, also when somebody taps Send to the Others before the second one goes out.
			self.assertEqual(self.get_waiting(first), [])
			late = make_person("Levi", 30, primary_email=make_address())
			self.register(late, retreat)
			with self.set_user(self.office):
				self.send(first)
				self.assertCountEqual(self.get_waiting(second), [ruth.name, lydia.name])
				self.send(second.reload())
			for person, count in ((joan, 1), (late, 1), (lydia, 1), (ruth, 2)):
				self.assertEqual(len(get_queued(person.reload().primary_email)), count)

	def assert_audience(self, message, first: str, last: str) -> None:
		days = f"camp weeks that began from {format_date(first)} to {format_date(last)}"
		self.assertEqual(get_summary(message.name)["audience"], f"Everyone This Season (2027/2028), {days}")

	def test_a_draft_that_waited_is_for_the_camp_weeks_since_then_too(self):
		draft = self.write()
		late = make_person("Lydia", 30, primary_email=make_address())
		self.register(late, self.make_week("2027-08-15", title="Late Week"))
		with at("2027-08-25 12:00:00"):
			self.assertEqual(self.get_waiting(draft), [self.mother.name])
			self.assertEqual(self.write().name, draft.name)
			self.assertCountEqual(self.get_waiting(draft.reload()), [self.mother.name, late.name])
			self.assertEqual(draft.audience_name, "Everyone This Season (2027)")
			# One that waits for its time keeps its people, and the next one is for the others.
			draft.db_set({"send_key": "thanks-2027-07-04", "status": "Scheduled"})
			self.assertEqual(self.write().name, draft.name)
			self.assertEqual(self.get_waiting(draft.reload()), [self.mother.name])

	def test_another_first_month_changes_neither_the_people_nor_the_message(self):
		levi = make_person("Levi", 30, primary_email=make_address())
		self.register(levi, self.make_week("2026-07-05"))
		self.make_week("2026-09-18", "Retreat")
		message = self.write()
		with self.set_user(self.office):
			draft = self.make_message(send_to="Returning Families")
		invited = self.get_waiting(draft)
		self.assertEqual(invited, [self.mother.name])
		for month in ("October", "January", "September"):
			with self.subTest(month):
				self.start_in(month)
				self.assertEqual(self.get_waiting(message.reload()), [self.mother.name])
				self.assertEqual(self.get_waiting(draft.reload()), invited)
				draft.save()
				self.assertEqual(self.get_waiting(draft), invited)
				self.assertEqual(self.write("2027-07-04").name, message.name)

	def test_only_a_camp_manager_writes_it(self):
		users = [make_user("Camp Family")]
		for role in (*DESK_ROLES, *APP_ROLES):
			if role != "Camp Manager":
				user = make_user("Camp Family")
				frappe.get_doc("User", user).add_roles(role)
				users.append(user)
		for user in (*users, "Guest"):
			with self.subTest(frappe.get_roles(user)):
				self.assertRaises(frappe.PermissionError, self.write, user=user)
		self.assertFalse(frappe.db.exists("Cmp Message", {"send_key": ("like", "thanks-%")}))


class TestThankYouRace(RaceTestCase):
	def test_two_taps_at_once_make_one_draft(self):
		# A season in which the site has no camp week of its own.
		week = self.make_session(start_date="2001-07-01", end_date="2001-07-06")
		insert_starter_templates()
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.delete, "Cmp Message", {"send_key": ("like", "thanks-200%")})
		frappe.db.commit()  # nosemgrep: frappe-manual-commit (the other connections read it)
		# The first message of a site also makes the counter of the numbers, which the taps would fight for.
		other = self.make_session(start_date="2003-07-01", end_date="2003-07-06")
		write_thank_you(str(other.start_date))
		frappe.db.commit()  # nosemgrep: frappe-manual-commit (the same)

		tap = partial(write_thank_you, str(week.start_date))
		results = run_at_once(tap, tap, tap)
		self.assertEqual(len(set(results)), 1, results)
		self.assertTrue(frappe.db.exists("Cmp Message", {"name": results[0], "status": "Draft"}))
