# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The unsubscribe link of a message: it stops one purpose for one address, and only when a person says so."""

import re
from email import message_from_bytes, policy
from html import unescape
from unittest.mock import patch

import frappe
from frappe.email.doctype.email_queue.email_queue import SendMailContext

from campit.cmp_camp.consent import allowed, people_to_invite, record
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import (
	CAMP_APP,
	EMAIL,
	GIVEN,
	UNSUBSCRIBE_LINK,
	WITHDRAWN,
)
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import (
	CAMP_PROMOTIONS,
	CAMP_UPDATES,
)
from campit.cmp_camp.doctype.cmp_message.test_cmp_message import MessageTestCase
from campit.cmp_camp.sending import send_order
from campit.cmp_camp.test_sending import get_queued
from campit.tests.people import make_person
from campit.tests.test_public_pages import PageTestCase
from campit.unsubscribe import unsubscribe

LINK = re.compile(r'href="[^"]*/camp/unsubscribe\?([^"]+)"')


def get_sent_html(address: str) -> str:
	"""The last email to *address*, as Frappe hands it to the mail server."""
	queued = frappe.get_doc("Email Queue", get_queued(address)[-1]["name"])
	message = message_from_bytes(SendMailContext(queued).build_message(address), policy=policy.default)
	return message.get_body(("html",)).get_content()


class TestUnsubscribe(MessageTestCase, PageTestCase):
	def setUp(self):
		super().setUp()
		self.enterContext(patch.object(frappe.local, "request_ip", frappe.generate_hash(length=10)))

	def get_link(self, **values) -> str:
		"""The query of the link in a message that the mother got."""
		self.send(self.make_message(**values))
		[query] = LINK.findall(get_sent_html(self.address))
		return unescape(query)

	def press(self, query: str) -> None:
		with self.set_user("Guest"):
			unsubscribe(query)

	def count_answers(self) -> int:
		return frappe.db.count("Cmp Communication Consent")

	def test_the_button_stops_only_that_purpose(self):
		record(self.mother.name, EMAIL, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		query, unsubscribes = self.get_link(), frappe.db.count("Email Unsubscribe")
		self.press(query)

		self.assertFalse(allowed(self.mother.name, EMAIL, CAMP_UPDATES))
		self.assertTrue(allowed(self.mother.name, EMAIL, CAMP_PROMOTIONS))
		answer = frappe.get_last_doc("Cmp Communication Consent", {"person": self.mother.name})
		self.assertEqual((answer.status, answer.method), (WITHDRAWN, UNSUBSCRIBE_LINK))
		self.assertEqual(frappe.db.count("Email Unsubscribe"), unsubscribes)
		self.assertEqual(self.get_waiting(self.make_message()), [])

	def test_an_invitation_can_be_stopped_by_someone_who_never_said_yes(self):
		"""Returning Families is the one offer that goes to them. The link is the same as in any other offer."""
		record(self.mother.name, EMAIL, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		query = self.get_link(purpose=CAMP_PROMOTIONS)
		frappe.db.delete("Cmp Communication Consent", {"person": self.mother.name})
		_status, html = self.open_as_guest("camp/unsubscribe", query)
		self.assertRegex(html, r'<section id="stopped"[^>]*hidden>')
		before = self.count_answers()
		self.press(query)
		self.press(query)
		self.assertEqual(self.count_answers(), before + 1)
		self.assertEqual(people_to_invite([self.mother.name]), set())
		_status, html = self.open_as_guest("camp/unsubscribe", query)
		self.assertRegex(html, r'<section id="ask"[^>]*hidden>')

	def test_the_link_of_the_news_stops_the_invitation_until_the_reader_wants_news_again(self):
		"""As the thank-you says. It needs no account, so it answers for the child with this address too."""
		child = make_person("Noah", 9, primary_email=self.address).name
		record(self.mother.name, EMAIL, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		query = self.get_link()
		self.press(query)
		self.assertEqual(people_to_invite([self.mother.name, child]), set())

		record(self.mother.name, EMAIL, CAMP_UPDATES, GIVEN, CAMP_APP)
		self.assertEqual(people_to_invite([self.mother.name, child]), {self.mother.name})

	def test_the_link_of_the_news_stops_the_invitation_also_after_an_older_no(self):
		"""The offers that the mother wants again brought her the invitation, although the news is off."""
		record(self.mother.name, EMAIL, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		query = self.get_link(purpose=CAMP_UPDATES)
		record(self.mother.name, EMAIL, CAMP_UPDATES, WITHDRAWN, CAMP_APP)
		record(self.mother.name, EMAIL, CAMP_PROMOTIONS, GIVEN, CAMP_APP)
		self.assertEqual(people_to_invite([self.mother.name]), {self.mother.name})
		self.press(query)
		self.assertEqual(people_to_invite([self.mother.name]), set())
		_status, html = self.open_as_guest("camp/unsubscribe", query)
		self.assertRegex(html, r'<section id="ask"[^>]*hidden>')

	def test_a_mail_scanner_that_opens_the_link_changes_nothing(self):
		query, before = self.get_link(), self.count_answers()
		status, html = self.open_as_guest("camp/unsubscribe", query)
		self.assertEqual(status, 200)
		self.assertIn("Stop emails about Camp Updates?", html)
		self.assertIn(self.address, html)
		self.assertRegex(html, r'<section id="stopped"[^>]*hidden>')
		self.assertEqual(self.count_answers(), before)

		self.press(query)
		self.press(query)
		self.assertEqual(self.count_answers(), before + 1)
		_status, html = self.open_as_guest("camp/unsubscribe", query)
		self.assertRegex(html, r'<section id="ask"[^>]*hidden>')

	def test_a_changed_link_is_refused(self):
		other = self.add_family()
		query, before = self.get_link(), self.count_answers()
		for changed in (
			query.replace(self.mother.name, other.name),
			query.replace("Camp+Updates", "Camp+Promotions"),
			query.partition("&_signature=")[0],
			query + "0",
			"",
		):
			with self.subTest(query=changed):
				self.assertNotEqual(changed, query)
				self.assertRaises(frappe.PermissionError, self.press, changed)
				status, html = self.open_as_guest("camp/unsubscribe", changed)
				self.assertEqual(status, 404)
				self.assertIn("This page is not here", html)
		self.assertEqual(self.count_answers(), before)

	def test_everyone_who_shares_the_address_is_left_alone_too(self):
		father = self.add_adult("Peter", primary_email=self.address.upper())
		self.press(self.get_link())
		self.assertFalse(allowed(father.name, EMAIL, CAMP_UPDATES))
		self.assertEqual(self.get_waiting(self.make_message()), [])

	def test_a_confirmation_comes_without_a_link_and_after_it_too(self):
		self.press(self.get_link())
		send_order(self.make_order((self.make_week("Canoe Trip", 40), self.ben)))
		html = get_sent_html(self.address)
		self.assertIn("Canoe Trip", html)
		self.assertNotIn("unsubscribe?", html)
