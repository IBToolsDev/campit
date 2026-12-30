# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What Home says about the way home: who reads the day code and until when, and the group that travels together."""

import frappe
from frappe.utils import nowdate

from campit.arrive import undo
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import RELEASED
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.on_site import CHECK_IN
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_staff.duty import GATE
from campit.home import get_home, get_pass
from campit.tests.clock import at
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_arrive import GateTestCase


class TestWayHome(GateTestCase):
	"""Ben and Mia are registered for a day camp. Both parents have a login."""

	def setUp(self):
		super().setUp()
		self.set_switch("security_codes", 1)
		self.camp = self.make_day_camp()
		for registration in (self.bens, self.mias):
			registration.db_set("status", "Cancelled")
		self.bens, self.mias = self.register(self.ben, self.camp), self.register(self.mia, self.camp)
		self.parents = [self.make_login(person) for person in (self.lea, self.dan)]

	def make_login(self, person) -> str:
		user = make_user("Camp Family")
		person.db_set("user", user)
		return user

	def read(self, user: str, key: str = "pickup_code") -> dict:
		"""{first name: what the card says}, and the pass says the same."""
		cards = [card for card in self.call(user, get_home)["cards"] if card["status"] == "Confirmed"]
		for card in cards:
			self.assertEqual(self.call(user, get_pass, card["registration"])[key], card[key])
		return {card["attendee_name"].split()[0]: card[key] for card in cards}

	def test_the_parents_read_the_code_while_the_child_is_here(self):
		self.assertEqual(self.read(self.parents[0]), {"Ben": None, "Mia": None})
		[row] = self.arrive(self.bens)["arrived"]
		for parent in self.parents:
			self.assertEqual(self.read(parent), {"Ben": row["code"], "Mia": None})
		[mias] = self.arrive(self.mias)["arrived"]
		self.assertEqual(self.read(self.parents[0]), {"Ben": row["code"], "Mia": row["code"]})
		self.call(self.users[GATE], undo, mias["check_in"], "Not Mia")
		frappe.get_doc(CHECK_IN, row["check_in"]).save_by_code(
			status=RELEASED, collected_at=f"{nowdate()} 12:30:00"
		)
		self.assertEqual(self.read(self.parents[0]), {"Ben": None, "Mia": None})

	def test_a_code_of_yesterday_is_gone(self):
		self.arrive(self.bens)
		with at(f"{self.day(1)} 07:00"):
			self.assertEqual(self.read(self.parents[0]), {"Ben": None, "Mia": None})

	def test_nobody_whom_a_restriction_keeps_from_a_child_reads_it(self):
		"""Dan may not collect Mia, so he doesn't read the code that finds her on the card of Ben either."""
		restrict(self.mia.name, self.dan.name)
		[row] = self.arrive(self.bens)["arrived"]
		self.assertEqual(self.read(self.parents[1]), {"Ben": None})
		self.assertEqual(self.read(self.parents[0]), {"Ben": row["code"], "Mia": None})
		self.mias.db_set("status", "Cancelled")
		self.assertEqual(self.read(self.parents[1]), {"Ben": None})

	def test_no_child_reads_it(self):
		child = self.make_login(self.ben)
		self.arrive(self.bens)
		self.assertEqual(self.read(child), {"Ben": None})

	def test_the_other_household_reads_it_only_when_it_registered_the_child(self):
		father = make_person("Tom", 40)
		make_household("Reed", {father.name: ADULT, self.ben.name: CHILD})
		self.arrive(self.bens)
		self.assertEqual(self.read(self.make_login(father)), {})

	def test_the_group_that_takes_the_camper_home(self):
		leader = make_person("Paul", 44).name
		group = make_group(self.week, leader=leader, travels_together=1, status="Closed")
		for registration in (self.bens, self.mias):
			registration.db_set("group_reservation", group.name)
		parent = self.parents[0]
		self.assertEqual(self.read(parent, "travels_with"), {"Ben": "Hill Chapel", "Mia": "Hill Chapel"})
		# The gate keeps Mia, whoever leads the bus.
		restrict(self.mia.name, self.dan.name)
		self.assertEqual(self.read(parent, "travels_with"), {"Ben": "Hill Chapel", "Mia": None})
		group.reload().update({"travels_together": 0}).save()
		self.assertEqual(self.read(parent, "travels_with"), {"Ben": None, "Mia": None})
