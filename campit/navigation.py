# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The desk of Campit: who gets its tile, which modules its dock shows a user, what Free mode and a switch that is off
hide, and the English names of its doctypes and modules in every language.

Each module has one sidebar and one workspace of the same name, so a dock entry is open to a user when
that workspace is.
"""

import frappe
from frappe.desk import desktop
from frappe.desk.doctype.dock.dock import permitted_workspaces
from frappe.translate import get_translations_from_apps

from campit.cmp_staff.duty import is_health_center_on
from campit.payment_mode import is_paid
from campit.roles import DESK_ROLES

# Gone while camp is free. The dock entry and the sidebar of a module go with its workspace.
MONEY_WORKSPACES = ("Camp Money", "Camp Manual: Money")
MONEY_DOCTYPES = ("Cmp Payment",)
# Gone from the sidebars, the workspaces and the search while the switch of Cmp Settings is off: doctypes, reports and
# pages.
SWITCHED_LINKS = {
	"enable_decisions": ("Cmp Decision", "Camp Decisions"),
	"enable_health_center": (
		"Cmp Medication Dose",
		"Cmp Health Visit",
		"Camp Health Log",
		"Camp Medications by Pass Time",
		"Camp Missed Doses",
	),
}
# The number cards that go with them. The health forms and the allergies stay, because a camp without a health center
# has them too.
SWITCHED_CARDS = {
	"enable_health_center": (
		"Camp Health Center Now",
		"Camp Health Missed Doses",
		"Camp Open Health Visits",
		"Camp Medications Pending",
		"Camp Medicines With the Nurse",
	),
}


def has_app_permission() -> bool:
	"""Whether the Apps screen shows the Campit tile."""
	roles = {*DESK_ROLES, "System Manager"}
	if not is_paid():
		# A treasurer has nothing to open while camp is free.
		roles.discard("Camp Finance")
	return bool(roles.intersection(frappe.get_roles()))


def extend_bootinfo(bootinfo) -> None:
	"""On each desk load: name the doctypes, tell the forms whether money and the health center show, and leave what the
	user can open.

	Frappe would list a module for anyone who reads one of its doctypes, so a nurse would see the office's.
	"""
	add_english_names(bootinfo.setdefault("__messages", {}))

	# Data Import is for System Managers, so a list shows nobody else its button Import.
	if not frappe.has_permission("Data Import", "create"):
		user = bootinfo.user
		user.can_import = [doctype for doctype in user.can_import if not doctype.startswith("Cmp ")]

	hide_switched_links(bootinfo)
	bootinfo.campit_health_center = is_health_center_on()

	paid = bootinfo.campit_paid = is_paid()
	if not paid:
		# No form then shows its connection to them, and the search bar finds no list and no report.
		rights = bootinfo.get("user") or {}
		for right in [right for right in rights if right.startswith("can_")]:
			rights[right] = [doctype for doctype in rights[right] if doctype not in MONEY_DOCTYPES]
		# A new dictionary, because Frappe may still use this one in the same request.
		bootinfo.allowed_reports = {
			name: report
			for name, report in (bootinfo.get("allowed_reports") or {}).items()
			if report.get("ref_doctype") not in MONEY_DOCTYPES
		}
	rows = bootinfo.get("dock", {}).get("campit", [])
	if not rows:
		return

	# A Workspace Manager may open a hidden workspace, so money is left out by name too.
	shown = permitted_workspaces() - (set() if paid else set(MONEY_WORKSPACES))
	for row in rows:
		if row["link_to"] not in shown:
			row["hidden"] = 1


def hide_switched_links(bootinfo) -> None:
	hidden = get_switched_off(SWITCHED_LINKS)
	for sidebar in bootinfo.get("module_sidebars", {}).values():
		sidebar["items"] = [item for item in sidebar["items"] if item["link_to"] not in hidden]
	# A new dictionary, because Frappe may still use this one in the same request.
	reports = bootinfo.get("allowed_reports") or {}
	bootinfo.allowed_reports = {name: report for name, report in reports.items() if name not in hidden}


def get_switched_off(tools: dict[str, tuple[str, ...]]) -> set[str]:
	"""The names in *tools*, SWITCHED_LINKS or SWITCHED_CARDS, whose switch is off."""
	settings = frappe.get_cached_doc("Cmp Settings")
	return {name for switch, names in tools.items() if not settings.get(switch) for name in names}


@frappe.whitelist(methods=["GET"])
@frappe.read_only()
def get_desktop_page(page: str) -> dict:
	"""What a workspace shows its reader, without the tools whose switch is off.

	It replaces Frappe's `get_desktop_page` (override_whitelisted_methods), which shows a number card and a report to
	everyone who may read their records, and each number card and chart to a System Manager, whom Campit's refuse.
	"""
	found = desktop.get_desktop_page(page)
	# Frappe answers {} for a workspace that is gone.
	if found:
		links, cards = get_switched_off(SWITCHED_LINKS), get_switched_off(SWITCHED_CARDS)
		shortcuts, numbers, charts = found["shortcuts"], found["number_cards"], found["charts"]
		shortcuts["items"] = [row for row in shortcuts["items"] if row.get("link_to") not in links]
		numbers["items"] = [
			row
			for row in numbers["items"]
			if row.get("number_card_name") not in cards and can_count(row.get("number_card_name"))
		]
		charts["items"] = [row for row in charts["items"] if can_draw(row.get("chart_name"))]
	return found


def can_count(card: str) -> bool:
	"""Whether the user may read what the number card counts."""
	doctype = frappe.get_cached_value("Number Card", card, "document_type")
	return not (doctype or "").startswith("Cmp ") or frappe.has_permission(doctype, "read")


def can_draw(chart: str) -> bool:
	"""Whether the user may read the report that the chart draws."""
	report = frappe.get_cached_value("Dashboard Chart", chart, "report_name")
	return not report or frappe.get_cached_doc("Report", report).is_permitted()


def add_english_names(messages: dict) -> None:
	"""Show "Person" and not "Cmp Person" where the user's language has no translation of the name. Frappe
	reads translations/en.csv for English only.
	"""
	for name, label in get_translations_from_apps("en", ["campit"]).items():
		if name.startswith("Cmp "):
			messages.setdefault(name, label)


def apply_payment_mode(doc=None, method: str | None = None) -> None:
	"""Hide the money workspaces and the statements to print while camp is free, and show them when it is not.

	Runs when Cmp Settings is saved, after install and after each migrate, which can add a money workspace.
	"""
	hidden = 0 if is_paid() else 1
	for name in MONEY_WORKSPACES:
		if frappe.db.exists("Workspace", name):
			# Leaves `modified`, so that migrate still imports a newer shipped file.
			frappe.db.set_value("Workspace", name, "is_hidden", hidden, update_modified=False)

	statements = {"module": "Cmp Money", "standard": "Yes", "disabled": not hidden}
	for row in frappe.get_all("Print Format", filters=statements, fields=["name", "doc_type"]):
		frappe.db.set_value("Print Format", row.name, "disabled", hidden, update_modified=False)
		frappe.clear_cache(doctype=row.doc_type)

	# The desk keeps each user's boot, so that one reload shows the change.
	frappe.cache.delete_key("bootinfo")


def hide_money_in_print(doc, method: str | None = None, settings=None) -> None:
	"""before_print: leave the money fields out while camp is free, and for someone on the staff, who pays nothing.
	Frappe prints a field, and "$ 0.00" too, without reading its depends_on.
	"""
	hidden = not is_paid() or bool(doc.get("is_staff"))
	metas = [doc.meta, *(frappe.get_meta(table.options) for table in doc.meta.get_table_fields())]
	for field in (field for meta in metas for field in meta.fields):
		if "campit_paid" in (field.depends_on or ""):
			# Set each time, because Frappe keeps the meta for the next print.
			field.set("__print_hide", hidden)


class ListedRolesOnly:
	"""Added to Module Onboarding. Frappe shows each checklist to a System Manager too, who may not be able to
	open a single step of Campit's.
	"""

	def get_allowed_roles(self) -> list[str]:
		if self.module.startswith("Cmp "):
			return [row.role for row in self.allow_roles]
		return super().get_allowed_roles()
