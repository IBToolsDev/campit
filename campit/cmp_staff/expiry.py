# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The daily jobs about staff checks that end. Who is cleared does not depend on them (clearance.py)."""

import frappe
from frappe.utils import add_days, format_date, nowdate

from campit.cmp_camp import email_templates
from campit.cmp_camp.delivery import store
from campit.cmp_camp.placeholders import get_person_values, render
from campit.cmp_camp.sending import get_copies, queue_email
from campit.cmp_camp.staff import get_staff_registrations
from campit.cmp_staff.clearance import CHECK, CHECK_TYPE, Checks
from campit.cmp_staff.doctype.cmp_background_check.cmp_background_check import CLEARED, EXPIRED
from campit.public_pages import can_send_email
from campit.sealed import sealed_request

# So many days before Expires On, whoever serves at camp gets an email.
REMINDER_DAYS = 30


@sealed_request
def expire_checks() -> None:
	"""Daily job: show the checks that have ended as Expired in the list of the office. Nobody is cleared or not by it."""
	over = {"status": CLEARED, "expires_on": ("<", nowdate())}
	frappe.db.set_value(CHECK, over, "status", EXPIRED)


@sealed_request
def send_expiry_reminders() -> None:
	"""Daily job: write once about each check that ends soon to those who serve in a camp week that is not over.

	A check for which nobody gets an email yet stays, for someone whom the office places later.
	"""
	if not can_send_email():
		return
	ending = {
		"status": CLEARED,
		"expires_on": ("between", [nowdate(), add_days(nowdate(), REMINDER_DAYS)]),
		"reminded_on": ("is", "not set"),
	}
	for name in frappe.get_all(CHECK, filters=ending, pluck="name", order_by="name"):
		try:
			# Locked, and as it is stored by now: another run, or the office, may have been here.
			fields = ["name", "person", "check_type", "expires_on"]
			check = frappe.db.get_value(
				CHECK, {**ending, "name": name}, fields, as_dict=True, for_update=True
			)
			if check:
				remind(check)
			store()
		except Exception:
			frappe.db.rollback()
			# Error Log keeps only where it happened (`sealed.empty_error_log`).
			frappe.log_error("Campit reminder of a staff check")


def remind(check: frappe._dict) -> None:
	"""Tell the readers of *check*, which is locked, that it ends.

	Without a copy on a timeline, which more people read than the check, and not longer in the Email Queue than needed.
	"""
	is_active = frappe.db.get_value(CHECK_TYPE, check.check_type, "is_active")
	if not is_active or Checks([check.person]).newest[check.person, check.check_type].name != check.name:
		return
	recipients = list(
		get_copies(get_staff_registrations({"attendee": check.person, "event.end_date": (">=", nowdate())}))
	)
	if not recipients:
		return

	frappe.db.set_value(CHECK, check.name, "reminded_on", nowdate(), update_modified=False)
	subject, message = email_templates.get_template(email_templates.CHECK_EXPIRING)
	names = get_person_values([recipient.person for recipient in recipients])
	values = {
		"staff_member": frappe.db.get_value("Cmp Person", check.person, "first_name"),
		"staff_check": check.check_type,
		"last_day": format_date(check.expires_on, "medium"),
	}
	for recipient in recipients:
		filled = {**names[recipient.person], **values}
		queue_email(
			recipient.address,
			render(subject, filled),
			render(message, filled, is_html=True),
			redact_message_after_send=True,
		)
