# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each text of a script reaches main.pot through the extractors that generate it.

Frappe's JavaScript extractor can lose its place at a template string inside another one, for example one
with a quote, and then drops every later __() of that file without a word.
"""

import io
from pathlib import Path

import frappe
from frappe.gettext.extractors import javascript
from frappe.gettext.translate import get_method_map
from frappe.tests import UnitTestCase

from campit.gettext_extractors import ESCAPE, VUE_CALL, extract_vue

ROOT = Path(frappe.get_app_path("campit")).parent


def get_texts(code: str) -> set[str]:
	"""The literal text of each __() call that a plain search finds."""
	return {
		ESCAPE.sub(r"\1", match["message"])
		for match in VUE_CALL.finditer(code)
		if not (match["quote"] == "`" and "${" in match["message"])
	}


def get_lost_texts(code: str, extract) -> set[str]:
	found = extract(io.BytesIO(code.encode()), ["__"], (), {})
	return get_texts(code) - {message for _line, _function, message, _comments in found}


def get_scripts() -> list[Path]:
	paths = [*ROOT.glob("frontend/src/**/*"), *ROOT.glob("campit/**/*")]
	return [
		path
		for path in paths
		if path.suffix in (".js", ".ts", ".vue")
		and ROOT / "campit" / "public" / "frontend" not in path.parents
	]


class TestTranslationExtraction(UnitTestCase):
	def test_every_text_of_a_script_is_extracted(self):
		lost = {
			str(path.relative_to(ROOT)): sorted(texts)
			for path in get_scripts()
			if (
				texts := get_lost_texts(
					path.read_text(), extract_vue if path.suffix == ".vue" else javascript.extract
				)
			)
		}
		self.assertEqual(lost, {}, "Do not put a template string inside another one")

	def test_the_check_finds_a_text_behind_a_nested_template_string(self):
		code = 'const a = `x ${b ? `"` : ""}`;\nconst d = __("Lost");\n'

		self.assertEqual(get_lost_texts(code, javascript.extract), {"Lost"})

	def test_the_web_apps_files_have_their_extractors(self):
		methods = dict(get_method_map("campit"))

		self.assertIn("frontend/src/**.ts", methods)
		self.assertEqual(methods["frontend/src/**.vue"], "campit.gettext_extractors.extract_vue")
