# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The emails about registrations: one for each address and order, in the camp's own words, and never to a child."""

from email import message_from_string, policy

import frappe
from frappe.utils import add_days, add_years, get_url, nowdate

from campit.cmp_camp import email_templates
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.email_templates import insert_starter_templates
from campit.cmp_camp.recipients import get_email_problems, get_subject
from campit.cmp_camp.sending import send_change, send_order
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_sample_data import make_email_account


def get_queued(recipient: str) -> list[dict]:
	"""The emails that wait for *recipient*, the oldest first: name, subject, html and text."""
	queue = frappe.get_all("Email Queue Recipient", filters={"recipient": recipient}, pluck="parent")
	emails = []
	for name in frappe.get_all(
		"Email Queue", filters={"name": ("in", queue)}, order_by="creation, name", pluck="name"
	):
		message = message_from_string(
			frappe.db.get_value("Email Queue", name, "message"), policy=policy.default
		)
		parts = {
			part.get_content_type(): part.get_content() for part in message.walk() if not part.is_multipart()
		}
		emails.append(
			{
				"name": name,
				"subject": message["Subject"],
				"sender": message["From"],
				"html": parts["text/html"],
				"text": parts["text/plain"],
			}
		)
	return emails


def make_address() -> str:
	return f"{frappe.generate_hash(length=10)}@example.com"


class SendingTestCase(RegistrationTestCase):
	def setUp(self):
		make_email_account()
		insert_starter_templates()
		self.address, self.other_address = make_address(), make_address()
		self.mother = make_person("Ruth", 40, primary_email=self.address)
		self.anna = make_person("Anna", 10, primary_email=make_address())
		self.ben = make_person("Ben", 8)
		self.household = self.make_family(self.mother, self.anna, self.ben)

	def make_family(self, adult, *children):
		roles = {adult.name: "Adult", **{child.name: "Child" for child in children}}
		return make_household("Testfamily", roles, primary_contact=adult.name)

	def make_week(self, title: str = "Junior Week", first: int = 30, **values):
		days = {"start_date": add_days(nowdate(), first), "end_date": add_days(nowdate(), first + 5)}
		return make_open_session(title=title, **days, **values)

	def add_adult(self, first_name: str = "Peter", age: int = 41, **values) -> object:
		role = values.pop("household_role", "Adult")
		adult = make_person(first_name, age, **values)
		self.household.append("members", {"member": adult.name, "household_role": role})
		self.household.save()
		return adult

	def change_mother(self, **values) -> None:
		self.mother.reload().update(values)
		self.mother.save()

	def make_order(self, *lines, **values) -> str:
		"""Register each (camp week, person) of *lines* in one order and return its key."""
		key = frappe.generate_hash(length=32)
		for session, person in lines:
			make_registration(session, person, order_key=key, household=self.household.name, **values)
		return key

	def unsubscribe(self, address: str) -> None:
		frappe.get_doc({"doctype": "Email Unsubscribe", "email": address, "global_unsubscribe": 1}).insert()


class TestOrder(SendingTestCase):
	def test_an_order_of_four_lines_sends_one_email(self):
		junior, canoe = self.make_week(), self.make_week("Canoe Trip", 40, capacity=1)
		key = self.make_order((junior, self.anna), (junior, self.ben), (canoe, self.anna), (canoe, self.ben))
		send_order(key)

		[email] = get_queued(self.address)
		self.assertIn("Your registration at", email["subject"])
		for text in ("Hello Ruth", "Junior Week", "Canoe Trip", "Anna Testfamily", "Ben Testfamily"):
			with self.subTest(text=text):
				self.assertIn(text, email["html"])
				self.assertIn(text, email["text"])
		self.assertEqual(email["html"].count("<b>Confirmed</b>"), 3)
		self.assertEqual(email["html"].count("<b>Waitlisted</b>"), 1)
		self.assertIn("The camp writes to you when a place is free".lower(), email["html"].lower())

	def test_the_copy_is_on_the_timeline_of_the_guardian_and_of_each_registration(self):
		week = self.make_week()
		key = self.make_order((week, self.anna), (week, self.ben))
		contact = frappe.get_doc({"doctype": "Contact", "first_name": "Ruth"})
		contact.add_email(self.address, is_primary=True)
		contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		contact.insert()
		send_order(key)

		[copy] = frappe.get_all(
			"Communication", filters={"reference_doctype": "Cmp Person", "reference_name": self.mother.name}
		)
		copy = frappe.get_doc("Communication", copy.name)
		self.assertEqual((copy.recipients, copy.email_template), (self.address, email_templates.CONFIRMED))
		# No Contact, which another app's staff could read.
		self.assertEqual({row.link_doctype for row in copy.timeline_links}, {"Cmp Registration"})
		self.assertEqual(len(copy.timeline_links), 2)
		self.assertFalse(frappe.db.exists("Communication", {"recipients": self.anna.primary_email}))

	def test_each_guardian_gets_one_and_nobody_else(self):
		self.add_adult("Peter", primary_email=self.other_address)
		aunt = self.add_adult("Joan", primary_email=make_address(), household_role="Other Adult")
		week = self.make_week()
		office = make_user("Camp Office")
		with self.set_user(office):
			registration = make_registration(
				week, self.anna, order_key="k" * 32, household=self.household.name
			)
		self.assertEqual(registration.owner, office)
		send_order("k" * 32)

		for address, count in (
			(self.address, 1),
			(self.other_address, 1),
			(aunt.primary_email, 0),
			(self.anna.primary_email, 0),
			(office, 0),
		):
			with self.subTest(address=address):
				self.assertEqual(len(get_queued(address)), count)
		self.assertIn("Hello Peter", get_queued(self.other_address)[0]["html"])

	def test_a_camper_of_eighteen_reads_along_with_the_guardians(self):
		week = self.make_week()
		for address in (None, self.other_address):
			with self.subTest(address=address):
				values = {"birth_date": add_years(nowdate(), -18), "primary_email": address}
				self.anna.reload().update(values).save()
				before = len(get_queued(self.address))
				registration = make_registration(week, self.anna, household=self.household.name)
				self.assertEqual(get_email_problems([get_subject(registration)]), [])
				send_change(registration.name, "Approved")
				self.assertEqual(len(get_queued(self.address)), before + 1)
				registration.delete(force=True, ignore_permissions=True)
		self.assertIn("Hello Anna", get_queued(self.other_address)[0]["html"])

	def test_a_young_parent_reads_their_own(self):
		"""The part in the household decides, and not the age."""
		young = make_person("Lea", 17, primary_email=make_address())
		household = make_household("Young", {young.name: "Adult"})
		send_change(make_registration(self.make_week(), young, household=household.name).name, "Approved")
		self.assertEqual(len(get_queued(young.primary_email)), 1)

	def test_two_parents_with_one_address_get_one_email_about_both(self):
		father = self.add_adult("Peter", primary_email=self.address.upper())
		week = self.make_week()
		send_order(self.make_order((week, self.mother), (week, father), (week, self.anna)))
		[email] = get_queued(self.address)
		for name in ("Ruth Testfamily", "Peter Testfamily", "Anna Testfamily"):
			self.assertIn(name, email["html"])

	def test_only_waitlisted_lines_say_so_in_the_subject(self):
		week = self.make_week(capacity=1)
		make_registration(week, make_person("Carl", 9))
		send_order(self.make_order((week, self.anna), (week, self.ben)))
		[email] = get_queued(self.address)
		self.assertIn("Anna Testfamily and Ben Testfamily: on the waitlist", email["subject"])

	def test_the_note_of_the_camp_week_goes_only_to_those_who_have_a_place(self):
		note = "Bring a towel & a torch.\nArrive by the lake."
		week = self.make_week(capacity=1, confirmation_text=note)
		send_order(self.make_order((week, self.anna)))
		send_order(self.make_order((week, self.ben)))
		first, second = get_queued(self.address)
		self.assertIn("Bring a towel &amp; a torch.<br", first["html"])
		self.assertNotIn("towel", second["html"])

	def test_a_private_answer_note_or_reason_is_in_no_email(self):
		week = self.make_week()
		key = self.make_order((week, self.anna), notes="Has asthma", override_reason="Sick last year")
		send_order(key)
		name = frappe.db.get_value("Cmp Registration", {"order_key": key})
		frappe.get_doc("Cmp Registration", name).cancel("Broke a leg")
		send_change(name, "Cancelled")
		for email in get_queued(self.address):
			for text in ("asthma", "Sick", "leg"):
				self.assertNotIn(text, email["html"] + email["text"])

	def test_a_name_with_html_or_a_placeholder_stays_text(self):
		self.change_mother(first_name="Ruth<b> {{ camp_name }}")
		send_order(self.make_order((self.make_week("{{ 7 * 7 }} <i>Week</i>"), self.anna)))
		[email] = get_queued(self.address)
		self.assertIn("{{ camp_name }}", email["html"])
		self.assertIn("{{ 7 * 7 }} &lt; i&gt;Week&lt; /i&gt;", email["html"])
		self.assertIn("{{ 7 * 7 }} < i>Week< /i>", email["text"])
		self.assertNotIn("<b> {{", email["html"])

	def test_a_confirmation_has_no_unsubscribe_link(self):
		send_order(self.make_order((self.make_week(), self.anna)))
		[email] = get_queued(self.address)
		self.assertNotIn("<!--unsubscribe_url-->", email["html"] + email["text"])

	def test_the_email_comes_from_the_camp(self):
		with self.change_settings("Cmp Settings", camp_name="Pine Lake Camp"):
			send_order(self.make_order((self.make_week(), self.anna)))
		[email] = get_queued(self.address)
		self.assertIn("Pine Lake Camp <", email["sender"])
		self.assertIn("Pine Lake Camp", email["html"])


class TestChange(SendingTestCase):
	def test_each_change_sends_its_own_email(self):
		week = self.make_week()
		for kind, status, words in (
			("Approved", "Confirmed", "Thank you for registering"),
			("Approved", "Waitlisted", "on the waitlist"),
			("Promoted", "Confirmed", "there is a place for Anna Testfamily in Junior Week"),
			("Moved", "Confirmed", "Anna Testfamily is in another camp week now: Junior Week."),
			("Reinstated", "Confirmed", "Anna Testfamily is registered for Junior Week again."),
			("Cancelled", "Cancelled", "The registration of Anna Testfamily for Junior Week is cancelled."),
			("Declined", "Cancelled", "the camp can't take Anna Testfamily in Junior Week."),
		):
			with self.subTest(kind=kind, status=status):
				registration = make_registration(week, self.anna, household=self.household.name)
				registration.db_set("status", status)
				before = len(get_queued(self.address))
				send_change(registration.name, kind)
				emails = get_queued(self.address)[before:]
				self.assertEqual(len(emails), 1)
				self.assertIn(words, emails[0]["text"])
				registration.delete(force=True, ignore_permissions=True)

	def test_the_words_fit_the_status(self):
		for kind, status, words in (
			("Promoted", "Pending", "no longer on the waitlist for Junior Week. The camp looks at"),
			("Reinstated", "Waitlisted", "Anna Testfamily is on the waitlist for Junior Week again."),
			(
				"Reinstated",
				"Pending",
				"The camp looks at the registration of Anna Testfamily for Junior Week again.",
			),
		):
			with self.subTest(kind=kind, status=status):
				registration = make_registration(self.make_week(), self.anna, household=self.household.name)
				registration.db_set("status", status)
				send_change(registration.name, kind)
				email = get_queued(self.address)[-1]
				self.assertIn(words, email["text"])
				self.assertNotIn("Good news", email["text"])
				self.assertNotIn("is registered", email["text"])
				registration.delete(force=True, ignore_permissions=True)

	def test_each_email_leads_back_to_the_registrations(self):
		template = frappe.get_doc("Email Template", email_templates.CONFIRMED)
		template.update({"response": "<p>Our own words</p>{{ registrations }}"}).save()
		registration = make_registration(self.make_week(), self.anna, household=self.household.name)
		send_change(registration.name, "Approved")
		send_change(registration.name, "Promoted")
		address = get_url("/camp", allow_header_override=False)
		for email in get_queued(self.address):
			self.assertIn(f'<a href="{address}"', email["html"])
			self.assertIn(f"See your registrations ({address})", email["text"])

	def test_a_change_that_is_over_says_nothing(self):
		registration = make_registration(self.make_week(), self.anna, household=self.household.name)
		send_change(registration.name, "Cancelled")
		registration.db_set("status", "Cancelled")
		send_change(registration.name, "Promoted")
		send_change("CREG-none", "Promoted")
		self.assertEqual(get_queued(self.address), [])


class TestSendAgain(SendingTestCase):
	def test_the_office_sends_the_order_once_more(self):
		week = self.make_week()
		key = self.make_order((week, self.anna), (week, self.ben))
		send_order(key)
		registration = frappe.get_doc("Cmp Registration", {"order_key": key})
		with self.set_user(make_user("Camp Office")):
			self.assertEqual(registration.send_confirmation(), [self.address])
		first, second = get_queued(self.address)
		self.assertEqual(first["text"], second["text"])

	def test_who_may_not_change_registrations_sends_nothing(self):
		registration = make_registration(self.make_week(), self.anna, household=self.household.name)
		for profile in ("Camp Nurse", "Camp Family"):
			with self.set_user(make_user(profile)):
				self.assertRaises(frappe.PermissionError, registration.send_confirmation)
		self.assertEqual(get_queued(self.address), [])

	def test_it_is_refused_when_it_reaches_nobody(self):
		registration = make_registration(self.make_week(), self.anna, household=self.household.name)
		self.change_mother(primary_email=None)
		self.assertRaisesRegex(
			frappe.ValidationError, "Ruth Testfamily: no email address", registration.send_confirmation
		)
		registration.db_set("status", "Cancelled")
		self.assertRaisesRegex(frappe.ValidationError, "cancelled", registration.send_confirmation)


class TestEmailProblems(SendingTestCase):
	def get_problems(self, doc) -> list[str]:
		doc.run_method("onload")
		return doc.get("__onload").email_problems

	def test_the_household_and_the_registration_say_whom_no_email_reaches(self):
		registration = make_registration(self.make_week(), self.anna, household=self.household.name)
		self.assertEqual(self.get_problems(registration), [])

		self.add_adult("Peter")
		self.unsubscribe(self.address)
		for doc in (registration, self.household):
			with self.subTest(doctype=doc.doctype):
				self.assertEqual(
					sorted(self.get_problems(doc)),
					[
						"Peter Testfamily: no email address",
						"Ruth Testfamily: Email blocked by a site-wide unsubscribe",
					],
				)
		send_order(self.make_order((self.make_week("Teen Week", 40), self.anna)))
		self.assertEqual(get_queued(self.address), [])

	def test_a_child_without_a_guardian_has_nobody(self):
		registration = make_registration(self.make_week(), make_person("Carl", 9))
		self.assertEqual(
			self.get_problems(registration),
			["No adult gets the emails about this. Add a guardian to the household."],
		)


class TestTemplates(SendingTestCase):
	def test_the_words_of_the_camp_stay_after_a_migrate(self):
		template = frappe.get_doc("Email Template", email_templates.CONFIRMED)
		template.update(
			{"subject": "Welcome, {{ first_name }}", "response": "<p>Our own {{ registrations }}</p>"}
		)
		template.save()
		frappe.delete_doc("Email Template", email_templates.PROMOTED)
		insert_starter_templates()

		send_order(self.make_order((self.make_week(), self.anna)))
		[email] = get_queued(self.address)
		self.assertEqual(email["subject"], "Welcome, Ruth")
		self.assertIn("Our own", email["text"])
		self.assertTrue(frappe.db.exists("Email Template", email_templates.PROMOTED))

	def test_an_unknown_placeholder_is_refused_on_save(self):
		for name, field, text in (
			(email_templates.CONFIRMED, "subject", "Hello {{ frist_name }}"),
			(email_templates.CONFIRMED, "response", "{{ change }}"),
			(email_templates.WAITLISTED, "response", "{{ frappe.db.get_value('User', 'Administrator') }}"),
			(email_templates.CHANGED, "response", "{{ first_name | no_such_filter }}"),
			(email_templates.CHANGED, "response", "{{ first_name.__class__.__mro__ }}"),
			(email_templates.PROMOTED, "response", "{% if first_name %}"),
			(email_templates.PROMOTED, "response", "{{ '%(nick_name)s' % {} }}"),
		):
			with self.subTest(text=text):
				template = frappe.get_doc("Email Template", name)
				template.set(field, text)
				self.assertRaises(frappe.ValidationError, template.save)
		frappe.get_doc(
			{"doctype": "Email Template", "name": "Other App", "subject": "{{ x }}", "response": "{{ y }}"}
		).insert()

	def test_a_deleted_template_sends_the_first_words(self):
		frappe.delete_doc("Email Template", email_templates.CONFIRMED)
		send_order(self.make_order((self.make_week(), self.anna)))
		self.assertIn("Thank you for registering", get_queued(self.address)[0]["text"])
