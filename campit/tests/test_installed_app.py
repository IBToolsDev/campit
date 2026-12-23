# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The web app on a home screen: its manifest, its service worker and the page that it shows offline."""

import json
import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.tests.test_api import make_request
from frappe.utils import get_test_client, set_request
from frappe.website.serve import get_response
from PIL import Image

APP = Path(frappe.get_app_path("campit"))
FRONTEND = APP.parent / "frontend"
ANOTHER_CAMP = {"name": 'Pine "Lake" <b>Camp</b>', "logo": "/files/pine.png", "color": "#224466"}


class InstalledAppTestCase(IntegrationTestCase):
	def tearDown(self):
		if hasattr(frappe.local, "request"):
			del frappe.local.request
		super().tearDown()

	def get(self, path: str, mimetype: str) -> str:
		"""What a guest gets at *path*."""
		with self.set_user("Guest"):
			set_request(path=path)
			response = get_response(path)
		self.assertEqual((response.status_code, response.mimetype), (200, mimetype))
		return response.get_data(as_text=True)


class TestManifest(InstalledAppTestCase):
	def get_manifest(self) -> dict:
		return json.loads(self.get("/campit_manifest.json", "application/json"))

	def test_the_app_has_the_name_and_color_of_the_camp(self):
		with patch("campit.www.campit_manifest.get_camp", return_value=ANOTHER_CAMP):
			manifest = self.get_manifest()
		self.assertEqual(manifest["name"], ANOTHER_CAMP["name"])
		self.assertEqual(manifest["theme_color"], ANOTHER_CAMP["color"])

	def test_the_app_opens_inside_the_scope_of_its_worker(self):
		"""Outside of it the first page has no worker, and a browser does not take the start page."""
		manifest = self.get_manifest()
		register = re.search(
			r'register\("(.+?)", { scope: "(.+?)" }\)', (FRONTEND / "src/main.ts").read_text()
		)
		self.assertEqual(register.groups(), ("/campit_sw.js", manifest["scope"]))
		self.assertTrue(manifest["start_url"].startswith(manifest["scope"]))

	def test_every_icon_is_there_in_its_size(self):
		for icon in self.get_manifest()["icons"]:
			with self.subTest(icon=icon["src"]):
				image = Image.open(APP / "public" / icon["src"].removeprefix("/assets/campit/"))
				self.assertEqual("{}x{}".format(*image.size), icon["sizes"])


class TestServiceWorker(InstalledAppTestCase):
	def get_worker(self) -> str:
		return self.get("/campit_sw.js", "text/javascript")

	def test_it_keeps_only_the_files_of_the_app_and_the_offline_page(self):
		worker = self.get_worker()
		offline_page, *files = re.search(r'KEPT = "(.+?)"', worker)[1].split()
		self.assertEqual(offline_page, "/camp_offline")
		for file in files:
			self.assertRegex(file, r"^/assets/campit/frontend/assets/[\w.-]+\.(js|css)$")
		self.assertEqual(re.findall(r"cache\.(?:add|put)\w*", worker), ["cache.addAll"])

	def test_the_answer_sets_no_cookies(self):
		"""WebKit asks for a newer worker without cookies. A guest's cookies would sign the user out."""
		client = get_test_client(use_cookies=False)
		for path in ("/campit_sw.js", "/campit_manifest.json"):
			with self.subTest(path=path):
				response = make_request(client.get, (path,))
				self.assertEqual(response.status_code, 200)
				self.assertNotIn("Set-Cookie", response.headers)

	def test_a_new_name_of_the_camp_makes_a_new_version(self):
		before = self.get_worker()
		with patch("campit.www.campit_sw.get_camp", return_value=ANOTHER_CAMP):
			self.assertNotEqual(self.get_worker(), before)

	def test_the_version_is_the_same_in_every_language(self):
		"""The language of a user comes with the cookies, which WebKit leaves out of some requests."""
		before = self.get_worker()
		with patch.object(frappe.local, "lang", "es"):
			self.assertEqual(self.get_worker(), before)


class TestOfflinePage(InstalledAppTestCase):
	def get_page(self) -> str:
		return self.get("/camp_offline", "text/html")

	def test_it_names_the_camp_and_needs_no_other_file(self):
		with patch("campit.www.camp_offline.get_camp", return_value=ANOTHER_CAMP):
			page = self.get_page()
		self.assertIn("<h1>No connection</h1>", page)
		self.assertIn("<header>Pine &#34;Lake&#34; &lt;b&gt;Camp&lt;/b&gt;</header>", page)
		self.assertNotRegex(page, r"(src|href)=|url\(|@import")

	def test_it_is_the_same_for_every_user(self):
		"""The copy stays on the phone after the user has signed out."""
		with self.set_user("Administrator"):
			set_request(path="/camp_offline")
			page = get_response("/camp_offline").get_data(as_text=True)
		self.assertEqual(page, self.get_page())

	def test_it_has_the_same_cloud_as_the_app(self):
		lines = re.compile(r' d="(.+?)"')
		cloud = lines.findall((FRONTEND / "src/drawings/cloud.svg").read_text())
		self.assertEqual(lines.findall(self.get_page()), cloud)
