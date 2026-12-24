# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Every payment and refund, split by the camp weeks that it paid for, for the bookkeeper."""

from frappe import _

from campit.cmp_money.ledger import get_rows
from campit.cmp_money.tables import is_in_range, money, text
from campit.payment_mode import require_paid


def execute(filters: dict | None = None) -> tuple[list[dict], list[dict]]:
	require_paid()
	columns = [
		text("date", _("Date"), "Date"),
		text("account", _("Account")),
		text("session", _("Camp Week")),
		text("kind", _("Kind")),
		text("gl_code", _("GL Code")),
		money("debit", _("Debit")),
		money("credit", _("Credit")),
		text("method", _("Method")),
		text("reference", _("Reference")),
		{**text("payment", _("Payment"), "Link"), "options": "Cmp Payment"},
	]
	return columns, [row for row in get_rows() if is_in_range(row["date"], filters)]
