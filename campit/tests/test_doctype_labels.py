# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Each CampIT DocType and module has a "Cmp " name and an English label in translations/en.csv."""

import csv
import json
from pathlib import Path

import frappe
from frappe import _
from frappe.tests import IntegrationTestCase

from campit.navigation import extend_bootinfo

APP_DIR = Path(frappe.get_app_path("campit"))
PREFIX = "Cmp "


def read_labels() -> list[tuple[str, str]]:
	with open(APP_DIR / "translations" / "en.csv", newline="", encoding="utf-8") as handle:
		return [(row[0], row[1]) for row in csv.reader(handle)]


def read_names() -> list[str]:
	"""The modules, and the name in the JSON file of each DocType."""
	names = (APP_DIR / "modules.txt").read_text().splitlines()
	for path in APP_DIR.glob("*/doctype/*/*.json"):
		data = json.loads(path.read_text())
		if isinstance(data, dict) and data.get("doctype") == "DocType":
			names.append(data["name"])
	return [name for name in names if name]


class TestDoctypeLabels(IntegrationTestCase):
	def test_every_doctype_and_module_has_the_prefix_and_one_label(self):
		keys = [key for key, _label in read_labels()]

		for name in read_names():
			with self.subTest(name):
				self.assertTrue(name.startswith(PREFIX), f"{name} needs the {PREFIX!r} prefix")
				self.assertEqual(keys.count(name), 1, f"{name} needs exactly one row in en.csv")

	def test_en_csv_has_only_campit_names(self):
		unknown = {key for key, _label in read_labels()} - set(read_names())

		self.assertEqual(sorted(unknown), [], "A stale row, or one that relabels another app")

	def test_labels_are_plain_and_unique(self):
		labels = [label for _key, label in read_labels()]

		self.assertTrue(all(labels), "A label is empty")
		self.assertEqual(len(labels), len(set(labels)), "Two names share one label")
		self.assertEqual([label for label in labels if label.startswith(PREFIX)], [])

	def test_english_shows_the_label(self):
		# Built from parts, so that the string extractor does not add a test-only text to main.pot.
		name = PREFIX + "Money"

		self.assertEqual(_(name, lang="en"), "Money")

	def test_a_language_without_a_translation_shows_the_english_name(self):
		# A translation of the language stays.
		translated, untranslated = PREFIX + "Household", PREFIX + "Money"
		bootinfo = frappe._dict(__messages={translated: "Hogar"})

		extend_bootinfo(bootinfo)

		self.assertEqual(bootinfo["__messages"][untranslated], "Money")
		self.assertEqual(bootinfo["__messages"][translated], "Hogar")
