# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The first time that a user opens the web app: whom they become at camp, and whom never."""

from unittest.mock import patch

import frappe
from frappe.handler import execute_cmd
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request

from campit.accounts import answer_invitation, get_address, link_or_ask, save_about_you
from campit.cmp_camp.consent import allowed
from campit.cmp_camp.household import can_edit, get_guardians, get_person
from campit.family import add_person
from campit.tests.people import make_household, make_person, make_user
from campit.www import camp_app


class TestFirstSignIn(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.enterContext(self.change_settings("Cmp Settings", allow_family_accounts=1))
		self.user = make_user("Camp Family")

	def make_adult(self, first_name: str = "Anna", **values) -> str:
		return make_person(first_name, 40, **({"primary_email": get_address(self.user)} | values)).name

	def open_app(self, user: str | None = None) -> str:
		"""What *user*, by default the family's, sees when they open the app."""
		with self.set_user(user or self.user):
			return link_or_ask()["state"]

	def tell_about_you(
		self, first_name: str = "Ruth", last_name: str = "Smith", phone: str = "+1 555 0100", **more
	):
		with self.set_user(self.user):
			save_about_you(first_name, last_name, phone, **more)

	def assert_nobody_is_linked(self, *people: str):
		self.assertIsNone(get_person(self.user))
		for person in people:
			self.assertIsNone(frappe.db.get_value("Cmp Person", person, "user"))

	def test_the_address_of_a_child_waits_for_the_office(self):
		"""Its user can be the child or a parent. As a new person, either one would be a guardian."""
		by_age = make_person("Ben", 9, primary_email=get_address(self.user)).name
		by_role = make_person("Clara", primary_email=get_address(self.user)).name
		make_household("Testfamily", {by_role: "Child"})
		self.assertEqual(self.open_app(), "office")
		self.tell_about_you()
		self.assert_nobody_is_linked(by_age, by_role)

		# The office often writes a parent's address on the child's page too.
		parent = self.make_adult()
		self.assertEqual(self.open_app(), "ready")
		self.assertEqual(get_person(self.user), parent)

	def test_a_person_with_a_login_never_gets_another_one(self):
		first = make_user("Camp Family")
		person = self.make_adult(user=first)
		self.assertEqual(self.open_app(), "about_you")
		self.assertEqual(frappe.db.get_value("Cmp Person", person, "user"), first)

	def test_an_address_that_only_looks_alike_links_nobody(self):
		"""The database takes a letter with an accent for the plain one."""
		person = self.make_adult()
		look_alike = get_address(self.user).replace("@example", "@ex\u00e4mple")
		frappe.db.set_value("Cmp Person", person, "primary_email", look_alike)
		self.assertTrue(frappe.db.exists("Cmp Person", {"primary_email": get_address(self.user)}))
		self.assertEqual(self.open_app(), "about_you")
		self.assert_nobody_is_linked(person)

	def test_two_people_with_the_address_wait_for_the_office(self):
		people = self.make_adult("Anna"), self.make_adult("Ben")
		self.assertEqual(self.open_app(), "office")
		self.tell_about_you()
		self.assert_nobody_is_linked(*people)
		with self.set_user(self.user):
			self.assertEqual(set(link_or_ask()), {"state", "email", "phone"})

	def test_a_person_who_may_be_a_child_waits_for_the_office(self):
		person = make_person("Anna", primary_email=get_address(self.user)).name
		self.assertEqual(self.open_app(), "office")
		self.assert_nobody_is_linked(person)

	def test_the_office_reads_once_a_day_who_is_waiting(self):
		self.enterContext(patch("campit.accounts.get_fullname", return_value="Ruth <b>Smith</b>"))
		manager, nurse = make_user("Camp Office"), make_user("Camp Nurse")
		for _load in range(2):
			self.make_adult()
			self.make_adult("Ben")
			self.assertEqual(self.open_app(), "office")
		self.assertTrue(frappe.local.flags.pop("commit", False))

		self.assertFalse(frappe.db.exists("Notification Log", {"for_user": nurse}))
		address = get_address(self.user)
		(told,) = frappe.get_all("Notification Log", filters={"for_user": manager}, fields=["title", "link"])
		self.assertIn(f"Ruth &lt;b&gt;Smith&lt;/b&gt;</strong> ({address}) is waiting", told.title)
		self.assertEqual(told.link, f"/desk/cmp-person?primary_email={address.replace('@', '%40')}")

	def test_nobody_becomes_a_person_of_the_standard_users(self):
		for user in ("Administrator", "Guest"):
			address = frappe.db.get_value("User", user, "email")
			people = [make_person("Anna", 40, primary_email=email).name for email in {address} if email]
			self.assertEqual(self.open_app(user), "ready")
			with self.set_user(user):
				save_about_you("Ruth", "Smith", "+1 555 0100")
			self.assertIsNone(get_person(user))
			self.assertFalse(frappe.get_all("Cmp Person", {"name": ("in", people), "user": ("is", "set")}))

	def test_a_guest_cannot_call_it(self):
		set_request(path="/", method="POST")
		self.addCleanup(delattr, frappe.local, "request")
		with self.set_user("Guest"):
			frappe.local.form_dict = frappe._dict(first_name="Ruth", last_name="Smith", primary_phone="555")
			self.assertRaises(frappe.PermissionError, execute_cmd, "campit.accounts.save_about_you")

	def test_without_family_accounts_only_the_office_adds_a_family(self):
		with self.change_settings("Cmp Settings", allow_family_accounts=0):
			self.assertEqual(self.open_app(), "office")
			self.tell_about_you()
			self.assert_nobody_is_linked()

			person = self.make_adult()
			self.assertEqual(self.open_app(), "ready")
		self.assertEqual(get_person(self.user), person)

	def test_the_one_adult_with_the_address_is_the_user(self):
		person = self.make_adult(primary_email=get_address(self.user).title())
		household = make_household("Testfamily", {person: "Adult", make_person("Ben", 9).name: "Child"})
		self.assertEqual(self.open_app(), "ready")
		self.assertEqual(get_person(self.user), person)
		self.assertEqual(get_guardians(household.name), [person])

	def test_a_second_load_changes_nothing(self):
		person = self.make_adult()
		context = frappe._dict()
		with self.set_user(self.user):
			camp_app.get_context(context)
			self.assertTrue(frappe.local.flags.pop("commit", False))
			before = frappe.db.get_value("Cmp Person", person, "*")

			camp_app.get_context(context)
			self.assertFalse(frappe.local.flags.commit)
		self.assertEqual(frappe.db.get_value("Cmp Person", person, "*"), before)
		self.assertEqual(context.boot["campit"]["account"], {"state": "ready"})

	def test_the_slower_of_two_loads_at_once_opens_again(self):
		"""The database refuses what it wanted to write, because a login is on one person only."""
		self.make_adult(user=self.user)
		self.assertRaises(frappe.UniqueValidationError, self.make_adult, "Ben", user=self.user)

		set_request(path="/camp/forms", query_string="week=2")
		self.addCleanup(delattr, frappe.local, "request")
		with self.set_user(self.user), patch.object(camp_app, "link_or_ask") as link:
			link.side_effect = frappe.QueryDeadlockError
			self.assertRaises(frappe.Redirect, camp_app.get_context, frappe._dict())
			self.assertEqual(frappe.local.flags.redirect_location, "/camp/forms?week=2")

	def test_a_new_family_tells_about_itself_once(self):
		with self.set_user(self.user):
			account = link_or_ask()
		self.assertEqual((account["state"], account["first_name"]), ("about_you", "Ruth"))
		self.assert_nobody_is_linked()

		for _tap in range(2):
			self.tell_about_you(" Ruth ", " Smith ")
		person = frappe.get_doc("Cmp Person", get_person(self.user))
		self.assertEqual(
			(person.full_name, person.primary_email, person.primary_phone, person.life_stage),
			("Ruth Smith", get_address(self.user), "+1 555 0100", "Adult"),
		)
		household = frappe.get_doc("Cmp Household", person.family)
		self.assertEqual((household.family_name, household.primary_contact), ("Smith", person.name))
		self.assertEqual(get_guardians(household.name), [person.name])
		self.assertEqual(frappe.db.count("Cmp Person", {"primary_email": get_address(self.user)}), 1)
		self.assertTrue(can_edit(self.user, person.name))
		self.assertEqual(self.open_app(), "ready")

	def test_text_me_about_camp_keeps_the_yes_with_the_words_that_were_read(self):
		self.tell_about_you()
		person = get_person(self.user)
		self.assertFalse(frappe.db.exists("Cmp Communication Consent", {"person": person}))

		self.user = make_user("Camp Family")
		self.tell_about_you(phone="+1 555 0111", text_me=True)
		person = get_person(self.user)
		self.assertTrue(allowed(person, "SMS", "Camp Updates"))
		self.assertTrue(allowed(person, "SMS", "Camp Safety"))
		self.assertFalse(allowed(person, "SMS", "Camp Promotions"))
		consent = frappe.get_last_doc("Cmp Communication Consent", {"person": person})
		self.assertEqual((consent.phone, consent.method), ("+1 555 0111", "Camp App"))
		self.assertIn("Message and data rates may apply", consent.notes)

	def test_what_is_missing_is_asked_again(self):
		for values in ({"first_name": " "}, {"phone": " "}, {"phone": "call me"}):
			with self.subTest(values), self.assertRaises(frappe.ValidationError):
				self.tell_about_you(**values)
		self.assert_nobody_is_linked()

		self.tell_about_you(last_name="")
		family = frappe.db.get_value("Cmp Person", get_person(self.user), "family")
		self.assertEqual(frappe.db.get_value("Cmp Household", family, "family_name"), "Ruth")

	def test_a_user_who_only_works_at_camp_is_not_asked(self):
		for profile in ("Camp Office", "Camp Gate Volunteer"):
			with self.subTest(profile):
				self.user = make_user(profile)
				self.assertEqual(self.open_app(), "ready")
				self.assert_nobody_is_linked()

				person = self.make_adult()
				self.assertEqual(self.open_app(), "ready")
				self.assertEqual(get_person(self.user), person)

	def test_a_login_that_the_office_chose_opens_the_app(self):
		"""Such as the login of another app's user, who has no Camp role yet."""
		user = {"doctype": "User", "first_name": "Ruth", "send_welcome_email": 0}
		self.user = (
			frappe.get_doc({**user, "email": f"{frappe.generate_hash(length=10)}@example.com"}).insert().name
		)
		self.make_adult(user=self.user)
		self.assertEqual(self.open_app(), "ready")
		self.assertTrue(frappe.local.flags.pop("commit", False))
		self.assertIn("Camp User", frappe.get_roles(self.user))

	def test_a_user_from_elsewhere_becomes_a_family_user(self):
		user = {"doctype": "User", "first_name": "Ruth", "send_welcome_email": 0}
		for is_known in (True, False):
			with self.subTest(is_known=is_known):
				email = f"{frappe.generate_hash(length=10)}@example.com"
				self.user = frappe.get_doc({**user, "email": email}).insert().name
				if is_known:
					self.make_adult()
				self.assertEqual(self.open_app(), "ready" if is_known else "about_you")
				self.tell_about_you()
				self.assertIn("Camp User", frappe.get_roles(self.user))


class TestInvitation(IntegrationTestCase):
	"""A guardian adds an adult with an address, and later somebody signs in with that address."""

	def setUp(self):
		super().setUp()
		self.user, self.parent = make_user("Camp Family"), make_user("Camp Family")
		self.anna = make_person("Anna", 40, user=self.parent).name
		self.ben = make_person("Ben", 9, gender="Male").name
		self.home = make_household("Smith", {self.anna: "Adult", self.ben: "Child"}).name
		self.dan = self.invite(self.parent)

	def invite(self, user: str, first_name: str = "Dan") -> str:
		with self.set_user(user):
			return add_person(
				first_name, "Smith", household_role="Adult", primary_email=get_address(self.user)
			)["name"]

	def open_app(self) -> dict:
		with self.set_user(self.user):
			return link_or_ask()

	def answer(self, person: str, is_my_family: bool):
		with self.set_user(self.user):
			answer_invitation(person, is_my_family)

	def test_the_holder_of_the_address_is_asked_first(self):
		account = self.open_app()
		self.assertEqual(
			account,
			{"state": "invited", "person": self.dan, "family_name": "Smith", "adults": ["Anna Testfamily"]},
		)
		self.assertIsNone(get_person(self.user))
		self.assertFalse(can_edit(self.user, self.ben))

	def test_a_yes_joins_the_household_as_a_guardian(self):
		self.answer(self.dan, True)
		self.assertEqual(self.open_app(), {"state": "ready"})
		self.assertEqual(get_person(self.user), self.dan)
		self.assertTrue(can_edit(self.user, self.ben))
		self.answer(self.dan, False)
		self.assertEqual(frappe.db.get_value("Cmp Person", self.dan, "primary_email"), get_address(self.user))

	def test_a_no_takes_the_address_off_the_stranger(self):
		self.answer(self.dan, False)
		self.assertIsNone(frappe.db.get_value("Cmp Person", self.dan, "primary_email"))
		self.assertEqual(self.open_app()["state"], "about_you")
		self.assertFalse(can_edit(self.user, self.ben))

	def test_nobody_answers_for_somebody_else(self):
		stranger = make_person("Eva", 40, primary_email="eva@example.com").name
		self.answer(stranger, True)
		self.answer(self.anna, True)
		self.assertIsNone(get_person(self.user))

	def test_a_person_whom_the_office_added_comes_before_an_invitation(self):
		own = make_person("Dan", 40, primary_email=get_address(self.user)).name
		self.assertEqual(self.open_app()["state"], "ready")
		self.assertEqual(get_person(self.user), own)

	def test_two_invitations_are_asked_one_after_the_other(self):
		other = make_user("Camp Family")
		make_household("Jones", {make_person("Ruth", 40, user=other).name: "Adult"})
		second = self.invite(other, "Daniel")
		self.answer(self.dan, False)
		self.assertEqual(self.open_app()["person"], second)
