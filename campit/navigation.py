# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The desk of CampIT: who gets its tile, which modules its dock shows a user, and which of them a user finds.

Each module has one sidebar and one workspace of the same name, so a dock entry is open to a user when
that workspace is.
"""

import frappe
from frappe.desk.doctype.dock.dock import permitted_workspaces

from campit.roles import DESK_ROLES


def has_app_permission() -> bool:
	"""Whether the Apps screen shows the CampIT tile."""
	return bool({*DESK_ROLES, "System Manager"}.intersection(frappe.get_roles()))


def extend_bootinfo(bootinfo) -> None:
	"""On each desk load, leave the dock entries that the user can open.

	Frappe would list a module for anyone who reads one of its doctypes, so a nurse would see the office's.
	"""
	rows = bootinfo.get("dock", {}).get("campit", [])
	if not rows:
		return

	shown = permitted_workspaces()
	for row in rows:
		if row["link_to"] not in shown:
			row["hidden"] = 1
