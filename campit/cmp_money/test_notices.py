# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Notices for Camp Finance: one for each thing to look at, and only for them."""

import frappe
from frappe.tests import IntegrationTestCase

from campit.cmp_money.notices import notify_finance
from campit.tests.people import make_user


class TestNotices(IntegrationTestCase):
	def test_camp_finance_gets_one_notice_until_it_is_read(self):
		treasurer, office = make_user("Camp Treasurer"), make_user("Camp Office")

		def notify() -> list[str]:
			notify_finance("Cmp Settings", "Cmp Settings", "Choose a Payment Gateway.")
			return frappe.get_all("Notification Log", filters={"for_user": treasurer}, pluck="name")

		[first] = notify()
		self.assertEqual(notify(), [first])
		frappe.db.set_value("Notification Log", first, "read", 1)
		self.assertEqual(len(notify()), 2)
		self.assertFalse(frappe.db.exists("Notification Log", {"for_user": office}))
