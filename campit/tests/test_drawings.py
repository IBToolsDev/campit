# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The small drawings of the web app, in frontend/src/drawings (README.md there has the rules)."""

import re
from pathlib import Path

import frappe
from frappe.tests import UnitTestCase

SOURCE = Path(frappe.get_app_path("campit")).parent / "frontend" / "src"
DRAWINGS = {path.stem: path.read_text() for path in sorted((SOURCE / "drawings").glob("*.svg"))}
# A color of the page. The green is for a page without the styles of the app, such as the README.
PAGE_COLOR = re.compile(r"none|currentColor|var\(--accent, #168a48\)")


class TestDrawings(UnitTestCase):
	def test_a_drawing_has_no_color_of_its_own(self):
		"""One would stay the same in the dark mode and with the color of another camp."""
		for name, drawing in DRAWINGS.items():
			colors = re.findall(r'(?:fill|stroke)="([^"]*)"', drawing)
			with self.subTest(name):
				self.assertTrue(colors)
				self.assertEqual([color for color in colors if not PAGE_COLOR.fullmatch(color)], [])

	def test_a_screen_reader_skips_a_drawing(self):
		self.assertEqual([name for name, svg in DRAWINGS.items() if 'aria-hidden="true"' not in svg], [])

	def test_a_drawing_stays_small_with_an_older_stylesheet(self):
		"""A browser can keep one for a day or longer, and an SVG without a width fills the page."""
		self.assertEqual(
			[name for name, svg in DRAWINGS.items() if not re.match(r'<svg[^>]* width="\d+"', svg)], []
		)

	def test_the_web_app_knows_each_drawing_by_name(self):
		component = (SOURCE / "components" / "Drawing.vue").read_text()
		self.assertEqual(re.findall(r'\| "([\w-]+)"', component), list(DRAWINGS))

	def test_a_page_shows_only_drawings_that_exist(self):
		"""A missing one shows as the word "undefined", on a page that is seldom empty."""
		shown = {
			name
			for path in SOURCE.rglob("*.vue")
			for name in re.findall(r'(?:<Drawing name|\bdrawing)="([\w-]+)"', path.read_text())
		}
		self.assertTrue(shown)
		self.assertEqual(shown - set(DRAWINGS), set())
