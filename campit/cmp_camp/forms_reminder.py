# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The weekly email to everyone who still has a form to fill in before camp."""

import frappe
from frappe.utils import add_days, get_url, getdate, nowdate
from markupsafe import Markup

from campit.cmp_camp import delivery, email_templates
from campit.cmp_camp.audiences import MISSING_FORMS, get_subjects
from campit.cmp_camp.doctype.cmp_communication_consent.cmp_communication_consent import EMAIL
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import CAMP_UPDATES
from campit.cmp_camp.placeholders import PLACEHOLDERS, render
from campit.cmp_camp.recipients import get_reach

FORMS_PAGE = "/camp/forms"


def send_forms_reminder() -> None:
	"""Every Monday morning: one Cmp Message to those who can do something now. A second run sends nothing."""
	if delivery.get_sending_problem(delivery.EMAIL_CHANNEL):
		return
	# A scheduler that was off runs this late, and then the next Monday is too soon.
	sent = {"send_key": ("like", "forms-%"), "creation": (">", add_days(nowdate(), -6))}
	if frappe.db.exists("Cmp Message", sent):
		return
	if not get_reach(get_subjects(MISSING_FORMS, None), EMAIL, CAMP_UPDATES).waiting:
		return

	# The names stay as placeholders, which the message fills in for each reader.
	values = {name: Markup(f"{{{{ {name} }}}}") for name in PLACEHOLDERS}
	values["forms_link"] = get_url(FORMS_PAGE, allow_header_override=False)
	subject, message = email_templates.get_template(email_templates.FORMS_REMINDER)
	year, week, _day = getdate().isocalendar()
	delivery.send_once(
		f"forms-{year}-W{week:02}",
		channel=delivery.EMAIL_CHANNEL,
		purpose=CAMP_UPDATES,
		send_to=MISSING_FORMS,
		subject=render(subject, values),
		message=render(message, values, is_html=True),
	)
