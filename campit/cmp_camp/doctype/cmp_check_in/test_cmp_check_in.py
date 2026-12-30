# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Nobody but the camp app writes a check-in, whatever their role is."""

from unittest.mock import DEFAULT, MagicMock, patch

import frappe
from frappe import client
from frappe.core.doctype.data_import.importer import Importer
from frappe.desk import reportview
from frappe.desk.doctype.bulk_update.bulk_update import submit_cancel_or_update_docs
from frappe.desk.form.save import savedocs
from frappe.model.document import Document
from frappe.model.rename_doc import rename_doc
from frappe.utils import now_datetime

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.tests.people import make_person, make_user
from campit.tests.reads import request

CHECK_IN = "Cmp Check In"


def make_check_in(registration: Document, **values) -> Document:
	"""*registration* arrived now, as campit/arrive.py stores it."""
	check_in = {
		"doctype": CHECK_IN,
		"registration": registration.name,
		"person": registration.attendee,
		"event": registration.event,
		"cabin": registration.cabin,
		"is_staff": registration.is_staff,
		"arrived_on": now_datetime(),
		**values,
	}
	check_in = frappe.get_doc(check_in)
	check_in.save_by_code()
	return check_in


class TestCheckInByHand(RegistrationTestCase):
	def setUp(self):
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		self.session = make_open_session()
		self.registration = make_registration(self.session, make_person("Anna", 10))
		self.check_in = make_check_in(self.registration)
		self.name = self.check_in.name
		self.users = {
			"Administrator": "Administrator",
			"office": make_user("Camp Office"),
			"director": make_user("Camp Director"),
			"gate": make_user("Camp Gate Volunteer"),
		}

	def get_new(self) -> dict:
		values = {**self.check_in.as_dict(), "name": None, "client_key": None, "status": RELEASED}
		values.update(name="new-cmp-check-in-1", __islocal=1)
		return {**values, "flags": {"set_by_code": True}, "set_by_code": 1}

	def get_writes(self) -> dict:
		"""{way: call} for each way of a browser to make, change or delete a check-in."""
		new, name = self.get_new(), self.name
		changed = {**self.check_in.as_dict(), "status": RELEASED, "flags": {"set_by_code": True}}
		stored = f"/resource/{CHECK_IN}/{name}"
		document = f"/v2/document/{CHECK_IN}"
		return {
			"form, new": lambda: savedocs(frappe.as_json(new), "Save"),
			"form": lambda: savedocs(frappe.as_json(changed), "Save"),
			"client.insert": lambda: client.insert(new),
			"client.insert_many": lambda: client.insert_many([new]),
			"client.save": lambda: client.save(changed),
			"client.set_value": lambda: client.set_value(CHECK_IN, name, "status", RELEASED),
			"client.bulk_update": lambda: self.bulk_update(),
			"client.delete": lambda: client.delete(CHECK_IN, name),
			"rename": lambda: rename_doc(CHECK_IN, name, "CCIN-X"),
			"list, delete": lambda: self.delete_from_list(),
			"list, edit": lambda: self.refuse_failed(
				submit_cancel_or_update_docs(CHECK_IN, [name], "update", {"status": RELEASED})
			),
			"API, new": lambda: request("POST", f"/resource/{CHECK_IN}", **new),
			"API": lambda: request("PUT", stored, status=RELEASED),
			"API, delete": lambda: request("DELETE", stored),
			"API v2, new": lambda: request("POST", document, **new),
			"API v2": lambda: request("PATCH", f"{document}/{name}", status=RELEASED),
			"API v2, delete": lambda: request("DELETE", f"{document}/{name}"),
		}

	def bulk_update(self):
		row = {"doctype": CHECK_IN, "docname": self.name, "status": RELEASED}
		self.refuse_failed(client.bulk_update(frappe.as_json([row]))["failed_docs"])

	def delete_from_list(self):
		frappe.local.form_dict = frappe._dict(items=frappe.as_json([self.name]), doctype=CHECK_IN)
		reportview.delete_items()
		self.refuse_failed(frappe.db.exists(CHECK_IN, self.name))

	def refuse_failed(self, failed):
		"""These ways go on after a refusal."""
		if failed:
			raise frappe.PermissionError

	def get_rows(self) -> list:
		fields = ["name", "status", "collected_at", "modified"]
		return frappe.get_all(CHECK_IN, {"person": self.registration.attendee}, fields)

	def test_nobody_writes_one_by_hand(self):
		before = self.get_rows()
		for who, user in self.users.items():
			for way, write in self.get_writes().items():
				# The list ends its transaction after each record.
				ends = patch.multiple(frappe.db, commit=DEFAULT, rollback=DEFAULT)
				with self.subTest(who, way=way), self.set_user(user), ends:
					frappe.db.savepoint("by_hand")
					with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
						write()
					self.assertEqual(self.get_rows(), before)
				frappe.db.rollback(save_point="by_hand")
				frappe.clear_messages()

	def test_no_import_takes_one(self):
		self.assertFalse(frappe.get_meta(CHECK_IN).allow_import)
		data_import = frappe.get_doc(
			{"doctype": "Data Import", "reference_doctype": CHECK_IN, "import_type": "Insert New Records"}
		)
		self.assertRaises(frappe.ValidationError, data_import.insert)
		importer = MagicMock(doctype=CHECK_IN, _uses_tree_aliases=False)
		row = frappe._dict(self.get_new(), name=None)
		self.assertRaises(frappe.PermissionError, Importer.insert_record, importer, row)

	def test_the_office_and_child_safety_read_it(self):
		self.assertEqual(self.check_in.reload().status, ON_SITE)
		readers = {"Camp Manager", "Camp Safeguarding"}
		rows = frappe.get_meta(CHECK_IN).permissions
		self.assertEqual({row.role for row in rows if row.read}, readers)
		self.assertFalse([row.role for row in rows if row.write or row.create or row.delete or row.share])
