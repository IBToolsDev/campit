# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""How a guest gets a family account, and what the sign-in tells a guest about the accounts of others."""

import re
from html import unescape
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import frappe
from frappe.auth import HTTPRequest
from frappe.core.doctype.user.user import update_password
from frappe.email.doctype.email_account.email_account import EmailAccount
from frappe.tests import IntegrationTestCase
from frappe.twofactor import set_default
from frappe.utils import set_request
from frappe.utils.password import check_password, encrypt
from frappe.utils.password import update_password as update_stored_password

from campit.accounts import create_account, get_address, get_tidy_email, get_tidy_name, open_account
from campit.public_pages import CALLS_FOR_ONE_EMAIL, CALLS_FROM_ONE_PLACE
from campit.tests.people import fill_system_settings, make_user


def get_new_address() -> str:
	return f"{frappe.generate_hash(length=10)}@example.com"


class AccountTestCase(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		# No test here sends an email. The calls say who would get one, and what it holds.
		self.sendmail = self.enterContext(patch("frappe.sendmail"))
		self.enqueue = self.enterContext(patch("campit.accounts.frappe.enqueue"))
		self.enterContext(patch("campit.accounts.can_send_email", return_value=True))
		account = frappe._dict(email_id="office@example.com")
		self.enterContext(patch.object(EmailAccount, "find_outgoing", return_value=account))
		self.enterContext(patch("campit.accounts.throttle_user_creation"))
		set_request(path="/", method="POST")
		frappe.local.request_ip = frappe.generate_hash(length=10)

	def tearDown(self):
		del frappe.local.request
		super().tearDown()

	def make_user(self, **values) -> str:
		user = {"doctype": "User", "email": get_new_address(), "first_name": "Ruth", "send_welcome_email": 0}
		return frappe.get_doc(user | values).insert().name

	def get_message(self) -> str:
		"""The HTML of the last email."""
		return self.sendmail.call_args.kwargs["args"]["message"]

	def get_link(self) -> str:
		"""Where the button of the last email leads. The text under it has to say the same address."""
		link, text = re.findall(r'<a href="([^"]+)"', self.get_message())[:2]
		self.assertEqual(link, text)
		return unescape(link)

	def ask_for_account(self, email: str, full_name: str = "Anna Smith"):
		"""create_account as a guest."""
		with self.set_user("Guest"):
			frappe.local.form_dict = frappe._dict(email=email, full_name=full_name)
			return create_account(email, full_name)


class TestCreateAccount(AccountTestCase):
	def test_a_known_and_an_unknown_address_get_the_same_answer(self):
		"""The answer comes before the site looks for the address, so not even its time tells them apart."""
		known, unknown = get_address(self.make_user()), get_new_address()
		frappe.clear_messages()
		for email in (known, unknown):
			with patch("frappe.db.get_value", side_effect=AssertionError("looked up the address")):
				self.assertIsNone(self.ask_for_account(email))
			self.assertEqual(self.enqueue.call_args.args, (open_account,))
			self.assertEqual(self.enqueue.call_args.kwargs["email"], email)
		self.assertFalse(frappe.message_log)
		self.sendmail.assert_not_called()

	def test_a_camp_that_adds_its_families_itself_refuses(self):
		with self.change_settings("Cmp Settings", allow_family_accounts=0):
			self.assertRaises(frappe.ValidationError, self.ask_for_account, get_new_address())
		self.enqueue.assert_not_called()

	def test_a_site_without_email_does_not_pretend_to_send_one(self):
		with patch("campit.accounts.can_send_email", return_value=False):
			self.assertRaises(frappe.ValidationError, self.ask_for_account, get_new_address())
		self.enqueue.assert_not_called()

	def test_one_address_can_ask_only_a_few_times(self):
		"""Also in capital letters, and from another place."""
		email = get_new_address()
		for _number in range(CALLS_FOR_ONE_EMAIL):
			self.ask_for_account(email)
		frappe.local.request_ip = frappe.generate_hash(length=10)
		self.assertRaises(frappe.RateLimitExceededError, self.ask_for_account, f" {email.upper()} ")

	def test_one_place_can_ask_only_so_many_times(self):
		for _number in range(CALLS_FROM_ONE_PLACE):
			self.ask_for_account(get_new_address())
		self.assertRaises(frappe.RateLimitExceededError, self.ask_for_account, get_new_address())

	def test_a_full_hour_says_so_before_the_job(self):
		with patch("campit.accounts.throttle_user_creation", side_effect=frappe.ValidationError):
			frappe.msgprint("Throttled")
			self.assertRaisesRegex(
				frappe.ValidationError, "Many families", self.ask_for_account, get_new_address()
			)
		self.enqueue.assert_not_called()

	def test_only_one_plain_address_gets_an_email(self):
		self.assertEqual(get_tidy_email(" Anna.Smith@Example.COM "), "anna.smith@example.com")
		for email in (
			"",
			"anna",
			"anna@example",
			"anna@example.com, ben@example.com",
			"anna@example.com\nben@example.com",
			"Anna <anna@example.com>",
			"anna@example.com<b>",
			"annä@example.com",
			"anna@ex\u0430mple.com",
		):
			with self.subTest(email=email):
				self.assertRaises(frappe.InvalidEmailAddressError, get_tidy_email, email)

	def test_a_name_can_not_carry_a_message_to_a_stranger(self):
		for name in (
			"",
			" . ",
			"<a href='https://evil.example'>Anna</a>",
			"https://evil.example",
			"evil.example/win",
			"Call 555 0100",
			"anna@example.com",
			"Anna\u202eSmith",
			"A" * 81,
		):
			with self.subTest(name=name):
				self.assertRaises(frappe.InvalidNameError, get_tidy_name, name)
		# An email program makes a link of "evil.example", and of nothing with a space in it.
		self.assertEqual(get_tidy_name("evil.example"), "evil. example")

	def test_the_name_of_a_real_person_stays(self):
		for name in (
			"Anna",
			"Seán O'Brien",
			"Mary-Jane van der Berg",
			"J. R. Smith Jr.",
			"José Ñúñez",
			"李小龙",
		):
			with self.subTest(name=name):
				self.assertEqual(get_tidy_name(f"  {name} "), name)
		self.assertEqual(get_tidy_name("Anna \n  Smith"), "Anna Smith")


class TestOpenAccount(AccountTestCase):
	def test_a_new_address_gets_a_family_account_that_waits_for_its_password(self):
		email = get_new_address()
		with self.set_user("Guest"):
			open_account(email, "Anna Maria Smith")
			self.assertEqual(frappe.session.user, "Guest")
		user = frappe.get_doc("User", {"email": email})
		self.assertEqual((user.first_name, user.last_name), ("Anna Maria", "Smith"))
		self.assertEqual(user.user_type, "Website User")
		self.assertEqual([row.role for row in user.roles], ["Camp User"])
		self.assertRaises(frappe.AuthenticationError, check_password, user.name, "")
		self.assertFalse(frappe.db.exists("Sessions", {"user": user.name}))

	def test_the_email_leads_to_the_web_app(self):
		email = get_new_address()
		open_account(email, "Anna")
		self.sendmail.assert_called_once()
		self.assertEqual(self.sendmail.call_args.kwargs["recipients"], [email])
		key = parse_qs(urlsplit(self.get_link()).query)["key"][0]
		frappe.local.login_manager = MagicMock()
		self.assertEqual(update_password("a long pass-phrase 7", key=key), "/camp")

	def test_the_first_email_comes_from_the_camp(self):
		with self.change_settings("Cmp Settings", camp_name="Pine & Lake Camp", logo="/files/pine.png"):
			open_account(get_new_address(), "Anna Smith")
		email = self.sendmail.call_args.kwargs
		self.assertEqual(email["subject"], "Welcome to Pine & Lake Camp")
		self.assertEqual(email["sender"], "Pine & Lake Camp <office@example.com>")
		self.assertTrue(email["args"]["logo"].endswith("/files/pine.png"))
		self.assertIn("Welcome to Pine &amp; Lake Camp", email["args"]["message"])
		self.assertIn("Choose your password", email["args"]["text"])
		self.assertTrue(email["redact_message_after_send"])

	def test_the_holder_of_a_known_address_gets_one_email_a_day(self):
		known = self.make_user()
		address = get_address(known)
		password_key = frappe.db.get_value("User", known, "reset_password_key")
		for _number in range(2):
			open_account(address, "Somebody Else")
		self.sendmail.assert_called_once()
		self.assertEqual(self.sendmail.call_args.kwargs["recipients"], [address])
		self.assertEqual(urlsplit(self.get_link()).path, "/camp/sign-in")
		self.assertNotIn("Somebody", self.get_message())
		user = frappe.get_doc("User", known)
		self.assertEqual((user.first_name, user.reset_password_key), ("Ruth", password_key))
		self.assertFalse(user.roles)

	def test_an_account_that_is_turned_off_stays_off(self):
		known = self.make_user(enabled=0)
		open_account(get_address(known), "Ruth")
		self.assertFalse(frappe.db.get_value("User", known, "enabled"))
		self.assertIn("turned off", self.get_message())
		self.assertNotIn("/camp/sign-in", self.get_message())

	def test_the_administrator_gets_no_email(self):
		email = get_new_address()
		frappe.db.set_value("User", "Administrator", "email", email)
		open_account(email, "Anna")
		self.sendmail.assert_not_called()
		self.assertEqual(frappe.get_all("User", {"email": email}, pluck="name"), ["Administrator"])


class TestSignIn(AccountTestCase):
	def test_a_nurse_with_two_factor_gets_the_code_step_and_no_session(self):
		nurse = make_user("Camp Nurse")
		update_stored_password(nurse, "a long pass-phrase 7")
		# Frappe commits when it makes this secret.
		set_default(f"{nurse}_otpsecret", encrypt("JBSWY3DPEHPK3PXP"))
		fill_system_settings()
		with self.change_settings("System Settings", enable_two_factor_auth=1, two_factor_method="Email"):
			set_request(path="/api/method/login", method="POST")
			with self.set_user("Guest"):
				frappe.local.form_dict = frappe._dict(usr=get_address(nurse), pwd="a long pass-phrase 7")
				HTTPRequest()
		self.assertEqual(frappe.local.response.verification["method"], "Email")
		self.assertTrue(frappe.local.response.tmp_id)
		self.assertFalse(frappe.db.exists("Sessions", {"user": nurse}))
