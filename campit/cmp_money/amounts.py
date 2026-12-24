# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What one registration costs: its price, extras and discount, worked out from its camp week."""

from frappe.model.document import Document


def set_amounts(registration: Document, session: Document, earlier: list[dict]) -> None:
	"""Set the price, the prices of the extras, the discount and the amount due of *registration*.

	*earlier* holds {attendee, household, event} of the registrations that count for Sibling and Multi-Session.
	"""
	raise NotImplementedError


def get_deposit(registration: Document, session: Document) -> float:
	"""What the family pays to get the place: the deposit of *session*, or everything when it has none."""
	raise NotImplementedError


def is_freely_given(session: Document) -> bool:
	"""True when a Freely Given discount takes off the whole price for everyone."""
	raise NotImplementedError
