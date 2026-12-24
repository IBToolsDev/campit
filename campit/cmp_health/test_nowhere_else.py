# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A day of the nurse leaves nothing that she typed in a log that others read, also when Campit itself fails."""

from inspect import signature
from unittest.mock import patch

import frappe
from frappe.model.document import Document

from campit.cmp_health.arrivals import get_arrivals
from campit.cmp_health.as_needed import get_as_needed, get_camper, record_as_needed
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.doctype.cmp_medication_dose.cmp_medication_dose import MISSED, REFUSED
from campit.cmp_health.med_pass import correct_dose, get_pass, record_dose
from campit.cmp_health.medicines import accept, add_medicine, count_again, give_back, refuse_medicine, stop
from campit.cmp_health.test_visits import VisitTestCase
from campit.cmp_health.visits import get_person, get_visits, save_visit
from campit.sealed import SealedError
from campit.tests.clock import at
from campit.tests.test_who_reads_sealed_data import LOGS, to_text

WORD = "Zyxomil"


class TestNowhereElse(VisitTestCase):
	def get_day(self) -> dict:
		"""{name: (method, arguments)} of a day, in the order in which it goes, with WORD in each text."""
		row, other = (make_medication(self.person, medication_name=WORD, dose=dose) for dose in ("1", "2"))
		copy, second = (self.make_copy(count=5, medication_name=f"{WORD} {number}") for number in (1, 2))
		slot = {"day": self.day(0), "pass_time": "Dinner"}
		order = frappe.get_doc({"doctype": "Cmp Standing Order", "medication_name": WORD}).insert().name
		key = frappe.generate_hash(length=20)
		visit = self.add(complaint=WORD)
		first = str(self.moment("18:00"))
		return {
			"arrivals": (get_arrivals, {}),
			"accept": (accept, [self.anna.name, row.name, first, 5, 1, str(row.modified)]),
			"refuse": (refuse_medicine, [self.anna.name, other.name, WORD, str(other.modified)]),
			"add": (
				add_medicine,
				[
					self.anna.name,
					{"medication_name": f"{WORD} 3", "dose": WORD, "is_prn": 1, "prn_instructions": WORD},
					key,
				],
			),
			"pass": (get_pass, {}),
			"dose": (record_dose, {"medication": copy.name, **slot, "status": REFUSED, "reason": WORD}),
			"count": (count_again, [second.name, 3, WORD]),
			"people": (get_as_needed, {}),
			"camper": (get_camper, [self.person]),
			"as needed": (record_as_needed, [self.person, WORD, key, None, order]),
			"visits": (get_visits, {}),
			"person": (get_person, [self.person]),
			"visit": (
				save_visit,
				[
					visit.name,
					None,
					{"treatment": WORD, "outcome": "Other", "parent_contact_notes": WORD},
					None,
					str(visit.modified),
				],
			),
			"stop": (stop, [second.name, WORD]),
			"return": (give_back, {"medication": second.name, "not_returned": WORD}),
		}

	def do(self, method, values: list | dict):
		"""As a request brings it, so that Frappe could write all of it into a log."""
		if isinstance(values, list):
			values = signature(method).bind(*values).arguments
		frappe.local.form_dict = frappe._dict(values)
		return self.nurse_does(method, **values)

	def do_and_fail(self, method, values: list | dict) -> None:
		"""A mistake of the program ends the same request after its work."""
		frappe.db.savepoint("campit_fail")
		mistake = {"side_effect": RuntimeError(WORD)}
		try:
			with (
				patch.object(Document, "run_post_save_methods", **mistake),
				patch("campit.cmp_health.campers.make_access_log", **mistake),
			):
				self.do(method, values)
		except SealedError as error:
			frappe.log_error(title=str(error))
		else:
			self.fail("The mistake did not come")
		frappe.db.rollback(save_point="campit_fail")

	def test_a_day_of_the_nurse(self):
		self.addCleanup(setattr, frappe.local, "form_dict", frappe.local.form_dict)
		self.arrive()
		make_profile(self.person, otc_permission="Yes", conditions=WORD, allergies=WORD, has_allergies="Yes")
		for doctype in LOGS:
			frappe.db.delete(doctype)
		with at(self.moment("18:05")):
			day = self.get_day()
			for name, (method, values) in day.items():
				with self.subTest(name):
					self.do_and_fail(method, values)
					self.do(method, values)
			dose = frappe.get_last_doc("Cmp Medication Dose", {"status": REFUSED})
			self.do(correct_dose, [dose.name, MISSED, None, WORD])

		self.assertEqual(frappe.db.count("Error Log"), len(day))
		self.assertTrue(frappe.db.count("Access Log"))
		for doctype in LOGS:
			with self.subTest(doctype):
				rows = frappe.get_all(doctype, fields=["*"], limit=0)
				# The comment on a medicine is for those who can open the medicine.
				rows = [row for row in rows if row.get("reference_doctype") != "Cmp Medication"]
				self.assertNotIn(WORD, to_text(rows))
