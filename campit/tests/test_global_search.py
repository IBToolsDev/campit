# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The search bar shows the fields in global search to everyone who may open the record."""

from frappe.tests import UnitTestCase

from campit.tests.shipped import get_doctypes


def get_refused_fields(data: dict) -> list[str]:
	"""Only the title is searched, and never one that a higher permission level hides."""
	return [
		field["fieldname"]
		for field in data.get("fields", [])
		if field.get("in_global_search")
		and (field["fieldname"] != data.get("title_field") or field.get("permlevel"))
	]


class TestGlobalSearch(UnitTestCase):
	def test_only_titles_are_searched(self):
		found = {
			name: fields for name, data in get_doctypes().items() if (fields := get_refused_fields(data))
		}
		self.assertEqual(found, {})

	def test_another_field_in_search_is_found(self):
		fields = [
			{"fieldname": "title", "in_global_search": 1},
			{"fieldname": "primary_email", "in_global_search": 1},
		]
		self.assertEqual(get_refused_fields({"title_field": "title", "fields": fields}), ["primary_email"])
