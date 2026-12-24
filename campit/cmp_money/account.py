# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The account of a household or an organization: what it owes, what it paid, and which registration that covers.

An account is a doctype and a name. Nothing is stored about it but its registrations and its payments.
"""

import frappe


def lock_account(doctype: str, name: str) -> None:
	"""Let one request at a time change the money of an account, until it ends."""
	raise NotImplementedError


def allocate(doctype: str, name: str) -> None:
	"""Share out the money of an account to its registrations again, and confirm the held ones that have enough."""
	raise NotImplementedError


def get_balance(doctype: str, name: str) -> frappe._dict:
	"""{owed, paid, balance, credit}."""
	raise NotImplementedError


def get_entries(doctype: str, name: str) -> list[frappe._dict]:
	"""The statement, oldest first: [{date, kind, description, amount, balance, registration, payment, session}].

	*kind* is Charge, Discount, Aid, Sponsor, Adjustment, Fee, Payment or Refund. What the account owes is above
	0, and what it paid is below.
	"""
	raise NotImplementedError


def get_due(doctype: str, name: str) -> frappe._dict:
	"""{amount, due_on, balance}: what the account pays next, and until when."""
	raise NotImplementedError


def get_open_accounts() -> list[frappe._dict]:
	"""The accounts with a balance, a credit or a payment that is on its way."""
	raise NotImplementedError
