# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Shipped JSON that migrate or a user would trip over, with no error."""

from datetime import datetime

from frappe.tests import UnitTestCase
from frappe.utils import get_datetime

from campit.tests.shipped import get_records


def get_problems(record: dict, now: datetime) -> list[str]:
	problems = []
	# Migrate skips a file that is older than its row, so a time to come hides each edit made before it.
	if record.get("modified") and get_datetime(record["modified"]) > now:
		problems.append("set modified to the current time")
	if record["doctype"] == "DocType" and not record.get("description"):
		problems.append("add a description")
	# The /camp pages take what families send, with their own checks.
	if record["doctype"] == "Web Form":
		problems.append("Campit ships no Web Form")
	return problems


class TestShippedRecords(UnitTestCase):
	def test_every_record_is_sound(self):
		now = datetime.now()
		found = {
			f"{path} {record.get('name')}": problems
			for path, record in get_records()
			if (problems := get_problems(record, now))
		}
		self.assertEqual(found, {})

	def test_a_breach_is_found(self):
		now = datetime(2026, 1, 1, 12)
		self.assertEqual(
			get_problems({"doctype": "DocType", "modified": "2026-01-01 12:00:01"}, now),
			["set modified to the current time", "add a description"],
		)
		self.assertEqual(get_problems({"doctype": "Web Form"}, now), ["Campit ships no Web Form"])
