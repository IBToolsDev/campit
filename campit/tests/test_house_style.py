# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""No file of the repository holds an em dash or an en dash. Rewrite the sentence instead."""

import os
import re
from collections.abc import Iterator

from frappe.tests import UnitTestCase

from campit.tests.shipped import APP_DIR

# Built from parts, so that this file passes its own check: the two characters, entities and escapes.
DASHES = re.compile("|".join([f"[{chr(0x2014)}{chr(0x2013)}]", "&[mn]" + "dash;", r"\\u201[34]"]))
SCANNED = (
	".py",
	".md",
	".html",
	".js",
	".ts",
	".vue",
	".json",
	".txt",
	".css",
	".svg",
	".toml",
	".yml",
	".csv",
)
# Packages, and what frontend/ builds from them.
SKIPPED = {
	".git",
	"node_modules",
	"__pycache__",
	"frontend/yarn.lock",
	"campit/public/frontend",
	"campit/www/camp_app.html",
}


def scanned_files() -> Iterator[str]:
	repository = str(APP_DIR.parent)
	for root, folders, files in os.walk(repository):
		relative = os.path.relpath(root, repository)
		folders[:] = [
			name
			for name in folders
			if name not in SKIPPED and os.path.normpath(f"{relative}/{name}") not in SKIPPED
		]
		for name in files:
			if name.endswith(SCANNED) and os.path.normpath(f"{relative}/{name}") not in SKIPPED:
				yield os.path.join(root, name)


class TestNoDashes(UnitTestCase):
	def test_no_file_holds_a_dash(self):
		found = []
		for path in scanned_files():
			with open(path, encoding="utf-8") as file:
				found += [
					f"{os.path.relpath(path, APP_DIR.parent)}:{number}"
					for number, line in enumerate(file, start=1)
					if DASHES.search(line)
				]
		self.assertEqual(found, [])

	def test_each_way_to_write_a_dash_is_found(self):
		for text in (chr(0x2014), chr(0x2013), "&m" + "dash;", "\\" + "u2013"):
			with self.subTest(text=repr(text)):
				self.assertTrue(DASHES.search(f"one {text} two"))
