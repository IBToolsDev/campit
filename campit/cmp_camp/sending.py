# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The messages about registrations.

The code that changes a registration queues one of these two, and it runs in the background once the change is
stored. So neither one ever undoes a registration, and it reads the registration as it is by then.
"""


def send_order(order_key: str) -> None:
	"""Tell the guardians what one order gave: the registrations with *order_key*, each with its status."""


def send_change(registration: str, kind: str) -> None:
	"""Tell the guardians that *registration* changed.

	*kind* is Promoted, Cancelled, Declined, Approved, Reinstated or Moved.
	"""
