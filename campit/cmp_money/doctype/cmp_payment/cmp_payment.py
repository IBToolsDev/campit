# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Money that a household or an organization paid: cash and checks that the office records, and cards."""

from frappe.model.document import Document

PENDING, PAID, REFUNDED, CANCELLED = "Pending", "Paid", "Refunded", "Cancelled"
ONLINE = "Online"


class CmpPayment(Document):
	pass
