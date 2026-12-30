# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A Camp Manager gives the gate to a person and takes it away, and can give and take no other role with it."""

import frappe

from campit.cmp_staff.duty import GATE, check_duty
from campit.cmp_staff.gate import let_work_at_gate, take_gate_away
from campit.cmp_staff.test_duty import NOT_COMPLETE, NOT_OPEN, DutyTestCase
from campit.roles import DESK_ROLES, grant_camp_access
from campit.tests.people import make_person, make_user


class TestTheGateButtons(DutyTestCase):
	def setUp(self):
		super().setUp()
		frappe.clear_messages()
		self.manager = make_user("Camp Office")
		self.login = make_user("Camp Family")
		self.person = make_person("Vera", 30, user=self.login).name

	def get_roles(self, user: str | None = None) -> set[str]:
		return {row.role for row in frappe.get_doc("User", user or self.login).roles}

	def test_they_give_the_gate_and_nothing_else(self):
		self.call(self.manager, let_work_at_gate, self.person)
		self.call(self.manager, let_work_at_gate, self.person)
		self.assertEqual(self.get_roles(), {"Camp User", "Camp Gate", "Camp Staff"})
		self.assertIn("as soon as their staff checks are complete", str(frappe.get_message_log()))
		self.assert_refused(self.login, NOT_COMPLETE, check_duty, GATE)

		self.call(self.manager, take_gate_away, self.person)
		self.assertEqual(self.get_roles(), {"Camp User", "Camp Staff"})

	def test_the_next_request_is_refused_after_the_gate_is_taken_away(self):
		user, person = self.users[GATE], self.people[GATE].name
		self.assertTrue(self.call(user, check_duty, GATE))
		self.call(self.manager, take_gate_away, person)
		self.assert_refused(user, NOT_OPEN, check_duty, GATE)
		self.call(self.manager, let_work_at_gate, person)
		self.assertIn("can work at the gate now", str(frappe.get_message_log()))
		self.assertTrue(self.call(user, check_duty, GATE))

	def test_every_other_role_stays(self):
		"""With and without role profiles, which Frappe treats in two ways."""
		for profiles in ((), ("Camp Director",), ("Camp Counselor",), ("Camp Director", "Camp Counselor")):
			with self.subTest(profiles):
				user = make_user("Camp Family")
				doc = frappe.get_doc("User", user)
				doc.role_profiles = []
				for profile in profiles:
					doc.append("role_profiles", {"role_profile": profile})
				doc.save()
				before = self.get_roles(user)
				person = make_person("Vera", 30, user=user).name
				self.call(self.manager, let_work_at_gate, person)
				self.assertEqual(self.get_roles(user), before | {"Camp Gate", "Camp Staff"})
				self.call(self.manager, take_gate_away, person)
				self.assertLessEqual(before, self.get_roles(user))
				self.assertLessEqual(self.get_roles(user) - before, {"Camp Staff"})

	def test_a_hired_counselor_keeps_the_role_of_the_staff(self):
		"""Someone without a role profile has only the roles, and nothing says for which job each one came."""
		grant_camp_access(self.login, "Camp Counselor")
		self.call(self.manager, let_work_at_gate, self.person)
		self.call(self.manager, take_gate_away, self.person)
		self.assertEqual(self.get_roles(), {"Camp User", "Camp Staff"})

	def test_it_says_when_another_role_profile_gives_the_gate(self):
		profile = {
			"doctype": "Role Profile",
			"role_profile": "Test Gate Team",
			"roles": [{"role": "Camp Gate"}],
		}
		frappe.get_doc(profile).insert()
		user = frappe.get_doc("User", self.login)
		user.append("role_profiles", {"role_profile": "Test Gate Team"})
		user.save()
		self.call(self.manager, take_gate_away, self.person)
		self.assertIn("still has the role Camp Gate", str(frappe.get_message_log()))
		self.assertIn("Camp Gate", self.get_roles())

	def test_only_a_camp_manager_may_use_them(self):
		others = ["Guest", self.login, *(self.users[job] for job in ("Counselor", "Gate", "Nurse"))]
		others += [make_user(profile) for profile in ("Camp Treasurer", "Camp Nurse")]
		for role in set(DESK_ROLES) - {"Camp Manager"}:
			user = make_user("Camp Family")
			frappe.get_doc("User", user).add_roles(role)
			others.append(user)
		before = self.get_roles()
		for user in others:
			for method in (let_work_at_gate, take_gate_away):
				with self.subTest(user, method=method.__name__), self.assertRaises(frappe.PermissionError):
					self.call(user, method, self.person)
		self.assertEqual(self.get_roles(), before)

	def test_a_person_without_a_login_is_refused_with_a_reason(self):
		person = make_person("Omar", 40).name
		for name in (person, "nobody"):
			for method in (let_work_at_gate, take_gate_away):
				with self.subTest(name, method=method.__name__):
					with self.assertRaisesRegex(frappe.ValidationError, "has no login yet"):
						self.call(self.manager, method, name)

	def test_the_page_of_the_person_knows_which_button_to_show(self):
		def has_gate(user: str) -> bool | None:
			with self.set_user(user):
				person = frappe.get_doc("Cmp Person", self.person)
				person.run_method("onload")
				return person.get_onload().get("has_gate")

		self.assertIs(has_gate(self.manager), False)
		self.call(self.manager, let_work_at_gate, self.person)
		self.assertIs(has_gate(self.manager), True)
		self.assertIsNone(has_gate(make_user("Camp Nurse")))
