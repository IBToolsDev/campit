# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The pages under /camp for guests: which page an address opens, what the page leaves out, and where a link
after the sign-in may lead."""

import re
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request
from frappe.website.path_resolver import resolve_path
from frappe.website.serve import get_response

from campit.public_pages import CALLS_FOR_ONE_EMAIL, get_camp_path, get_contact, limit_calls_for
from campit.tests.people import fill_system_settings
from campit.www import camp_sign_in

SIGNPOSTS = (
	"camp/apply",
	"camp/reference/abc123",
)


class PageTestCase(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		# Each request has one, and a new one starts each limit at 0.
		self.enterContext(patch.object(frappe.local, "request_ip", frappe.generate_hash(), create=True))

	def tearDown(self):
		if hasattr(frappe.local, "request"):
			del frappe.local.request
		super().tearDown()

	def open_as_guest(self, path: str, query: str = "") -> tuple[int, str]:
		with self.set_user("Guest"):
			set_request(path=f"/{path}", query_string=query)
			frappe.local.form_dict = frappe._dict(frappe.request.args)
			response = get_response(path)
		return response.status_code, response.get_data(as_text=True)


class TestPublicPages(PageTestCase):
	def test_a_page_for_guests_wins_over_the_web_app(self):
		set_request(path="/")
		self.assertEqual(resolve_path("camp/sign-in"), "camp_sign_in")
		self.assertEqual(resolve_path("camp/sessions"), "camp_sessions")
		self.assertEqual(resolve_path("camp/sessions/CSES-0001"), "camp_session")
		for path in SIGNPOSTS:
			with self.subTest(path=path):
				self.assertEqual(resolve_path(path), "camp_signpost")
		self.assertEqual(resolve_path("camp/sessions/CSES-0001/pay"), "camp_app")

	def test_a_page_that_is_still_to_come_shows_the_signpost(self):
		for path in SIGNPOSTS:
			with self.subTest(path=path):
				status, html = self.open_as_guest(path)
				self.assertEqual(status, 404)
				self.assertIn("This page is not here", html)
				self.assertNotIn('id="app"', html)

	def test_nothing_of_another_app_reaches_the_pages(self):
		"""Another app on the site puts its own manifest, scripts and colors on every page of Frappe."""
		from_another_app = {
			"head_html": '<link rel="manifest" href="/another-app.json">',
			"title_prefix": "Another App",
			"web_include_js": ["/assets/another-app.js"],
		}
		settings = "frappe.website.page_renderers.base_template_page.get_website_settings"
		with patch(settings, return_value=frappe._dict(from_another_app)):
			for path in ("camp/sign-in", "camp/sessions"):
				with self.subTest(path=path):
					_status, html = self.open_as_guest(path)
					self.assertEqual(
						re.findall('rel="manifest" href="([^"]*)', html), ["/campit_manifest.json"]
					)
					self.assertNotRegex(html, "(?i)another.app")

	def test_the_pages_show_the_camp_and_escape_it(self):
		with self.change_settings("Cmp Settings", camp_name="Pine <b>Lake</b>", brand_color="#1D4ED8"):
			_status, html = self.open_as_guest("camp/sign-in")
		self.assertIn("Pine &lt; b&gt;Lake&lt; /b&gt;", html)
		self.assertNotIn("<b>", html)
		self.assertIn("--brand: #1D4ED8", html)


class TestSignInPage(PageTestCase):
	def open_sign_in(self) -> str:
		status, html = self.open_as_guest("camp/sign-in")
		self.assertEqual(status, 200)
		return html

	def test_a_camp_that_adds_its_families_itself_offers_no_account(self):
		self.assertIn("Create an account", self.open_sign_in())
		with self.change_settings("Cmp Settings", allow_family_accounts=0):
			self.assertNotIn("Create an account", self.open_sign_in())

	def test_a_site_without_email_says_to_call_the_camp(self):
		with self.change_settings("Cmp Settings", phone="555-0100"):
			for is_ready in (True, False):
				with patch("campit.www.camp_sign_in.can_send_email", return_value=is_ready):
					html = self.open_sign_in()
				with self.subTest(is_ready=is_ready):
					self.assertEqual("Please call the camp, and they" in html, not is_ready)
					self.assertEqual("555-0100" in html, not is_ready)
					self.assertEqual("Send the link" in html, is_ready)

	def test_frappes_own_page_shows_only_when_it_has_another_way_in(self):
		fill_system_settings()
		for is_on in (0, 1):
			with self.change_settings("System Settings", login_with_email_link=is_on):
				with self.subTest(is_on=is_on):
					self.assertEqual("/login?redirect-to=" in self.open_sign_in(), bool(is_on))

	def test_a_user_who_is_signed_in_goes_on(self):
		for target, opens in (("/camp/forms", "/camp/forms"), ("//evil.example", "/camp"), (None, "/camp")):
			with self.subTest(target=target), self.set_user("Administrator"):
				frappe.local.form_dict = frappe._dict({"redirect-to": target})
				self.assertRaises(frappe.Redirect, camp_sign_in.get_context, frappe._dict())
				self.assertEqual(frappe.local.flags.redirect_location, opens)

	def test_the_address_after_the_sign_in_can_not_leave_the_page(self):
		_status, html = self.open_as_guest("camp/sign-in", "redirect-to=/camp/%3C/script%3E%3Cb%3E")
		self.assertNotIn("<b>", html)

	def test_the_contact_is_the_one_of_the_camp_before_the_one_of_the_site(self):
		site = {"email_id": "church@example.com", "phone": "555-0100"}
		with self.change_settings("Contact Us Settings", site):
			for own, phone in ((None, "555-0100"), ("555-0199", "555-0199")):
				with self.subTest(own=own):
					with self.change_settings("Cmp Settings", email_account=None, phone=own):
						self.assertEqual(get_contact(), {"email": "church@example.com", "phone": phone})


class TestAddressAfterSignIn(IntegrationTestCase):
	def test_an_address_inside_the_web_app_stays(self):
		for path in ("/camp", "/camp/", "/camp?week=2", "/camp#forms", "/camp/register?week=2&from=mail"):
			with self.subTest(path=path):
				self.assertEqual(get_camp_path(path), path)
		self.assertEqual(get_camp_path("/camp/Zoë"), "/camp/Zo%C3%AB")

	def test_every_other_address_becomes_the_web_app(self):
		for path in (
			None,
			"",
			"camp",
			"/",
			"/desk",
			"/campfire",
			"/camp@evil.example",
			"//evil.example",
			"//evil.example/camp",
			"///camp",
			"/\\evil.example",
			"\\\\evil.example",
			"/camp\\@evil.example",
			"https://evil.example/camp",
			"javascript:alert(1)//camp",
			" /camp",
			"/camp/\n//evil.example",
			"/camp/..//evil.example",
			"/camp/../desk",
			"/camp/%2e%2E/desk",
			"/camp/.%2e/api/method/logout",
			# These would lead back here for ever.
			"/camp/sign-in",
			"/camp/sign-in/?redirect-to=/camp",
			"/camp/./sign%2Din",
		):
			with self.subTest(path=path):
				self.assertEqual(get_camp_path(path), "/camp")


class TestGuestLimits(IntegrationTestCase):
	def tearDown(self):
		del frappe.local.request
		super().tearDown()

	def test_one_email_address_has_one_count_from_every_place(self):
		email = f"{frappe.generate_hash(length=10)}@example.com"
		set_request(path="/")
		with patch.object(frappe.local, "request_ip", "192.0.2.1", create=True):
			for _number in range(CALLS_FOR_ONE_EMAIL):
				limit_calls_for(email, "ask")
		with patch.object(frappe.local, "request_ip", "192.0.2.2", create=True):
			self.assertRaises(frappe.RateLimitExceededError, limit_calls_for, email, "ask")
			limit_calls_for(f"other-{email}", "ask")
			limit_calls_for(email, "another method")
