# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The page of the web app at /camp: its addresses, who gets it, and what it holds."""

import re
from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request
from frappe.website.path_resolver import resolve_path

from campit.roles import grant_camp_access
from campit.tests.people import make_user
from campit.web_app import get_boot, get_camp
from campit.www import camp_app

# The source of the page: Vite builds www/camp_app.html from it, which a checkout with no build does not have.
PAGE = Path(frappe.get_app_path("campit")).parent / "frontend" / "index.html"
PARENT = "campit-parent@example.com"


class TestWebApp(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		parent = {"doctype": "User", "email": PARENT, "first_name": "Anna", "send_welcome_email": 0}
		cls.parent = frappe.db.get_value("User", {"email": PARENT}) or frappe.get_doc(parent).insert().name

	def tearDown(self):
		if hasattr(frappe.local, "request"):
			del frappe.local.request
		super().tearDown()

	def test_every_path_under_camp_opens_the_web_app(self):
		set_request(path="/")
		for path in ("camp", "camp/register", "camp/register/junior-week/pay"):
			with self.subTest(path=path):
				self.assertEqual(resolve_path(path), "camp_app")
		self.assertNotEqual(resolve_path("campfire"), "camp_app")

	def test_a_guest_signs_in_and_comes_back_to_the_same_address(self):
		for path, query, after_login in (
			("/camp/forms", "", "/camp/forms"),
			("/camp/register", "week=2&from=mail", "/camp/register%3Fweek%3D2%26from%3Dmail"),
		):
			with self.subTest(path=path), self.set_user("Guest"):
				set_request(path=path, query_string=query)
				self.assertRaises(frappe.Redirect, camp_app.get_context, frappe._dict())
				self.assertEqual(
					frappe.local.flags.redirect_location, f"/camp/sign-in?redirect-to={after_login}"
				)

	def test_the_page_of_a_user_never_enters_the_page_cache(self):
		context = frappe._dict()
		with self.set_user(self.parent):
			camp_app.get_context(context)
		self.assertTrue(context.boot["csrf_token"])
		self.assertTrue(camp_app.no_cache)

	def test_the_boot_holds_only_what_the_frame_shows(self):
		with self.change_settings("Cmp Settings", payment_mode="Free"), self.set_user(self.parent):
			boot = get_boot()
		self.assertEqual(set(boot), {"csrf_token", "campit"})
		self.assertEqual(
			set(boot["campit"]), {"camp", "payment_mode", "switches", "user", "roles", "translations"}
		)
		self.assertEqual(set(boot["campit"]["camp"]), {"name", "logo"})
		self.assertEqual(
			boot["campit"]["user"],
			{"first_name": "Anna", "full_name": "Anna", "image": None, "has_desk_access": False},
		)

	def test_the_boot_tells_which_parts_of_the_app_are_on(self):
		grant_camp_access(self.parent, "Camp Family")
		# Every setting here, because the site may be set up as a camp type with other switches.
		own = {"payment_mode": "Pay at Camp", "enable_health_center": 1, "enable_decisions": 0}
		with self.change_settings("Cmp Settings", own):
			with self.set_user(self.parent):
				boot = get_boot()["campit"]
		self.assertEqual(boot["payment_mode"], "Pay at Camp")
		self.assertIs(boot["switches"]["enable_decisions"], False)
		self.assertIs(boot["switches"]["enable_health_center"], True)
		self.assertEqual(boot["roles"], ["Camp User"])

	def test_the_camp_shows_its_own_name_logo_and_color(self):
		own = {"camp_name": "Pine Lake", "logo": "/files/pine-lake.png", "brand_color": "#1D4ED8"}
		with self.change_settings("Cmp Settings", own):
			self.assertEqual(
				get_camp(), {"name": "Pine Lake", "logo": "/files/pine-lake.png", "color": "#1D4ED8"}
			)
		with self.change_settings("Cmp Settings", dict.fromkeys(own, "")):
			self.assertEqual(get_camp()["name"], "Campit")
			self.assertTrue(get_camp()["logo"].startswith("/assets/campit/"))
			self.assertEqual(get_camp()["color"], "#168A48")

	def test_the_office_tools_are_for_a_user_who_may_open_them(self):
		staff_of_another_app = make_user("Camp Family")
		frappe.get_doc("User", staff_of_another_app).add_roles("Website Manager")
		for user, is_open in (
			("Administrator", True),
			(make_user("Camp Nurse"), True),
			(make_user("Camp Counselor"), False),
			(staff_of_another_app, False),
		):
			with self.subTest(user), self.set_user(user):
				self.assertIs(get_boot()["campit"]["user"]["has_desk_access"], is_open)

	def test_the_page_escapes_the_camp_and_has_only_its_own_manifest(self):
		"""Another app on the site puts its own manifest and worker in head_html."""
		page = frappe.render_template(
			PAGE.read_text(),
			{
				"camp": {"name": "Pine <b>Lake</b>", "color": '"><b>'},
				"head_html": '<link rel="manifest" href="/another-app.json">',
			},
		)
		self.assertIn("<title>Pine &lt;b&gt;Lake&lt;/b&gt;</title>", page)
		self.assertNotIn("<b>", page)
		self.assertEqual(re.findall('rel="manifest" href="(.+?)"', page), ["/campit_manifest.json"])
		self.assertNotIn("another-app", page)
