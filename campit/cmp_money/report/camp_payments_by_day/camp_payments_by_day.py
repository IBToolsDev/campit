# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The money that came in and went back on each day, by method: what the drawer and the bank should show."""

from collections import defaultdict

from frappe import _

from campit.cmp_money.account import EVERY, HOUSEHOLD, ORGANIZATION, get_payments, get_refunds
from campit.cmp_money.amounts import round_money
from campit.cmp_money.tables import is_in_range, money, text
from campit.payment_mode import require_paid


def execute(filters: dict | None = None) -> tuple[list[dict], list[dict]]:
	require_paid()
	days = defaultdict(lambda: [0, 0.0, 0.0])
	payments = get_payments(HOUSEHOLD, EVERY) + get_payments(ORGANIZATION, EVERY)
	refunds = get_refunds(payments)
	for payment in payments:
		if is_in_range(payment.received_on, filters):
			day = days[payment.received_on, payment.payment_method]
			day[0] += 1
			day[1] += payment.amount
		for refund in refunds[payment.name]:
			if is_in_range(refund.refunded_on, filters):
				days[refund.refunded_on, payment.payment_method][2] += refund.amount

	columns = [
		text("date", _("Date"), "Date"),
		text("method", _("Method")),
		text("count", _("Payments"), "Int"),
		money("received", _("Received")),
		money("refunded", _("Refunded")),
		money("net", _("Net")),
	]
	data = [
		{
			"date": day,
			"method": _(method),
			"count": count,
			"received": round_money(received),
			"refunded": round_money(refunded),
			"net": round_money(received - refunded),
		}
		for (day, method), (count, received, refunded) in sorted(days.items())
	]
	return columns, data
