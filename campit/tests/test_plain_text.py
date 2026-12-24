# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a guest or a family types stays text on every page, and reads as they typed it."""

from unittest.mock import patch

import frappe
from bs4 import BeautifulSoup
from frappe.model.document import Document
from frappe.utils import set_request

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.cmp_camp.test_questions import make_form
from campit.groups import save_cabin_notes
from campit.inquiries import make_reservation, send_inquiry
from campit.plain_text import TEXT_FIELDS, keep_plain
from campit.tests.people import make_household, make_person, make_user
from campit.tests.shipped import get_doctypes

SCRIPT = "<img src=x onerror=alert(1)>"
# {what somebody types: what the print shows}
ATTACKS = {
	f"Ann {SCRIPT}": "Ann < img src=x onerror=alert(1)>",
	f'"{SCRIPT}"': '"< img src=x onerror=alert(1)>"',
	"<img src=x onerror=alert(1) alt=": "< img src=x onerror=alert(1) alt=",
	"Ann <svg/onload=alert(1)>": "Ann < svg/onload=alert(1)>",
	"Ann</div><!--": "Ann< /div>< !--",
}
# What people type, and what must come back.
PLAIN = ("Tom & Ann", 'The "Lions"', "D'Arcy", "5 < 6 and 7 > 3", "I <3 camp", "a -> b")


class TestPlainText(RegistrationTestCase):
	def print(self, doc: Document) -> BeautifulSoup:
		"""The print of *doc* as a browser reads it, without the page around it."""
		page = BeautifulSoup(frappe.get_print(doc.doctype, doc.name), "html5lib")
		# Frappe 17 names it print-format-doc.
		return page.select_one(".print-format, .print-format-doc")

	def assert_shown(self, doc: Document, text: str):
		"""The print of *doc* shows *text*, and nobody added an element to it."""
		page = self.print(doc)
		self.assertEqual(page.select("img, [onerror], [onload]"), [])
		self.assertIn(text, " ".join(page.get_text().split()))

	def make_records(self, text: str) -> list[Document]:
		"""A record of each kind in which somebody outside the camp writes, with *text* in it."""
		mother = make_person("Ruth", 40, last_name=text, nickname=text, school_name=text)
		child = make_person("Anna", 10, last_name=text)
		roles = {mother.name: "Adult", child.name: "Child"}
		address = dict.fromkeys(("address_line1", "address_line2", "city", "state", "home_church_name"), text)
		household = make_household(text, roles, primary_contact=mother.name, **address)
		form = make_form([{"label": "Diet", "question_type": "Small Text"}])
		session = make_open_session(question_set=form.name)
		answers = [{"question": "diet", "answer": text}]
		registration = make_registration(
			session, child, household=household.name, roommate_request=text, answers=answers
		)
		church = frappe.get_doc({"doctype": "Cmp Organization", "organization_name": text}).insert()
		group = make_group(session, organization=church.name, cabin_notes=text)
		consent = {"doctype": "Cmp Communication Consent", "person": mother.name, "channel": "Email"}
		consent = frappe.get_doc(
			{**consent, "status": "Given", "method": "Paper Form", "notes": text}
		).insert()
		payment = frappe.new_doc("Cmp Payment")
		texts = dict.fromkeys(("payer_name", "transaction_reference", "notes"), text)
		payment.save_by_code(
			household=household.name, amount=300, payment_method="Check", status="Paid", **texts
		)
		return [mother, child, household, registration, church, group, consent, payment]

	def test_no_print_holds_a_script(self):
		for text, shown in ATTACKS.items():
			for doc in self.make_records(text):
				with self.subTest(text, doctype=doc.doctype):
					self.assert_shown(doc, shown)

	def test_no_print_of_an_inquiry_holds_a_script(self):
		set_request(method="POST", path="/")
		self.addCleanup(delattr, frappe.local, "request")
		for text, shown in ATTACKS.items():
			before = set(frappe.get_all("Cmp Form Response", pluck="name"))
			answers = {"organization": text, "phone": "555-0100", "group_size": "12", "notes": text}
			frappe.local.request_ip = frappe.generate_hash(length=10)
			with self.set_user("Guest"), patch.object(frappe, "enqueue"):
				send_inquiry("Peter Church", f"{frappe.generate_hash(length=8)}@example.com", answers)
			[name] = set(frappe.get_all("Cmp Form Response", pluck="name")) - before
			response = frappe.get_doc("Cmp Form Response", name)
			group = frappe.get_doc(
				"Cmp Group Reservation", make_reservation(response, make_open_session().name, 5)
			)
			church = frappe.get_doc("Cmp Organization", group.organization)
			for doc in (response, group, church):
				with self.subTest(text, doctype=doc.doctype):
					self.assert_shown(doc, shown)

	def test_what_people_type_comes_back_as_it_was(self):
		for text in PLAIN:
			for doc in self.make_records(text):
				with self.subTest(text, doctype=doc.doctype):
					rows = frappe.get_doc(doc.doctype, doc.name).as_dict()
					self.assertIn(text, [*rows.values(), *(row.answer for row in rows.get("answers", []))])
					self.assert_shown(doc, text)

	def test_every_doctype_of_campit_is_covered(self):
		self.assertIn("campit.plain_text.keep_plain", frappe.get_hooks("doc_events")["*"]["validate"])
		for doctype in get_doctypes():
			with self.subTest(doctype):
				doc = frappe.new_doc(doctype)
				fields = [field.fieldname for field in doc.meta.fields if field.fieldtype in TEXT_FIELDS]
				doc.update(dict.fromkeys(fields, SCRIPT))
				keep_plain(doc)
				self.assertEqual([field for field in fields if doc.get(field) == SCRIPT], [])

	def test_a_second_save_changes_nothing(self):
		doc = frappe.new_doc("Cmp Household", family_name="<b>Smith</b> & <3")
		for _save in range(2):
			keep_plain(doc)
			self.assertEqual(doc.family_name, "< b>Smith< /b> & <3")

	def test_the_formatted_text_of_a_message_and_other_apps_keep_their_html(self):
		message = frappe.new_doc("Cmp Message", message="<p>Hello</p>", subject="<p>Hello</p>")
		keep_plain(message)
		self.assertEqual((message.message, message.subject), ("<p>Hello</p>", "< p>Hello< /p>"))
		note = frappe.new_doc("Note", title="<b>Mine</b>")
		keep_plain(note)
		self.assertEqual(note.title, "<b>Mine</b>")
