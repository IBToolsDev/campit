# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Two gates, and a gate and a family, at the same moment, each with its own connection to the database."""

import time
from functools import partial

import frappe
from frappe.utils import nowdate

from campit.arrive import check_in, undo
from campit.cmp_camp.derived import ADULT, CHILD
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.on_site import CHECK_IN
from campit.cmp_camp.test_pickup import add_pickup, restrict
from campit.depart import release
from campit.home import cancel_registration
from campit.pickup_list import remove_pickup
from campit.setup.sample_data import delete_documents
from campit.tests.people import make_household, make_person, make_user
from campit.tests.test_order_races import RaceTestCase, run_at_once
from campit.tests.test_orders import make_key


class GateRaceTestCase(RaceTestCase):
	"""Lea and Dan with Ben and Mia, a camp week that runs now, and two Camp Managers at two gates."""

	def setUp(self):
		super().setUp()
		self.week = self.make_session(
			start_date=nowdate(),
			end_date=nowdate(),
			session_type="Day Camp Week",
			health_form_needed="Not Needed",
		)
		self.gates = [make_user("Camp Office") for _number in range(2)]
		self.mother = make_user("Camp Family")
		self.users += [*self.gates, self.mother]
		self.lea = make_person("Lea", 38, user=self.mother).name
		self.dan = make_person("Dan", 40).name
		self.people += [self.lea, self.dan]
		self.ben, self.mia = self.make_people("Ben", "Mia")
		roles = {self.lea: ADULT, self.dan: ADULT, self.ben.name: CHILD, self.mia.name: CHILD}
		self.home = make_household("Testfamily", roles).name
		self.households.append(self.home)
		self.registrations = [
			make_registration(self.week, child, household=self.home, override_reason="Late")
			for child in (self.ben, self.mia)
		]
		# The other connections wait for whatever this one has locked.
		frappe.db.commit()

	def delete_all(self):
		frappe.db.rollback()
		check_ins = {"event": ("in", self.sessions)}
		names = frappe.get_all(CHECK_IN, filters=check_ins, pluck="name")
		delete_documents("Comment", {"reference_doctype": CHECK_IN, "reference_name": ("in", names)})
		delete_documents(CHECK_IN, check_ins)
		delete_documents("Cmp Pickup Restriction", {"child": ("in", self.people)})
		delete_documents("Cmp Authorized Pickup", {"family": ("in", self.households)})
		super().delete_all()

	def as_user(self, user: str, method, *args, **kwargs):
		"""A request of *user* in a thread of its own. `run_at_once` starts it over from nothing."""

		def call():
			frappe.set_user(user)
			return method(*args, **kwargs)

		return call

	def arrive(self, *registrations) -> list[str]:
		result = self.as_user(self.gates[0], check_in, [row.name for row in registrations], make_key())()
		frappe.set_user("Administrator")
		frappe.db.commit()
		return [row["check_in"] for row in result["arrived"]]

	def get_rows(self, person) -> list[frappe._dict]:
		frappe.db.commit()
		return frappe.get_all(
			CHECK_IN,
			{"person": person.name},
			["name", "status", "collected_by", "security_code"],
			order_by="name",
		)

	def empty(self) -> None:
		delete_documents(CHECK_IN, {"event": self.week.name})
		frappe.db.commit()


class TestTwoGates(GateRaceTestCase):
	def test_two_adults_for_one_child(self):
		def test(is_strict: bool):
			[name] = self.arrive(self.registrations[0])
			results = run_at_once(
				*(
					self.as_user(gate, release, [name], {"key": adult})
					for gate, adult in zip(self.gates, (self.lea, self.dan), strict=True)
				),
				is_strict=is_strict,
			)
			released = [bool(result["released"]) for result in results]
			self.assertEqual(sorted(released), [False, True], results)
			first, second = released.index(True), released.index(False)
			adult = (self.lea, self.dan)[first]
			self.assertEqual([row.collected_by for row in self.get_rows(self.ben)], [adult])
			name = frappe.db.get_value("Cmp Person", adult, "full_name")
			self.assertIn(f"with {name}. Released by Ruth.", results[second]["stopped"][0]["why"])
			self.empty()

		self.run_in_each_mode(test)

	def test_two_arrivals_of_one_child_make_one_stay(self):
		def test(is_strict: bool):
			results = run_at_once(
				*(
					self.as_user(gate, check_in, [self.registrations[0].name], make_key())
					for gate in self.gates
				),
				is_strict=is_strict,
			)
			self.assertEqual(sorted(len(result["arrived"]) for result in results), [0, 1], results)
			self.assertEqual(len(self.get_rows(self.ben)), 1)
			self.empty()

		self.run_in_each_mode(test)

	def test_a_lost_answer_and_the_second_tap_at_once(self):
		def test(is_strict: bool):
			names, key = [row.name for row in self.registrations], make_key()
			results = run_at_once(
				*(self.as_user(self.gates[0], check_in, names, key) for _number in range(3)),
				is_strict=is_strict,
			)
			self.assertEqual([len(result["arrived"]) for result in results], [2, 2, 2], results)
			self.assertEqual([len(self.get_rows(child)) for child in (self.ben, self.mia)], [1, 1])
			self.empty()

		self.run_in_each_mode(test)

	def test_a_brother_and_a_sister_at_two_gates_have_one_code(self):
		frappe.db.set_single_value("Cmp Settings", "security_codes", 1)
		frappe.clear_document_cache("Cmp Settings")
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		self.addCleanup(frappe.db.set_single_value, "Cmp Settings", "security_codes", 0)

		def test(is_strict: bool):
			run_at_once(
				*(
					self.as_user(gate, check_in, [registration.name], make_key())
					for gate, registration in zip(self.gates, self.registrations, strict=True)
				),
				is_strict=is_strict,
			)
			codes = {row.security_code for child in (self.ben, self.mia) for row in self.get_rows(child)}
			self.assertEqual(len(codes), 1, codes)
			self.assertNotIn(None, codes)
			self.empty()

		frappe.db.commit()
		self.run_in_each_mode(test)

	def test_an_arrival_against_a_release(self):
		"""In whichever order they come, one open stay is left at most, and nobody has two."""

		def test(is_strict: bool):
			[name] = self.arrive(self.registrations[0])
			results = run_at_once(
				self.as_user(self.gates[0], release, [name], {"key": self.lea}),
				self.as_user(self.gates[1], check_in, [self.registrations[0].name], make_key()),
				is_strict=is_strict,
			)
			self.assertEqual(len(results[0]["released"]), 1, results)
			statuses = [row.status for row in self.get_rows(self.ben)]
			expected = [RELEASED, ON_SITE] if results[1]["arrived"] else [RELEASED]
			self.assertEqual(statuses, expected)
			self.empty()

		self.run_in_each_mode(test)

	def test_an_undo_against_a_release(self):
		def test(is_strict: bool):
			[name] = self.arrive(self.registrations[0])
			results = run_at_once(
				self.as_user(self.gates[0], undo, name, "Not Ben", ON_SITE),
				self.as_user(self.gates[1], release, [name], {"key": self.lea}),
				is_strict=is_strict,
			)
			[row] = self.get_rows(self.ben)
			if isinstance(results[0], Exception):
				self.assertEqual(row.status, RELEASED)
			else:
				self.assertEqual((row.status, results[1]["released"]), ("Undone", []))
			self.empty()

		self.run_in_each_mode(test)


class TestTheFamilyAtTheSameMoment(GateRaceTestCase):
	"""The office or a parent holds the household while the tap waits, and the list changes before the lock is free."""

	def change_first(self, change, tap, is_strict: bool):
		"""Run *change*, and *tap* while the change has its locks and is not stored yet."""

		def slowly():
			change()
			time.sleep(0.5)

		def later():
			time.sleep(0.2)
			return tap()

		_changed, result = run_at_once(slowly, later, is_strict=is_strict)
		return result

	def test_an_adult_who_is_taken_off_the_list(self):
		def test(is_strict: bool):
			pickup = add_pickup(self.home, "Rosa Diaz").name
			[name] = self.arrive(self.registrations[0])
			result = self.change_first(
				self.as_user(self.mother, remove_pickup, pickup),
				self.as_user(self.gates[0], release, [name], {"key": pickup}),
				is_strict,
			)
			self.assertEqual(result["released"], [], result)
			self.assertEqual([row.status for row in self.get_rows(self.ben)], [ON_SITE])
			self.empty()

		self.run_in_each_mode(test)

	def test_a_restriction_that_the_office_saves(self):
		def test(is_strict: bool):
			[name] = self.arrive(self.registrations[0])
			result = self.change_first(
				partial(restrict, self.ben.name, self.dan),
				self.as_user(self.gates[0], release, [name], {"key": self.dan}),
				is_strict,
			)
			self.assertEqual(result["released"], [], result)
			delete_documents("Cmp Pickup Restriction", {"child": self.ben.name})
			self.empty()

		self.run_in_each_mode(test)

	def test_a_registration_that_the_office_cancels(self):
		def test(is_strict: bool):
			def cancel():
				frappe.get_doc("Cmp Registration", self.registrations[1].name).cancel("Sick")

			result = self.change_first(
				self.as_user(self.gates[1], cancel),
				self.as_user(self.gates[0], check_in, [self.registrations[1].name], make_key()),
				is_strict,
			)
			self.assertEqual(result["arrived"], [], result)
			self.assertEqual(result["stopped"][0]["why"], "This registration is cancelled.")
			frappe.db.set_value("Cmp Registration", self.registrations[1].name, "status", "Confirmed")
			frappe.db.commit()

		self.run_in_each_mode(test)
