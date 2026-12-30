# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from campit.cmp_camp.consent import allowed, allowed_people, is_same_number, people_to_invite, record
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	CAMP_APP,
	EMAIL,
	GIVEN,
	PHONE,
	POST,
	PUSH,
	SMS,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import (
	CAMP_PROMOTIONS,
	CAMP_SAFETY,
	CAMP_UPDATES,
	insert_starter_purposes,
)
from campit.tests.people import make_person, make_user


class ConsentTestCase(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.person = make_person("Anna", 40, primary_phone="+1 555 010 0100").name

	def say(self, channel: str, purpose: str | None, status: str):
		record(self.person, channel, purpose, status, CAMP_APP)

	def is_allowed(self, channel: str, purpose: str) -> bool:
		return allowed(self.person, channel, purpose)


class TestConsent(ConsentTestCase):
	def test_someone_who_said_nothing_gets_camp_news_and_no_texts_or_offers(self):
		for channel in (EMAIL, PHONE, POST):
			with self.subTest(channel):
				self.assertTrue(self.is_allowed(channel, CAMP_UPDATES))
				self.assertTrue(self.is_allowed(channel, CAMP_SAFETY))
				self.assertFalse(self.is_allowed(channel, CAMP_PROMOTIONS))
		for channel in (SMS, PUSH):
			with self.subTest(channel):
				self.assertFalse(self.is_allowed(channel, CAMP_SAFETY))

	def test_the_last_answer_for_a_purpose_counts(self):
		for status, purpose in (
			(WITHDRAWN, CAMP_UPDATES),
			(GIVEN, CAMP_PROMOTIONS),
			(GIVEN, CAMP_UPDATES),
			(WITHDRAWN, CAMP_PROMOTIONS),
		):
			self.say(EMAIL, purpose, status)
			self.assertEqual(self.is_allowed(EMAIL, purpose), status == GIVEN)
		self.assertTrue(self.is_allowed(EMAIL, CAMP_UPDATES))

	def test_an_email_about_safety_can_not_be_turned_off(self):
		self.say(EMAIL, CAMP_SAFETY, WITHDRAWN)
		self.say(EMAIL, None, WITHDRAWN)
		self.assertTrue(self.is_allowed(EMAIL, CAMP_SAFETY))

	def test_a_yes_to_every_purpose_does_not_undo_a_no_to_one(self):
		self.say(EMAIL, CAMP_PROMOTIONS, WITHDRAWN)
		self.say(EMAIL, None, GIVEN)
		self.assertFalse(self.is_allowed(EMAIL, CAMP_PROMOTIONS))

		self.say(EMAIL, None, WITHDRAWN)
		self.assertFalse(self.is_allowed(EMAIL, CAMP_UPDATES))
		self.say(EMAIL, None, GIVEN)
		self.assertTrue(self.is_allowed(EMAIL, CAMP_UPDATES))
		self.assertFalse(self.is_allowed(EMAIL, CAMP_PROMOTIONS))

	def test_the_invitation_to_the_next_season_goes_by_email_to_everyone_without_a_no(self):
		def is_invited() -> bool:
			return people_to_invite([self.person]) == {self.person}

		self.assertTrue(is_invited())
		# The last answer counts, to whichever of the two purposes it was. But only a yes to the offers undoes a no to them.
		for purpose, status, is_expected in (
			# The thank-you says that this no counts for the invitation too.
			(CAMP_UPDATES, WITHDRAWN, False),
			(CAMP_UPDATES, GIVEN, True),
			(CAMP_PROMOTIONS, WITHDRAWN, False),
			(None, GIVEN, False),
			(CAMP_UPDATES, GIVEN, False),
			(CAMP_PROMOTIONS, GIVEN, True),
			(CAMP_UPDATES, WITHDRAWN, False),
			(None, GIVEN, True),
			(None, WITHDRAWN, False),
			(CAMP_UPDATES, GIVEN, False),
			(CAMP_PROMOTIONS, GIVEN, True),
		):
			with self.subTest(purpose=purpose, status=status):
				self.say(EMAIL, purpose, status)
				self.assertEqual(is_invited(), is_expected)
		# A paper of last year that the office writes down today.
		paper = {"doctype": "Cmp Communication Consent", "person": self.person, "channel": EMAIL}
		paper |= {"purpose": CAMP_PROMOTIONS, "status": WITHDRAWN, "method": "Paper Form"}
		frappe.get_doc({**paper, "recorded_on": add_days(now_datetime(), -300)}).insert()
		self.assertTrue(is_invited())
		self.assertEqual(people_to_invite([]), set())

	def test_a_no_closes_the_address_and_a_later_yes_opens_it_for_who_said_it(self):
		address = f"{frappe.generate_hash(length=10)}@example.com"
		mother, father, child = (
			make_person(name, age, primary_email=email).name
			for name, age, email in (
				("Ruth", 38, address),
				("Peter", 39, address.upper()),
				("Ben", 9, address),
			)
		)
		family, other = {mother, father, child}, make_person("Joan", 38, primary_email=f"x{address}").name
		for person, purpose, status, expected in (
			(mother, CAMP_PROMOTIONS, GIVEN, family),
			(father, CAMP_PROMOTIONS, WITHDRAWN, set()),
			(mother, CAMP_UPDATES, GIVEN, {mother}),
			(child, CAMP_UPDATES, WITHDRAWN, set()),
			(father, CAMP_PROMOTIONS, GIVEN, {father}),
		):
			with self.subTest(person=person, status=status):
				record(person, EMAIL, purpose, status, CAMP_APP)
				self.assertEqual(people_to_invite([*family, other]), {*expected, other})
				# Also when nobody asks about who said no.
				self.assertEqual(people_to_invite([mother]), expected & {mother})

	def test_a_text_needs_a_yes_for_the_number_that_the_person_has_now(self):
		self.say(SMS, CAMP_UPDATES, GIVEN)
		self.assertTrue(self.is_allowed(SMS, CAMP_UPDATES))
		self.assertFalse(self.is_allowed(SMS, CAMP_PROMOTIONS))

		for phone, is_same in (("+1 (555) 010-0100", True), ("+1 555 010 0199", False), (None, False)):
			with self.subTest(phone):
				frappe.db.set_value("Cmp Person", self.person, "primary_phone", phone)
				self.assertEqual(self.is_allowed(SMS, CAMP_UPDATES), is_same)
		self.assertFalse(is_same_number(None, ""))

	def test_a_yes_to_texts_without_a_number_is_refused(self):
		frappe.db.set_value("Cmp Person", self.person, "primary_phone", None)
		self.assertRaises(frappe.ValidationError, self.say, SMS, CAMP_UPDATES, GIVEN)
		self.say(SMS, CAMP_UPDATES, WITHDRAWN)

	def test_many_people_take_two_queries(self):
		people = {make_person("Ben", 30, primary_phone=f"+1 555 010 02{n:02}").name for n in range(5)}
		for person in people:
			record(person, SMS, CAMP_UPDATES, GIVEN, CAMP_APP)
		with self.assertQueryCount(2):
			self.assertEqual(allowed_people([*people, self.person], SMS, CAMP_UPDATES), people)
		self.assertEqual(allowed_people([], EMAIL, CAMP_UPDATES), set())


class TestConsentRecord(ConsentTestCase):
	def make_consent(self, **values):
		consent = {
			"doctype": "Cmp Communication Consent",
			"person": self.person,
			"channel": EMAIL,
			"purpose": CAMP_PROMOTIONS,
			"status": GIVEN,
		}
		return frappe.get_doc(consent | values)

	def test_the_office_adds_an_answer_and_changes_none(self):
		with self.set_user(make_user("Camp Office")):
			consent = self.make_consent(method="Paper Form").insert()
			for field, value in (
				("status", WITHDRAWN),
				("purpose", None),
				("notes", "They changed their mind."),
			):
				with self.subTest(field):
					consent.reload().set(field, value)
					self.assertRaises(frappe.CannotChangeConstantError, consent.save)
			self.assertRaises(frappe.PermissionError, consent.reload().delete)

	def test_a_paper_that_the_office_types_in_later_does_not_undo_a_newer_answer(self):
		self.say(EMAIL, CAMP_PROMOTIONS, WITHDRAWN)
		self.make_consent(recorded_on=add_days(now_datetime(), -3)).insert()
		self.assertFalse(self.is_allowed(EMAIL, CAMP_PROMOTIONS))
		ahead = self.make_consent(recorded_on=add_days(now_datetime(), 1))
		self.assertRaises(frappe.ValidationError, ahead.insert)


class TestPurposes(IntegrationTestCase):
	def test_the_purposes_that_campit_sends_with_stay(self):
		purpose = frappe.get_doc("Cmp Communication Purpose", CAMP_UPDATES)
		purpose.description = "News from Pine Lake."
		purpose.save()
		insert_starter_purposes()
		purpose.reload()
		self.assertEqual(purpose.description, "News from Pine Lake.")
		self.assertRaises(frappe.ValidationError, purpose.delete)

		own = frappe.get_doc({"doctype": "Cmp Communication Purpose", "purpose": "_Test Work Days"}).insert()
		own.delete()
