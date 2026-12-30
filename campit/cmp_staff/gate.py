# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The two buttons on the page of a person with which a Camp Manager gives them the gate, or takes it away.

They give and take the role profile Camp Gate Volunteer and nothing else. A role that opens more than the gate is
for a System Manager to give.
"""

import frappe
from frappe import _
from frappe.utils import escape_html

from campit.cmp_staff.duty import lacks_check
from campit.orders import retry_when_busy
from campit.roles import (
	GATE_PROFILE,
	GATE_ROLE,
	STAFF_ROLE,
	grant_camp_access,
	take_camp_access,
	tell_of_kept_roles,
)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def let_work_at_gate(person: str) -> None:
	"""Let *person* check campers in and out on the days of a camp week."""
	login, name = get_login(person)
	grant_camp_access(login, GATE_PROFILE)
	name = frappe.bold(escape_html(name))
	if lacks_check(person):
		# It stays open, unlike an alert, because somebody has to do something about it.
		sentence = _("{0} can work at the gate as soon as their staff checks are complete.")
		frappe.msgprint(sentence.format(name), title=_("Not yet"), indicator="orange")
	else:
		sentence = _("{0} can work at the gate now, on each day of a camp week.")
		frappe.msgprint(sentence.format(name), alert=True, indicator="green")


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def take_gate_away(person: str) -> None:
	"""End the work of *person* at the gate. Whatever else their login opens stays."""
	login, name = get_login(person)
	if GATE_ROLE in take_camp_access(login, GATE_PROFILE, keep=STAFF_ROLE):
		tell_of_kept_roles(name, {GATE_ROLE})


def get_login(person: str) -> tuple[str, str]:
	"""The login and the full name of *person*, for a Camp Manager only."""
	frappe.only_for("Camp Manager")
	login, name = frappe.db.get_value("Cmp Person", person, ["user", "full_name"]) or (None, None)
	if not login:
		frappe.throw(_("This person has no login yet. Choose their account in Login, save, and try again."))
	return login, name
