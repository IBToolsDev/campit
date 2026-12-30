# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The paid camp of flow_tests/test_money.py: the families and the group of flow_groups.py, camp weeks with
prices, and a card gateway without keys.

No card is ever charged. The tests stop the browser before the page of the gateway, and `charge` keeps what a
gateway keeps after it.
"""

import calendar

import frappe
from frappe.utils import add_years, getdate, now_datetime

from campit.checkout import confirm_payment
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.payment_mode import FREE, ONLINE
from campit.tests import flow_camp, flow_groups
from campit.tests.flow_users import check_site
from campit.tests.money import change_settings
from campit.tests.test_checkout import log_charge
from campit.tests.test_navigation import set_payment_mode

GATEWAY = "Campit Flow Cards"
CODE = "SUNSHINE"
FAMILY_WEEK, FREE_WEEK = f"{flow_camp.WEEK} 1", f"{flow_camp.WEEK} 2"


def make(mode: str) -> dict[str, str]:
	"""Make the camp anew, where families pay by *mode*. Returns {title: name} of the camp weeks, and {code, group}
	of the group, which pays for its campers.
	"""
	remove()
	if not frappe.db.get_default("currency"):
		# Frappe's setup wizard sets it, and a test site often never ran it.
		frappe.db.set_default("currency", "USD")
	group = flow_groups.make()
	change_settings(
		payment_mode=mode,
		payment_gateway=make_gateway() if mode == ONLINE else None,
		season_start_month=calendar.month_name[getdate().month],
		balance_due_days_before=14,
	)
	discounts = [
		{"kind": "Sibling", "amount": 50},
		{"kind": "Code", "code": CODE, "percent": 50},
	]
	set_price(FAMILY_WEEK, 300, deposit_amount=100, cancellation_fee=40, discounts=discounts)
	set_price(flow_groups.GROUP_WEEK, 200)
	frappe.db.set_value("Cmp Group Reservation", group["group"], "payer", "Group Pays")
	weeks = frappe.get_all(
		"Cmp Session", filters={"title": ("like", f"{flow_camp.WEEK}%")}, fields=["title", "name"]
	)
	return {**{week.title: week.name for week in weeks}, **group}


def set_price(title: str, price: float, **values) -> None:
	week = frappe.get_doc("Cmp Session", {"title": title})
	for row in week.selections:
		row.price = 0 if row.is_staff else price
	for row in week.items:
		row.price = 20 if row.item == "Before Care" else 0
	week.update(values)
	# A test site has no email account, which publishing asks for.
	frappe.flags.campit_sample = True
	week.save()


def make_gateway() -> str:
	"""Without keys, so that nothing can be charged and Payments asks Stripe for nothing."""
	if not frappe.db.exists("Stripe Settings", GATEWAY):
		settings = frappe.get_doc({"doctype": "Stripe Settings", "gateway_name": GATEWAY})
		settings.flags.ignore_mandatory = True
		settings.insert()
	return f"Stripe-{GATEWAY}"


def register_in_the_office(title: str = FAMILY_WEEK) -> dict[str, str]:
	"""The office registers Ethan, for the week with a deposit, and nobody has paid it. Returns {registration}."""
	week = frappe.get_doc("Cmp Session", {"title": title})
	ethan = frappe.get_doc("Cmp Person", {"last_name": flow_camp.FAMILY, "first_name": "Ethan"})
	return {"registration": make_registration(week, ethan, by_code=False).name}


def register_in_two_years() -> None:
	"""A year ago for the week with a deposit, and today for the other one."""
	old = register_in_the_office()["registration"]
	frappe.db.set_value("Cmp Registration", old, "creation", add_years(now_datetime(), -1))
	set_price(FREE_WEEK, 80)
	register_in_the_office(FREE_WEEK)


def charge() -> None:
	"""The gateway took the money of the payment that waits, and the camp has not heard of it yet."""
	waiting = {"status": "Pending", "payment_gateway": f"Stripe-{GATEWAY}"}
	payment = frappe.get_last_doc("Cmp Payment", filters=waiting)
	log_charge(payment, payment.amount, integration_request_service="Stripe")


def confirm() -> None:
	"""The camp hears of each charge."""
	for payment in frappe.get_all("Cmp Payment", filters={"status": "Pending"}, pluck="name"):
		confirm_payment(payment)


def help_with(amount: float) -> None:
	"""Camp Finance helps the last family that asked with *amount* of the cost."""
	waiting = {"aid_requested": 1, "aid_answered_on": ("is", "not set")}
	frappe.get_last_doc("Cmp Registration", filters=waiting).award_aid(amount)


def remove() -> None:
	"""Remove it, and make camp free again."""
	check_site()
	set_payment_mode(FREE)
	change_settings(payment_gateway=None)
	gateway = f"Stripe-{GATEWAY}"
	of_the_camp = {"payment_gateway": gateway, "household.family_name": flow_camp.FAMILY}
	for payment in frappe.get_all("Cmp Payment", or_filters=of_the_camp, pluck="name"):
		flow_camp.delete_where("Integration Request", {"reference_docname": payment})
		flow_camp.delete("Cmp Payment", payment)
	flow_groups.remove()
	flow_camp.delete_where("Payment Gateway", {"name": gateway})
	flow_camp.delete_where("Stripe Settings", {"name": GATEWAY})
