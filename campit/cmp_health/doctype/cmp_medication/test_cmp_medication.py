# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.tests import IntegrationTestCase

from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication
from campit.tests.people import make_person


class TestMedication(IntegrationTestCase):
	def test_a_medicine_needs_a_time(self):
		person = make_person("Anna", 10).name
		with self.assertRaisesRegex(frappe.ValidationError, "when this medicine is given"):
			make_medication(person, at_dinner=0)
		for time in (
			{"at_bedtime": 1},
			{"other_time": "00:00:00"},
			{"is_prn": 1, "prn_instructions": "Hives"},
		):
			with self.subTest(time):
				make_medication(person, **{"at_dinner": 0, **time})

	def test_when_it_is_needed_goes_with_the_tick(self):
		medication = make_medication(make_person("Anna", 10).name, is_prn=1, prn_instructions="Hives")
		medication.update({"is_prn": 0}).save()
		self.assertIsNone(medication.prn_instructions)
