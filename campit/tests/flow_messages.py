# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The messages that flow_tests/test_messages.py opens in the office, made with bench execute."""

import frappe
from frappe.utils import add_days, now_datetime

from campit.cmp_camp.delivery import SCHEDULED, SENT
from campit.cmp_camp.derived import ADULT
from campit.setup.sample_data import delete_documents
from campit.tests.flow_users import check_site
from campit.tests.people import make_household, make_person

FAMILY = "Flowmessage"


def make() -> dict[str, str]:
	"""Make them anew. Returns {status: name} of one that waits for its time and of one that was sent before its
	reader came.
	"""
	check_site()
	remove()
	reader = make_person("Lydia", 40, last_name=FAMILY, primary_email="flow-message@example.com")
	household = make_household(FAMILY, {reader.name: ADULT})
	return {status: make_message(household.name, status) for status in (SCHEDULED, SENT)}


def make_message(household: str, status: str) -> str:
	message = frappe.get_doc(
		{
			"doctype": "Cmp Message",
			"send_to": "One Household",
			"household": household,
			"subject": f"{FAMILY} {status}",
			"message": "<p>Hello</p>",
			"send_after": add_days(now_datetime(), 1),
		}
	).insert()
	message.save_by_code(status=status)
	return message.name


def remove() -> None:
	check_site()
	delete_documents("Cmp Message", {"subject": ("like", f"{FAMILY}%")})
	delete_documents("Cmp Household", {"family_name": FAMILY})
	delete_documents("Cmp Person", {"last_name": FAMILY})
