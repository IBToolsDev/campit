# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The doctypes that hold children's health and safety data, and who may hold a permission row on each.

A sealed doctype grants no share, export, import, email or delete right and has no System Manager row. It
keeps Track Views on and Track Changes off (a Version row copies the data to every System Manager), has no
global search field, no web view, no Web Form and no place on a dashboard.
campit/tests/test_sealed_hygiene.py checks each of these for each sealed doctype that exists.

Frappe copies the whole request into its Error Log when a server error happens. So each method that takes or
returns such data has `@sealed_request`.
"""

import traceback
from collections.abc import Callable
from functools import wraps
from pathlib import Path

import frappe
from frappe import _

SEALED_DOCTYPES: dict[str, tuple[str, ...]] = {
	"Cmp Health Profile": ("Camp Health",),
	"Cmp Medication": ("Camp Health",),
	"Cmp Medication Dose": ("Camp Health",),
	"Cmp Health Visit": ("Camp Health",),
	"Cmp Incident": ("Camp Manager", "Camp Health", "Camp Safeguarding"),
	"Cmp Incident Person": ("Camp Manager", "Camp Health", "Camp Safeguarding"),
	"Cmp Pickup Restriction": ("Camp Manager",),
	"Cmp Background Check": ("Camp Manager",),
}
# The Health Sheet and the MAR Sheet print from these two. No other sealed doctype prints.
PRINTABLE_DOCTYPES = ("Cmp Health Profile", "Cmp Medication")

# What a method refuses by itself, and what `orders.retry_when_busy` tries again.
EXPECTED_ERRORS = (
	frappe.ValidationError,
	frappe.PermissionError,
	frappe.QueryDeadlockError,
	frappe.QueryTimeoutError,
)


class SealedError(Exception):
	"""A server error whose cause Frappe must not write down."""

	http_status_code = 500
	skip_error_log = True


def sealed_request(function: Callable) -> Callable:
	"""Put a fixed sentence in place of an unexpected error of *function*, whose text can hold health data.

	The file log of CampIT keeps where it happened. It goes under `orders.retry_when_busy`.
	"""

	@wraps(function)
	def run(*args, **kwargs):
		try:
			return function(*args, **kwargs)
		except EXPECTED_ERRORS:
			raise
		except Exception as error:
			place = traceback.extract_tb(error.__traceback__)[-1]
			frappe.logger("campit").error(
				f"{function.__name__}: {type(error).__name__} in {Path(place.filename).name}, line {place.lineno}"
			)
		frappe.throw(_("Something went wrong at the camp's website. Please try again."), SealedError)

	return run
