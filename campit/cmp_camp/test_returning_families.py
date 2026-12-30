# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Returning Families: who was at camp last season and is not back, who reads the invitation, and which season it means."""

import frappe
from frappe.utils import add_years, getdate

from campit.cmp_camp.consent import record
from campit.cmp_camp.delivery import send_due_messages
from campit.cmp_camp.derived import get_season
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	CAMP_APP,
	EMAIL,
	GIVEN,
	SMS,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import (
	CAMP_PROMOTIONS,
	CAMP_SAFETY,
	CAMP_UPDATES,
)
from campit.cmp_camp.doctype.cmp_message.cmp_message import get_summary
from campit.cmp_camp.doctype.cmp_message.test_cmp_message import DeliveryTestCase
from campit.cmp_camp.seats import DECLINED
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_seasons import SeasonTestCase
from campit.cmp_camp.test_sending import get_queued, make_address
from campit.family import save_preferences
from campit.tests.clock import at
from campit.tests.people import make_household, make_person, make_user

EVERYONE, RETURNING = "Everyone This Season", "Returning Families"
SAID_NO = "Said no to such emails, or somebody with the same address did"


class ReturningTestCase(SeasonTestCase, DeliveryTestCase):
	"""October 2027, after Junior Week in July. The season of the summer of 2028 has begun, and its week is open."""

	def setUp(self):
		self.enterContext(at("2027-10-01 12:00:00"))
		super().setUp()
		self.office = make_user("Camp Office")
		self.junior = self.make_week("2027-07-04", title="Junior Week")
		self.coming = self.make_week("2028-07-02", title="Junior Week")

	def add_parent(self, *children, first_name: str = "Joan", **values) -> object:
		"""The mother of one more family, with a camper of nine unless *children* are given."""
		mother = make_person(first_name, 38, **{"primary_email": make_address(), **values})
		self.make_family(mother, *(children or [make_person("Noah", 9)]))
		return mother

	def add_returning(self, *weeks, status: str = "Confirmed", child: dict | None = None) -> object:
		"""The mother of a child who was in Junior Week, and who has a place with *status* in each of *weeks*."""
		camper = make_person("Noah", **{"age": 9, **(child or {})})
		mother = self.add_parent(camper)
		self.register(camper, self.junior)
		for week in weeks:
			self.register(camper, week, status)
		return mother

	def invite(self, **values):
		with self.set_user(self.office):
			return self.make_message(send_to=RETURNING, **values)

	def get_left_out(self, message) -> dict[str, list[str]]:
		rows = get_summary(message.name)["left_out"]
		return {row["reason"]: [person["name"] for person in row["people"]] for row in rows}


class TestWhoIsInvited(ReturningTestCase):
	def test_it_is_who_is_not_back(self):
		retreat = self.make_week("2027-10-08", "Retreat", title="Fall Retreat")
		invited = [
			self.add_returning(),
			self.add_returning(self.coming, status="Cancelled"),
			# A weekend in October is no summer at camp.
			self.add_returning(retreat),
		]
		for status in ("Confirmed", "Pending", "Waitlisted"):
			self.add_returning(self.coming, status=status)
		for name, place in (
			("Cancelled last season", {"status": "Cancelled"}),
			("Waited last season", {"status": "Waitlisted"}),
			("Was on the staff", {"selection": "Counselor"}),
		):
			camper = make_person(name, 17)
			self.add_parent(camper)
			self.register(camper, self.junior, **place)

		message = self.invite()
		self.assertCountEqual(self.get_waiting(message), [mother.name for mother in invited])
		# The camp itself said no to one of them this time.
		declined = {"event": self.coming.name, "status": "Cancelled"}
		frappe.db.set_value("Cmp Registration", declined, "cancel_reason", DECLINED)
		self.assertCountEqual(self.get_waiting(message), [invited[0].name, invited[2].name])

	def test_a_camper_who_serves_now_is_back(self):
		camper = make_person("Micah", 17)
		self.add_parent(camper)
		self.register(camper, self.junior)
		message = self.invite()
		self.assertEqual(len(self.get_waiting(message)), 1)
		self.register(camper, self.coming, selection="Counselor")
		self.assertEqual(self.get_waiting(message), [])

	def test_two_children_make_one_copy(self):
		for child in (self.anna, self.ben):
			self.register(child, self.junior)
		message = self.invite(message="<p>Come back!</p>")
		self.assertEqual(self.get_waiting(message), [self.mother.name])
		self.send(message)
		[email] = get_queued(self.address)
		self.assertIn("Come back!", email["html"])

	def test_who_was_at_two_kinds_and_is_back_for_one_gets_no_second_invitation_for_nothing(self):
		"""Their family has registered already. Only a camp week of the other kind is news to them."""
		retreat = self.make_week("2026-10-09", "Retreat", title="Fall Retreat")
		for week in (retreat, self.junior, self.coming):
			self.register(self.anna, week)
		message = self.invite()
		self.assertEqual((self.get_waiting(message), self.get_left_out(message)), ([], {}))

		self.make_week("2028-03-10", "Retreat", title="Spring Retreat", max_age=8)
		self.assertEqual(self.get_waiting(message), [])
		self.make_week("2028-04-10", "Retreat", title="Spring Retreat")
		self.assertEqual(self.get_waiting(message), [self.mother.name])


class TestWhoReads(ReturningTestCase):
	def test_nobody_reads_who_is_kept_from_the_child(self):
		father = self.add_adult("Peter", primary_email=self.other_address)
		self.register(self.anna, self.junior)
		message = self.invite()
		self.assertCountEqual(self.get_waiting(message), [self.mother.name, father.name])
		restrict(self.anna.name, father.name)
		self.assertEqual(self.get_waiting(message), [self.mother.name])

	def test_a_child_who_moved_is_invited_at_the_home_of_today(self):
		self.register(self.anna, self.junior)
		aunt = self.add_parent(self.anna, first_name="Lois")
		message = self.invite()
		# While Anna is at home in both, it is the home that sent her.
		self.assertEqual(self.get_waiting(message), [self.mother.name])

		self.household.reload()
		self.household.members = [row for row in self.household.members if row.member != self.anna.name]
		self.household.save()
		self.assertEqual(self.get_waiting(message), [aunt.name])

	def test_a_camper_of_18_reads_at_their_own_address(self):
		self.anna.reload().update({"birth_date": add_years(getdate(), -18)})
		self.anna.save()
		self.register(self.anna, self.junior)
		self.assertIn(self.anna.name, self.get_waiting(self.invite()))

	def test_only_a_no_keeps_the_email_away(self):
		silent, said_yes, said_no, left_all, no_address = (self.add_returning() for _number in range(5))
		left_news, left_later = self.add_returning(), self.add_returning()
		for mother, purpose, status in (
			(said_yes, CAMP_UPDATES, WITHDRAWN),
			(said_yes, CAMP_PROMOTIONS, GIVEN),
			(left_later, CAMP_PROMOTIONS, GIVEN),
			(left_later, CAMP_UPDATES, WITHDRAWN),
			(said_no, CAMP_PROMOTIONS, WITHDRAWN),
			(left_all, None, WITHDRAWN),
			(left_news, CAMP_UPDATES, WITHDRAWN),
		):
			record(mother.name, EMAIL, purpose, status, CAMP_APP)
		no_address.reload().update({"primary_email": None})
		no_address.save()
		message = self.invite()
		self.assertCountEqual(self.get_waiting(message), [silent.name, said_yes.name])
		left_out = self.get_left_out(message)
		self.assertCountEqual(
			left_out[SAID_NO], [said_no.name, left_all.name, left_news.name, left_later.name]
		)
		self.assertEqual(left_out["No email address"], [no_address.name])

	def test_a_no_counts_for_everybody_with_the_same_address(self):
		"""Only a yes that is newer than the no opens it again, and only for who said it."""
		father = self.add_adult("Peter", primary_email=self.address.upper(), user=make_user("Camp Family"))
		self.register(self.anna, self.junior)
		message = self.invite()
		record(self.mother.name, EMAIL, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		self.assertEqual(len(self.get_waiting(message)), 1)
		with self.set_user(father.user):
			save_preferences({CAMP_PROMOTIONS: False})
		self.assertEqual(self.get_waiting(message), [])
		self.assertCountEqual(self.get_left_out(message)[SAID_NO], [self.mother.name, father.name])
		record(self.mother.name, EMAIL, CAMP_UPDATES, GIVEN, CAMP_APP)
		self.assertEqual(self.get_waiting(message), [self.mother.name])

	def test_another_adult_of_the_household_needs_a_yes(self):
		"""They registered nobody, and may never have heard of the camp."""
		lodger = self.add_adult("Omar", primary_email=make_address(), household_role="Other Adult")
		self.register(self.anna, self.junior)
		message = self.invite(include_household=1, household_roles="Adults and Other Adults")
		self.assertEqual(self.get_waiting(message), [self.mother.name])
		self.assertEqual(
			self.get_left_out(message), {"Did not agree to Camp Promotions by email": [lodger.name]}
		)
		record(lodger.name, EMAIL, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		self.assertCountEqual(self.get_waiting(message), [self.mother.name, lodger.name])
		# Their no counts as that of a parent does.
		record(lodger.name, EMAIL, CAMP_UPDATES, WITHDRAWN, CAMP_APP)
		self.assertEqual(self.get_left_out(message), {SAID_NO: [lodger.name]})

	def test_another_offer_and_a_text_still_need_a_yes(self):
		self.change_mother(primary_phone="+1 555 010 0100")
		self.register(self.anna, self.junior)
		offer = self.make_message(send_to="One Household", household=self.household.name)
		offer.update({"purpose": CAMP_PROMOTIONS}).save()
		text = self.invite(channel="Text Message", text_message="Come back, {{ first_name }}!")
		for message in (offer, text):
			with self.subTest(message.channel):
				self.assertEqual(self.get_waiting(message), [])
				channel = "text" if message.is_text else "email"
				self.assertIn(f"Did not agree to Camp Promotions by {channel}", self.get_left_out(message))
		record(self.mother.name, SMS, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		self.assertEqual(self.get_waiting(text), [self.mother.name])


class TestWhomNoWeekFits(ReturningTestCase):
	def test_the_form_counts_who_is_too_old_now(self):
		self.coming.update({"min_age": 7, "max_age": 12}).save()
		too_old = make_person("Levi", 13)
		self.add_parent(too_old)
		self.register(too_old, self.junior)
		fits = self.add_returning()
		unknown = self.add_returning(child={"age": None})
		message = self.invite()
		self.assertCountEqual(self.get_waiting(message), [fits.name, unknown.name])
		self.assertEqual(self.get_left_out(message), {"No camp week fits": [too_old.name]})

		# One that fits, but no family sees it yet.
		teen = self.make_week("2028-07-09", title="Teen Week", min_age=13, publish=0)
		self.assertIn("No camp week fits", self.get_left_out(message))
		teen.db_set("publish", 1)
		frappe.clear_document_cache("Cmp Session", teen.name)
		self.assertNotIn("No camp week fits", self.get_left_out(message))

	def test_before_a_camp_week_is_published_nobody_is_too_old(self):
		self.coming.update({"max_age": 5}).save()
		self.register(self.anna, self.junior)
		message = self.invite()
		self.assertEqual(self.get_waiting(message), [])
		self.coming.db_set("publish", 0)
		frappe.clear_document_cache("Cmp Session", self.coming.name)
		self.assertEqual(self.get_waiting(message), [self.mother.name])


class TestSeasonOfAMessage(ReturningTestCase):
	def assert_invited(self, *mothers, name: str) -> None:
		"""*mothers* are invited to the season *name*, by a message that somebody writes now."""
		message = self.invite()
		self.assertCountEqual(self.get_waiting(message), [mother.name for mother in mothers])
		self.assertEqual(message.audience_name, f"{RETURNING} ({name})")

	def test_the_day_after_the_last_camp_week_it_is_the_next_season(self):
		self.clear()
		junior = self.make_week("2027-07-04")
		self.register(self.anna, junior)
		with at("2027-07-10 08:00:00"):
			self.assert_invited(self.mother, name="next season")

	def test_a_camp_that_skipped_a_year_invites_who_came_before_it(self):
		self.clear()
		self.register(self.anna, self.make_week("2026-07-05"))
		self.make_week("2028-07-02")
		self.assert_invited(self.mother, name="2028")

	def test_a_season_over_new_year(self):
		self.clear()
		self.start_in("May")
		self.register(self.anna, self.make_week("2026-12-28"))
		self.register(self.ben, self.make_week("2026-01-04"))
		other = self.add_parent(child := make_person("Noah", 9))
		self.register(child, self.make_week("2027-01-04"))
		self.make_week("2027-12-27")
		self.make_week("2028-01-03")
		self.assert_invited(self.mother, other, name="2027/2028")

	def test_a_camp_week_on_the_last_day_of_a_season(self):
		self.clear()
		self.register(self.anna, self.make_week("2027-08-31"))
		self.make_week("2028-08-30")
		self.assert_invited(self.mother, name="2028")

	def test_a_retreat_in_march_and_a_week_in_july_are_one_season(self):
		self.clear()
		self.register(self.anna, self.make_week("2027-03-12", "Retreat"))
		self.register(self.ben, self.make_week("2027-07-04"))
		self.make_week("2028-03-10", "Retreat")
		self.make_week("2028-07-02")
		with at("2028-03-20 08:00:00"):
			# The retreat is over, and the season is not.
			self.assert_invited(self.mother, name="2028")

	def test_the_server_sets_it(self):
		message = self.invite(season_start="2001-09-01")
		self.assertEqual(get_season(message.season_start)[0], getdate("2027-09-01"))
		message.update({"season_start": "2001-09-01"}).save()
		self.assertEqual(get_season(message.season_start)[0], getdate("2027-09-01"))
		other = self.make_message(
			send_to="Staff of a Session", event=self.junior.name, season_start="2001-09-01"
		)
		self.assertIsNone(other.season_start)

	def test_it_follows_send_to(self):
		with at("2027-07-10 08:00:00"):
			message = self.make_message(send_to=EVERYONE)
			self.assertEqual(get_season(message.season_start)[0], getdate("2026-09-01"))
			message.update({"send_to": RETURNING}).save()
			self.assertEqual(get_season(message.season_start)[0], getdate("2027-09-01"))
			self.assertEqual(message.purpose, CAMP_PROMOTIONS)
			message.update({"send_to": "One Household", "household": self.household.name}).save()
			self.assertIsNone(message.season_start)

	def test_a_draft_that_is_older_than_the_season_asks_again(self):
		self.clear()
		self.register(self.anna, self.make_week("2027-07-04"))
		with at("2027-07-10 08:00:00"):
			message = self.invite()
			self.assertEqual(get_season(message.season_start)[0], getdate("2027-09-01"))
			# The camp skips a year.
			self.make_week("2029-07-01")
			message.save()
			self.assertEqual(get_season(message.season_start)[0], getdate("2028-09-01"))
			self.assertEqual(self.get_waiting(message), [self.mother.name])
			# From now on it keeps its season.
			self.make_week("2028-07-02")
			message.save()
			self.assertEqual(get_season(message.season_start)[0], getdate("2028-09-01"))

	def test_a_duplicate_means_the_season_of_its_own_day(self):
		self.register(self.anna, self.junior)
		with at("2027-07-10 08:00:00"):
			message = self.make_message(send_to=EVERYONE)
		copy = frappe.copy_doc(message).insert()
		self.assertEqual(get_season(copy.season_start)[0], getdate("2027-09-01"))
		self.assertEqual(self.get_waiting(copy), [])

	def test_a_message_of_before_means_the_season_of_today(self):
		self.register(self.anna, self.junior)
		self.register(self.ben, self.coming)
		message = self.make_message(send_to=EVERYONE)
		message.db_set("season_start", None)
		with at("2027-07-10 08:00:00"):
			self.assertEqual(self.get_waiting(message), [self.mother.name])
			self.assertIsNone(get_summary(message.name)["audience"])
			message.db_set("status", "Sent")
			self.assertEqual(get_summary(message.name)["count"], 1)

	def test_the_purpose_is_the_offer(self):
		self.assertEqual(self.invite(purpose=CAMP_SAFETY).purpose, CAMP_PROMOTIONS)


class TestTooEarly(ReturningTestCase):
	def get_too_early(self, message) -> str | None:
		with self.set_user(self.office):
			return get_summary(message.name)["too_early"]

	def test_the_form_says_when_nobody_can_register_yet(self):
		message = self.invite()
		self.assertIsNone(self.get_too_early(message))
		closed = "No camp week of 2028 is open for registration yet."
		for values in (
			{"publish": 0},
			{"allow_sign_ups": 0},
			{"sign_ups_open_on": "2028-01-10 09:00:00"},
		):
			with self.subTest(values):
				before = {field: self.coming.get(field) for field in values}
				self.coming.db_set(values)
				frappe.clear_document_cache("Cmp Session", self.coming.name)
				self.assertEqual(self.get_too_early(message), closed)
				self.coming.db_set(before)
				frappe.clear_document_cache("Cmp Session", self.coming.name)

		frappe.db.delete("Cmp Session", self.coming.name)
		self.assertIn("The camp weeks of the next season are missing", self.get_too_early(message))
		message.db_set("status", "Sent")
		self.assertIsNone(self.get_too_early(message))

	def test_an_invitation_that_was_left_over_does_not_go_out(self):
		self.register(self.anna, self.junior)
		message = self.invite()
		with at("2028-07-01 12:00:00"):
			self.assertIsNone(get_summary(message.name)["problem"])
		with at("2028-07-02 12:00:00"):
			problem = "This invitation is for an earlier season. Make a new message"
			self.assertIn(problem, get_summary(message.name)["problem"])
			self.assertRaisesRegex(frappe.ValidationError, problem, message.send)
			# While a camp week of the season is still to come, it goes out.
			self.make_week("2028-07-09")
			self.assertIsNone(get_summary(message.name)["problem"])

	def test_after_the_retreat_of_october_it_asks_for_the_next_summer(self):
		"""The season has a camp week, and none that is still to come."""
		self.clear()
		self.register(self.anna, self.make_week("2027-07-04"))
		self.make_week("2027-10-08", "Retreat")
		with at("2027-10-20 12:00:00"):
			message = self.invite()
			self.assertIn("The camp weeks of the next season are missing", self.get_too_early(message))
			self.assertIsNone(get_summary(message.name)["problem"])
			self.make_week("2028-07-02")
			self.assertIsNone(self.get_too_early(message))
			self.assertEqual(self.get_waiting(message), [self.mother.name])

	def test_an_invitation_that_waited_for_its_time_too_long_goes_back_to_the_office(self):
		self.register(self.anna, self.junior)
		messages = {}
		with at("2028-06-20 12:00:00"):
			for day in ("2028-07-01", "2028-07-05"):
				messages[day] = self.invite(send_after=f"{day} 09:00:00")
				messages[day].send()
				self.assertEqual(messages[day].status, "Scheduled")
		for day, status in (("2028-07-01", "Sending"), ("2028-07-05", "Draft")):
			with at(f"{day} 09:05:00"):
				send_due_messages()
				self.assertEqual(messages[day].reload().status, status)
		self.assertEqual(get_queued(self.address), [])
		comment = frappe.get_last_doc("Comment", {"reference_name": messages["2028-07-05"].name})
		self.assertIn("This invitation is for an earlier season", comment.content)

	def test_no_other_message_is_too_early(self):
		self.coming.db_set("publish", 0)
		for values in ({"send_to": EVERYONE}, {"send_to": "Staff of a Session", "event": self.coming.name}):
			with self.subTest(values):
				self.assertIsNone(self.get_too_early(self.make_message(**values)))


class TestHomes(ReturningTestCase):
	def test_a_registration_without_a_household_still_finds_the_child(self):
		"""Such a row comes from an import."""
		self.register(self.anna, self.junior)
		frappe.db.set_value("Cmp Registration", {"attendee": self.anna.name}, "household", None)
		self.assertEqual(self.get_waiting(self.invite()), [self.mother.name])

	def test_a_camper_without_a_home_is_named(self):
		camper = make_person("Mark", 9)
		make_household("Alone", {camper.name: "Child"})
		self.register(camper, self.junior)
		self.assertEqual(self.get_left_out(self.invite()), {"No guardian in the household": [camper.name]})
