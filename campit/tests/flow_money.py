# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The paid camp of flow_tests/test_money.py: the camp weeks of flow_camp.py with prices, and a gateway of a name
only. No charge is ever made: the tests stop the browser before the card page, and `take_card` says what a
gateway says after it.
"""

import calendar

import frappe
from frappe.utils import cint, getdate

from campit.checkout import confirm_payment
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.payment_mode import FREE, ONLINE
from campit.tests import flow_camp, flow_groups
from campit.tests.flow_users import check_site, delete
from campit.tests.test_navigation import set_payment_mode

GATEWAY = "Campit Flow Cards"
CODE = "SUNSHINE"


def make(mode: str) -> dict[str, str]:
	"""Make the camp anew, with payments *mode*. Returns {title: name} of the camp weeks, and the `code` of a group
	that pays.
	"""
	remove()
	group = flow_groups.make()
	church = frappe.db.get_value("Cmp Group Reservation", group["group"], "organization")
	settings = frappe.get_doc("Cmp Settings")
	settings.update(
		{
			"payment_mode": mode,
			"payment_gateway": make_gateway() if mode == ONLINE else None,
			"season_start_month": calendar.month_name[getdate().month],
			"balance_due_days_before": 14,
		}
	)
	settings.save()

	discounts = [{"kind": "Sibling", "amount": 50}, {"kind": "Code", "code": CODE, "percent": 50}]
	first = change_week(
		f"{flow_camp.WEEK} 1", 300, deposit_amount=100, cancellation_fee=40, discounts=discounts
	)
	change_week(f"{flow_camp.WEEK} 2", 0)
	together = change_week(flow_groups.GROUP_WEEK, 200)
	frappe.db.set_value("Cmp Group Reservation", group["group"], "payer", "Group Pays")
	assert frappe.db.get_value("Cmp Group Reservation", group["group"], "organization") == church
	return {first.title: first.name, together.title: together.name, **group}


def change_week(title: str, price: float, **values):
	week = frappe.get_doc("Cmp Session", {"title": title})
	for row in week.selections:
		row.price = 0 if row.is_staff else price
	for row in week.items:
		row.price = 20 if price and row.item == "Before Care" else 0
	frappe.flags.campit_sample = True
	week.update(values)
	week.save()
	return week
