# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The patch that marks the staff registrations of a site that had them before Add Staff."""

import frappe

from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	RegistrationTestCase,
	make_open_session,
	make_registration,
)
from campit.patches.mark_staff import execute
from campit.tests.people import make_household, make_person


class TestMarkStaff(RegistrationTestCase):
	def test_only_staff_selections_are_marked_and_adults_stand_for_themselves(self):
		ruth, noah, joel = make_person("Ruth", 40), make_person("Noah", 20), make_person("Joel", 16)
		roles = {ruth.name: ADULT, noah.name: CHILD, joel.name: CHILD}
		make_household("Testfamily", roles, primary_contact=ruth.name)
		week = make_open_session(
			selections=[{"selection": "Camper"}, {"selection": "Counselor", "is_staff": 1}]
		)
		other = make_open_session(selections=[{"selection": "Counselor"}])
		places = [
			make_registration(week, noah, selection="Counselor"),
			make_registration(week, joel, selection="Counselor"),
			make_registration(week, make_person("Anna", 10)),
			make_registration(other, make_person("Ben", 10)),
		]
		for place in places[:2]:
			place.db_set({"is_staff": 0, "person": ruth.name, "registrant_name": ruth.full_name})

		execute()
		self.assertEqual([place.reload().is_staff for place in places], [1, 1, 0, 0])
		self.assertEqual([place.person for place in places[:2]], [noah.name, ruth.name])
		self.assertEqual(places[0].registrant_name, noah.full_name)
