# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The reader of a message whose link flow_tests/test_unsubscribe.py opens, made with bench execute."""

import frappe
from frappe.utils.verified_command import get_signed_params

from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import CAMP_UPDATES
from campit.setup.sample_data import delete_documents
from campit.tests.flow_users import check_site
from campit.tests.people import make_person

FAMILY = "Flowreader"
EMAIL_ADDRESS = "flow-reader@example.com"


def make() -> dict[str, str]:
	"""Make the reader anew. Returns {"link": the address at the end of a message to them}."""
	check_site()
	remove()
	reader = make_person("Lydia", 40, last_name=FAMILY, primary_email=EMAIL_ADDRESS)
	values = {"email": EMAIL_ADDRESS, "person": reader.name, "purpose": CAMP_UPDATES}
	return {"link": f"/camp/unsubscribe?{get_signed_params(values)}"}


def remove() -> None:
	check_site()
	delete_documents("Cmp Communication Consent", {"person.last_name": FAMILY})
	delete_documents("Cmp Person", {"last_name": FAMILY})
