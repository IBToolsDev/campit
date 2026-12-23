# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_to_date, get_datetime, now_datetime

EMAIL, SMS, PUSH, PHONE, POST = "Email", "SMS", "Push", "Phone", "Post"
GIVEN, WITHDRAWN = "Given", "Withdrawn"
# How a person said it: on the web app, or with the link in an email. The office chooses one of the others.
CAMP_APP, UNSUBSCRIBE_LINK = "Camp App", "Unsubscribe Link"

# How far the clock of an office computer may run ahead.
CLOCK_SKEW_MINUTES = 5


class CmpCommunicationConsent(Document):
	"""A yes or a no, which stays as it was said. campit/cmp_camp/consent.py tells what counts."""

	def validate(self):
		if not self.is_new():
			return
		if get_datetime(self.recorded_on) > add_to_date(now_datetime(), minutes=CLOCK_SKEW_MINUTES):
			# The last one counts, so it would outrank every answer until then.
			frappe.throw(_("Recorded On is in the future."))
		if self.channel != SMS:
			self.phone = None
		elif not self.phone:
			self.phone = frappe.db.get_value("Cmp Person", self.person, "primary_phone")
			if not self.phone and self.status == GIVEN:
				frappe.throw(_("Enter the phone number that the texts may go to."))
