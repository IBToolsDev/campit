# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rules for lists and forms, each of which breaks with no error."""

import re

from frappe.tests import UnitTestCase

from campit.tests.shipped import get_doctypes, get_list_script

MAX_LIST_COLUMNS = 6
MAX_STANDARD_FILTERS = 4
# A search of people reads each search field: names, email and phone.
MAX_SEARCH_FIELDS = {"Cmp Person": 5}
CLIPPED_IN_A_LIST = {
	"Code",
	"Geolocation",
	"HTML Editor",
	"Long Text",
	"Markdown Editor",
	"Small Text",
	"Table",
	"Table MultiSelect",
	"Text",
	"Text Editor",
}
# The desk draws help as HTML, so a placeholder such as <name> vanishes as an unknown tag.
HELP_TAGS = {"a", "b", "br", "code", "em", "i", "strong"}


def get_problems(name: str, data: dict, list_script: str = "") -> list[str]:
	fields = data.get("fields", [])
	problems = [
		f"{field['fieldname']}: no <{tag}> in help text"
		for field in fields
		for tag in re.findall(r"</?([A-Za-z][\w-]*)", field.get("description") or "")
		if tag.lower() not in HELP_TAGS
	]
	if data.get("istable") or data.get("issingle"):
		return problems

	columns = [field for field in fields if field.get("in_list_view")]
	if len(columns) > MAX_LIST_COLUMNS:
		problems.append(f"at most {MAX_LIST_COLUMNS} list columns")
	problems += [
		f"{field['fieldname']}: a {field['fieldtype']} is no list column"
		for field in columns
		if field["fieldtype"] in CLIPPED_IN_A_LIST
	]
	if sum(bool(field.get("in_standard_filter")) for field in fields) > MAX_STANDARD_FILTERS:
		problems.append(f"at most {MAX_STANDARD_FILTERS} standard filters")
	if len([part for part in (data.get("search_fields") or "").split(",") if part.strip()]) > (
		MAX_SEARCH_FIELDS.get(name, 3)
	):
		problems.append("too many search fields")
	if data.get("sort_field") == "modified":
		problems.append("a list sorted by last change reshuffles on each edit")

	has_status = any(f["fieldname"] == "status" and f["fieldtype"] in ("Link", "Select") for f in fields)
	if has_status and not (data.get("states") or "get_indicator" in list_script):
		problems.append("give each status a color")
	# A numbered ID means nothing to a camp volunteer.
	is_numbered = "#" in (data.get("autoname") or "") or data.get("autoname") == "naming_series:"
	if is_numbered and not (data.get("title_field") and data.get("show_title_field_in_link")):
		problems.append("set a Title Field with Show Title in Link Fields")
	return problems


class TestDeskUi(UnitTestCase):
	def test_every_list_and_form_keeps_the_rules(self):
		found = {
			name: problems
			for name, data in get_doctypes().items()
			if (problems := get_problems(name, data, get_list_script(name)))
		}
		self.assertEqual(found, {})

	def test_each_breach_is_found(self):
		column = {"fieldtype": "Data", "in_list_view": 1, "in_standard_filter": 1}
		data = {
			"autoname": "naming_series:",
			"search_fields": "a, b, c, d",
			"sort_field": "modified",
			"fields": [
				*({**column, "fieldname": f"f{number}"} for number in range(6)),
				{"fieldname": "notes", "fieldtype": "Text", "in_list_view": 1, "description": "Type <name>"},
				{"fieldname": "status", "fieldtype": "Select"},
			],
		}
		self.assertEqual(
			get_problems("Cmp Cabin", data),
			[
				"notes: no <name> in help text",
				"at most 6 list columns",
				"notes: a Text is no list column",
				"at most 4 standard filters",
				"too many search fields",
				"a list sorted by last change reshuffles on each edit",
				"give each status a color",
				"set a Title Field with Show Title in Link Fields",
			],
		)
