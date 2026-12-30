# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a family signed stays as it is, whoever tries to change it and however."""

import json
from html import unescape
from unittest.mock import patch

import frappe
from frappe.client import bulk_update, insert, set_value
from frappe.desk.form.save import savedocs
from frappe.utils import add_days, now_datetime, nowdate, strip_html
from frappe.website.doctype.personal_data_download_request.personal_data_download_request import (
	get_user_data,
)

from campit.cmp_camp.doctype.cmp_form_response.cmp_form_response import FIELDS_OF_A_REQUEST, PROOF_FIELDS
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.required_forms import (
	add_response,
	delete_response,
	forget_names,
	get_form_state,
	receive_on_paper,
)
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_required_forms import FormTestCase
from campit.tests.logs import get_rows
from campit.tests.people import forget_user, make_user
from campit.tests.test_photos import get_picture

SIGNATURE = {
	"signer_name": "Anna Smith",
	"agreed": 1,
	"signed_ip": "192.0.2.7",
	"agreement_version": 1,
	"agreement_text": '<p>Ben &amp; his "friends" may swim at <a href="https://example.com" rel="noopener noreferrer">the lake</a>.</p>',
}
LAYOUT = ("Section Break", "Column Break")
# What the office could try, one field at a time.
CHANGES = {
	"question_set": None,
	"kind": "Form",
	"subject": None,
	"registration": None,
	"event": None,
	"person": None,
	"full_name": "Somebody Else",
	"first_name": "Somebody",
	"email": "else@example.com",
	"valid_until": "2099-01-01",
	"signer_name": "Somebody Else",
	"agreed": 0,
	"signed_on": "2020-01-01 10:00:00",
	"signed_ip": "192.0.2.8",
	"agreement_version": 2,
	"agreement_text": "<p>Something else.</p>",
	"received_on_paper": 1,
	"received_by": "Administrator",
	"send_key": "another-key-of-the-form",
	"application": None,
	"relationship": "Brother",
	"requested_on": "2020-01-01 10:00:00",
	"reminded_on": "2020-01-01",
	"status": "Requested",
}


class ResponseTestCase(FormTestCase):
	def setUp(self):
		super().setUp()
		self.waiver = make_waiver(questions=[{"label": "Swims", "question_type": "Check"}])
		self.signed = frappe.get_doc(
			"Cmp Form Response",
			add_response(
				self.waiver,
				self.registration,
				person=self.anna,
				signed_on=now_datetime(),
				answers=[{"question": "swims", "answer": "1"}],
				**SIGNATURE,
			),
		)
		self.office = make_user("Camp Office")
		self.later = self.register_for(add_days(nowdate(), 90))

	def get_stored(self) -> dict:
		stored = frappe.get_doc("Cmp Form Response", self.signed.name).as_dict(no_nulls=True)
		ignored = ("modified", "modified_by", "status", "correction_note")
		answers = [(row.question, row.answer) for row in stored.pop("answers")]
		return {
			**{field: value for field, value in stored.items() if field not in ignored},
			"answers": answers,
		}

	def patch_flags(self, **flags):
		return patch.dict(frappe.flags, flags)

	def assert_unchanged(self, before: dict, method, *args, **kwargs):
		"""*method* is refused for the office, and nothing of the response is another one."""
		frappe.db.savepoint("campit_try")
		with self.assertRaises(frappe.CannotChangeConstantError):
			self.call(self.office, method, *args, **kwargs)
		frappe.db.rollback(save_point="campit_try")
		self.assertEqual(self.get_stored(), before)


class TestSignedResponse(ResponseTestCase):
	def test_it_keeps_what_the_family_signed(self):
		self.assertEqual(self.signed.agreement_text, SIGNATURE["agreement_text"])
		self.assertEqual((self.signed.kind, self.signed.full_name), ("Waiver", "Ben Testfamily"))

	def test_a_new_field_is_fixed_too(self):
		"""Or it joins the few that the office changes after the family has sent the form."""
		fields = frappe.get_meta("Cmp Form Response").fields
		self.assertEqual(
			{field.fieldname for field in fields if not (field.set_only_once or field.fieldtype in LAYOUT)},
			{
				*("status", "correction_note", "received_on", "paper_scan", "group_reservation"),
				# The controller guards these (`check_changes`): see test_hiring.py and test_references.py.
				*("stage", *FIELDS_OF_A_REQUEST),
			},
		)

	def test_no_field_can_be_changed_in_the_office_or_through_the_api(self):
		before = self.get_stored()
		for field, value in CHANGES.items():
			value = value or self.make_other(field)
			with self.subTest(field):
				self.assert_unchanged(before, set_value, "Cmp Form Response", self.signed.name, field, value)
				doc = {**self.signed.as_dict(), field: value}
				self.assert_unchanged(before, savedocs, frappe.as_json(doc), "Save")

	def make_other(self, field: str) -> str:
		"""Another record for a link."""
		if field == "question_set":
			return make_waiver().name
		if field in ("subject", "person"):
			return self.ruth
		if field == "application":
			return self.signed.name
		return self.later.name if field == "registration" else self.later.event

	def test_no_answer_can_be_changed_added_or_taken_out(self):
		before, [row] = self.get_stored(), self.signed.answers
		self.assert_unchanged(before, set_value, "Cmp Answer", row.name, "answer", "No")
		self.assert_unchanged(before, insert, {**row.as_dict(), "name": None, "answer": "No"})
		for answers in ([], [{**row.as_dict(), "answer": "No"}]):
			doc = {**self.signed.as_dict(), "answers": answers}
			self.assert_unchanged(before, savedocs, frappe.as_json(doc), "Save")

		# What `PUT /api/resource/Cmp Answer/<name>` does.
		row = frappe.get_doc("Cmp Answer", row.name, for_update=True)
		row.answer = "No"
		with self.assertRaisesRegex(frappe.ValidationError, "together with its form"):
			self.call(self.office, row.save)
		self.assertEqual(self.get_stored(), before)

	def test_a_bulk_update_leaves_it_as_it_is(self):
		before = self.get_stored()
		change = {
			"doctype": "Cmp Form Response",
			"docname": self.signed.name,
			"agreement_text": "Something else",
			"flags": {"set_by_code": 1},
		}
		failed = self.call(self.office, bulk_update, json.dumps([change]))["failed_docs"]
		self.assertEqual(len(failed), 1)
		self.assertEqual(self.get_stored(), before)

	def test_a_new_text_of_the_form_changes_no_signature(self):
		before = self.get_stored()
		self.waiver.reload().update({"body": "<p>A new text.</p>", "title": "New Title"}).save()
		self.assertEqual(self.waiver.version, 2)
		self.assertEqual(self.get_stored(), before)
		self.assertEqual(self.get_state(), "Done")

	def test_the_office_sets_only_the_status_and_the_note(self):
		before = self.get_stored()
		values = {"status": "Needs Correction", "correction_note": "Your full name, please."}
		self.call(self.office, set_value, "Cmp Form Response", self.signed.name, values)
		self.assertEqual(self.get_state(), "Needs Correction")
		# The day of a paper stays empty, because this one came through the camp app.
		self.call(self.office, set_value, "Cmp Form Response", self.signed.name, "received_on", nowdate())
		self.assertEqual(self.get_stored(), before)

		# Only an application has a stage.
		for value in ("Hired", "Withdrawn"):
			with self.subTest(value), self.assertRaisesRegex(frappe.ValidationError, "sent in the camp app"):
				self.call(self.office, set_value, "Cmp Form Response", self.signed.name, "stage", value)

	def test_an_import_changes_nothing(self):
		"""Frappe imports no responses, and refuses the same changes where a site allows it."""
		before = self.get_stored()
		data_import = {"doctype": "Data Import", "reference_doctype": "Cmp Form Response"}
		with self.assertRaisesRegex(frappe.ValidationError, "not allowed"):
			frappe.get_doc({**data_import, "import_type": "Update Existing Records"}).insert()

		self.enterContext(self.patch_flags(in_import=True))
		self.signed.signer_name = "Somebody Else"
		self.assert_unchanged(before, self.signed.save)

	def test_nobody_in_the_office_deletes_it_from_the_menu(self):
		"""Frappe would keep a copy with everything in it."""
		self.assertFalse(frappe.has_permission("Cmp Form Response", "delete", user=self.office))


class TestDeleteResponse(ResponseTestCase):
	def test_a_camp_manager_deletes_an_old_waiver_for_good(self):
		file = {"doctype": "File", "file_name": "slip.jpg", "content": get_picture(), "is_private": 1}
		attached = {"attached_to_doctype": "Cmp Form Response", "attached_to_name": self.signed.name}
		file = frappe.get_doc({**file, **attached}).insert()

		self.call(self.office, delete_response, self.signed.name)
		for doctype, filters in {
			"Cmp Form Response": {"name": self.signed.name},
			"Cmp Answer": {"parent": self.signed.name},
			"File": {"name": file.name},
			"Deleted Document": {"deleted_name": ("in", (self.signed.name, file.name))},
		}.items():
			with self.subTest(doctype):
				self.assertFalse(frappe.db.exists(doctype, filters))
		self.assertEqual(self.get_state(), "Missing")

		[log] = get_rows("Access Log", {"user": self.office})
		self.assertEqual(log.method, "Delete Form")
		self.assertEqual(log.reference_document, self.signed.name)
		self.assertIn(self.ben, log.filters)
		self.assertNotIn("Smith", frappe.as_json(log))

	def test_only_a_camp_manager_deletes_one(self):
		for profile in ("Camp Family", "Camp Nurse", "Camp Counselor", "Camp Treasurer"):
			with self.subTest(profile), self.assertRaises(frappe.PermissionError):
				self.call(make_user(profile), delete_response, self.signed.name)
		self.assertTrue(frappe.db.exists("Cmp Form Response", self.signed.name))


class TestResponseOfTheOffice(ResponseTestCase):
	def test_it_proves_nothing(self):
		"""Typed in, copied or sent through the API, also with the flag of the code in it."""
		values = {field: value for field, value in self.signed.as_dict().items() if field != "name"}
		values |= {"received_on_paper": 1, "flags": {"set_by_code": 1}, "answers": []}
		copied = frappe.copy_doc(self.signed)
		for response in (
			lambda: insert(values),
			lambda: savedocs(frappe.as_json({**values, "__islocal": 1, "name": "new-1"}), "Save"),
			copied.insert,
			lambda: self.insert_by_import(values),
		):
			frappe.db.delete("Cmp Form Response", {"name": ("!=", self.signed.name)})
			self.call(self.office, response)
			[stored] = frappe.get_all(
				"Cmp Form Response", {"name": ("!=", self.signed.name)}, ["kind", *PROOF_FIELDS]
			)
			self.assertEqual(stored.pop("kind"), "Waiver")
			self.assertFalse(any(stored.values()), stored)

	def insert_by_import(self, values: dict):
		with self.patch_flags(in_import=True):
			frappe.get_doc(values).insert()

	def test_a_paper_keeps_its_day_and_scan_and_nothing_else_changes(self):
		scan = {"doctype": "File", "file_name": "scan.jpg", "content": get_picture(), "is_private": 1}
		scan = self.call(self.office, lambda: frappe.get_doc(scan).insert())
		later = self.register_for("2040-10-02")
		name = self.call(
			self.office, receive_on_paper, self.waiver.name, later.name, nowdate(), scan.file_url
		)
		attached = {"file_url": scan.file_url, "attached_to_name": name, "attached_to_field": "paper_scan"}
		self.assertTrue(frappe.db.exists("File", attached))

		day = add_days(nowdate(), -3)
		self.call(self.office, set_value, "Cmp Form Response", name, "received_on", day)
		self.assertEqual(str(frappe.db.get_value("Cmp Form Response", name, "received_on")), day)
		for field, value in {"received_by": "Administrator", "valid_until": "2099-01-01"}.items():
			with self.subTest(field), self.assertRaises(frappe.CannotChangeConstantError):
				set_value("Cmp Form Response", name, field, value)
		with self.assertRaisesRegex(frappe.ValidationError, "is public"):
			set_value("Cmp Form Response", name, "paper_scan", "/files/scan.jpg")


class TestPrintedForm(ResponseTestCase):
	def print(self, name: str) -> str:
		"""The words of the printed form *name*, one space between them."""
		html = self.call(self.office, frappe.get_print, "Cmp Form Response", name, "Camp Signed Form")
		self.assertNotIn("<b>Ruth", html)
		body = html[html.index('<div class="camp-signed">') :]
		return " ".join(unescape(strip_html(body.replace("<", " <"))).split())

	def test_it_shows_the_text_and_the_signature_of_that_day(self):
		self.waiver.reload().update({"body": "<p>A new text.</p>"}).save()
		printed = self.print(self.signed.name)
		for words in (
			self.waiver.title,
			"For Ben Testfamily",
			"Junior Week",
			'Ben & his "friends" may swim at',
			"Swims Yes",
			"Signed By Anna Smith",
			"Version of the Text 1",
			"192.0.2.7",
			self.signed.get_formatted("signed_on"),
			self.signed.name,
		):
			with self.subTest(words):
				self.assertIn(words, printed)
		self.assertNotIn("A new text", printed)
		self.assertNotIn("Received", printed)

	def test_typed_words_are_no_code_and_a_file_shows_its_name(self):
		slip = {"doctype": "File", "file_name": "slip.jpg", "content": get_picture(), "is_private": 1}
		slip = frappe.get_doc(slip).insert()
		form = make_form([{"label": "Name <b>Ruth</b>"}, {"label": "Slip", "question_type": "Attach"}])
		answers = [
			{"question": form.questions[0].fieldname, "answer": "<b>Ruth</b>"},
			{"question": "slip", "answer": slip.file_url},
		]
		printed = self.print(add_response(form, self.registration, answers=answers))
		self.assertIn(f"Slip {slip.file_url.removeprefix('/private/files/')}", printed)
		self.assertIn("Name < b>Ruth< /b> < b>Ruth< /b>", printed)

	def test_a_paper_has_no_signature_of_the_camp_app(self):
		name = receive_on_paper(self.waiver.name, self.register_for("2040-10-02").name, nowdate())
		printed = self.print(name)
		self.assertIn("Received on Paper", printed)
		self.assertNotIn("Signed", printed)

	def test_only_the_office_prints_it(self):
		for profile in ("Camp Family", "Camp Nurse", "Camp Counselor"):
			with self.subTest(profile), self.assertRaises(frappe.PermissionError):
				self.call(make_user(profile), frappe.get_print, "Cmp Form Response", self.signed.name)


class TestDataRequest(ResponseTestCase):
	def test_a_parent_gets_and_loses_only_their_own_signatures(self):
		neighbor = get_user_data(self.neighbor)
		self.assertNotIn(self.signed.name, neighbor)
		self.assertIn(self.signed.name, get_user_data(self.parent))

		fields = set(frappe.get_meta("Cmp Form Response").get_valid_columns())
		for row in frappe.get_hooks("user_data_fields"):
			if row["doctype"] == "Cmp Form Response":
				self.assertLessEqual(set(row["redact_fields"]), fields)

	def test_a_signature_stays_when_the_parent_is_forgotten(self):
		"""A camp may have to show it for years. A form without one loses the name."""
		form = make_form([{"label": "Shirt"}], kind="Form", needed_for="Every Camper")
		answers = [{"question": "shirt", "answer": "Small"}]
		plain = add_response(form, self.registration, person=self.anna, answers=answers)
		before = self.get_stored()

		forget_user(self.parent)
		self.assertEqual(frappe.db.get_value("Cmp Person", self.anna, "last_name"), "[REDACTED]")
		self.assertEqual(self.get_stored(), before)
		self.assertEqual(before["signer_name"], "Anna Smith")
		self.assertIsNone(frappe.db.get_value("Cmp Form Response", plain, "full_name"))

	def test_the_name_goes_when_the_user_keeps_a_random_id(self):
		"""Frappe 17 renames only a user whose ID is an email address."""
		plain = add_response(
			make_form([{"label": "Shirt"}], kind="Form"), self.registration, person=self.anna
		)
		before = self.get_stored()

		forget_names(frappe._dict(name="deleted-user", status="Deleted", user=self.parent))
		self.assertIsNone(frappe.db.get_value("Cmp Form Response", plain, "full_name"))
		self.assertEqual(self.get_stored(), before)
