# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The day code: four signs that a household gets with the first child who arrives at a day camp on a day.

It finds the card of the family at the gate faster, and only on that day. It proves nothing: a child leaves with an
adult who may take them, code or no code (campit/depart.py). Two households can have the same code, and then the gate
sees both cards.
"""

import secrets
from collections.abc import Iterable

import frappe
from frappe.utils import nowdate

from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE
from campit.cmp_camp.on_site import CHECK_IN, is_day_session
from campit.cmp_camp.pickup import get_all_restricted_children

# No 0, O, 1, I or L, which look the same on a phone. Without vowels no code is a word.
SIGNS = "BCDFGHJKMNPQRSTVWXZ23456789"
LENGTH = 4


def is_on(session: frappe._dict) -> bool:
	"""True when the families of this camp week get a code: it has no nights, and the camp uses codes."""
	return bool(is_day_session(session) and frappe.get_cached_doc("Cmp Settings").security_codes)


def get_day_code(household: str) -> str:
	"""The code of *household* for today, a new one when it has none. The caller holds the lock of the household."""
	return get_day_codes([household]).get(household) or "".join(secrets.choice(SIGNS) for _ in range(LENGTH))


def get_day_codes(households: Iterable[str]) -> dict[str, str]:
	"""{household: its code of today}, also after the check-in that made it was undone."""
	rows = frappe.get_all(
		CHECK_IN,
		filters={**get_filters(), "registration.household": ("in", list(households))},
		fields=["registration.household as household", "security_code"],
		as_list=True,
	)
	return dict(rows)


def find_households(code: str) -> list[str]:
	"""The households whose code of today is *code*, in whatever way someone typed it."""
	code = "".join(code.split()).upper()
	if len(code) != LENGTH or not set(code) <= set(SIGNS):
		return []
	filters = {**get_filters(), "security_code": code}
	return frappe.get_all(CHECK_IN, filters=filters, pluck="registration.household", distinct=True)


def get_codes_to_read(person: str, registrations: Iterable[frappe._dict]) -> dict[str, str]:
	"""{registration: the code} for *person*, a guardian of the children in *registrations*, while each child is here.

	Someone whom a pickup restriction keeps from one child of the household reads none, because the code finds the
	card of all of them.
	"""
	households = {row.name: row.household for row in registrations}
	filters = {**get_filters(), "status": ON_SITE, "registration": ("in", list(households))}
	codes = dict(
		frappe.get_all(CHECK_IN, filters=filters, fields=["registration", "security_code"], as_list=True)
	)
	if not codes:
		return {}
	kept = list(get_all_restricted_children([person])[person])
	members = {"parent": ("in", list(households.values())), "member": ("in", kept)}
	closed = frappe.get_all("Cmp Household Member", filters=members, pluck="parent")
	return {name: code for name, code in codes.items() if households[name] not in closed}


def get_filters() -> dict:
	return {"arrived_on": (">=", nowdate()), "security_code": ("is", "set")}
