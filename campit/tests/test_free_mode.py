# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Free mode shows no money: a money field, method, report or card that a later change adds hides with it.

A field reads frappe.boot.campit_paid, a print has a hook of its own, a method or report calls require_paid(), and
a card sits only on a money workspace, which Free mode hides.
"""

from frappe import scrub
from frappe.tests import UnitTestCase

from campit import hooks
from campit.navigation import MONEY_WORKSPACES
from campit.tests.shipped import AppSource, get_app_source, get_call_name, get_doctypes, get_shipped

MONEY_MODULE = "Cmp Money"
# Words of a fieldname, function name or report name that mean money.
MONEY_WORDS = set(
	"aid amount balance balances charge checkout cost deposit discount discounts fee fees gateway gl paid pay"
	" payer payment payments price refund refunded revenue sponsor".split()
)
# The switch itself. Its settings form reads its own value, and not the value of the last desk load.
SWITCH = ("Cmp Settings", "payment_mode")
SETTINGS_CONDITIONS = ('eval:doc.payment_mode !== "Free"', 'eval:doc.payment_mode === "Online"')
# Frappe draws these from the doctype, without reading depends_on.
ALWAYS_SHOWN = ("in_list_view", "in_standard_filter", "in_preview", "in_global_search")
# Columns of a table inside a form: cmp_session.js hides the prices, and the discounts are in a hidden section.
HIDDEN_COLUMNS = ("Cmp Session Selection.price", "Cmp Session Item.price", "Cmp Session Discount.amount")
PRINT_HOOK = "campit.navigation.hide_money_in_print"


def is_money_name(name: str) -> bool:
	return bool(MONEY_WORDS.intersection(scrub(name).split("_")))


def is_hidden_in_free(doctype: str, condition: str) -> bool:
	if doctype == "Cmp Settings" and condition in SETTINGS_CONDITIONS:
		return True
	return condition.startswith("eval:frappe.boot.campit_paid") and "||" not in condition


def get_shown_money_fields(doctypes: dict[str, dict]) -> list[str]:
	found = []
	for name, data in doctypes.items():
		section_hidden = False
		for field in data["fields"]:
			condition = field.get("depends_on") or ""
			if field["fieldtype"] in ("Section Break", "Tab Break"):
				section_hidden = is_hidden_in_free(name, condition)
				continue
			title = f"{name}.{field['fieldname']}"
			is_money = field["fieldtype"] == "Currency" or is_money_name(field["fieldname"])
			if not is_money or field.get("hidden") or (name, field["fieldname"]) == SWITCH:
				continue
			if not (section_hidden or is_hidden_in_free(name, condition)):
				found.append(f"{title}: no depends_on")
			# No list of a money doctype is reachable in Free.
			is_listed = data.get("module") != MONEY_MODULE and any(field.get(flag) for flag in ALWAYS_SHOWN)
			if is_listed and title not in HIDDEN_COLUMNS:
				found.append(f"{title}: a list shows it in Free")
	return found


def get_prints_with_money(doctypes: dict[str, dict], doc_events: dict) -> list[str]:
	"""The doctypes with a money field of their own or in a table, whose print has no hook that leaves it out."""
	money = {
		name
		for name, data in doctypes.items()
		if any("campit_paid" in (field.get("depends_on") or "") for field in data["fields"])
	}
	guarded = {
		name
		for names, events in doc_events.items()
		for name in ([names] if isinstance(names, str) else names)
		if events.get("before_print") == PRINT_HOOK
	}

	def get_tables(data: dict) -> list[str]:
		return [field["options"] for field in data["fields"] if field.get("fieldtype") == "Table"]

	return [
		name
		for name, data in doctypes.items()
		# A table is printed with its form, and no print of a money doctype is reachable in Free.
		if not data.get("istable") and data.get("module") != MONEY_MODULE and name not in guarded
		if money.intersection([name, *get_tables(data)])
	]


def is_guard(node) -> bool:
	return get_call_name(node) == "require_paid" and hasattr(node, "args")


def get_unguarded_methods(source: AppSource) -> list[str]:
	return [
		dotted
		for module, dotted, function in source.get_whitelisted()
		if (module.startswith("campit.cmp_money.") or is_money_name(function.name))
		and not source.reaches(module, function, is_guard)
	]


def get_unguarded_reports(reports: list[dict], source: AppSource) -> list[str]:
	found = []
	for report in reports:
		if report["module"] != MONEY_MODULE and not is_money_name(report["name"]):
			continue
		folder = scrub(report["name"])
		module = f"campit.{scrub(report['module'])}.report.{folder}.{folder}"
		execute = source.functions.get((module, "execute"))
		# Only a Script Report has a place for the check.
		if not execute or not source.reaches(module, execute, is_guard):
			found.append(report["name"])
	return found


def get_shown_money_cards(workspaces: list[dict], cards: list[dict], doctypes: dict[str, dict]) -> list[str]:
	"""Money number cards and charts on a workspace that Free mode leaves in place."""
	money = {
		card["name"]
		for card in cards
		if doctypes.get(card.get("document_type"), {}).get("module") == MONEY_MODULE
		or card.get("module") == MONEY_MODULE
		or is_money_name(card.get("aggregate_function_based_on") or card.get("value_based_on") or "")
		or is_money_name(card["name"])
	}
	found = []
	for workspace in workspaces:
		if workspace["name"] in MONEY_WORKSPACES:
			continue
		used = [row.get("number_card_name") for row in workspace.get("number_cards", [])]
		used += [row.get("chart_name") for row in workspace.get("charts", [])]
		found += [f"{workspace['name']}: {name}" for name in used if name in money]
	return found


class TestFreeMode(UnitTestCase):
	def test_no_money_field_shows(self):
		self.assertEqual(
			get_shown_money_fields(get_doctypes()), [], "Set depends_on to eval:frappe.boot.campit_paid"
		)

	def test_no_print_shows_a_money_field(self):
		self.assertEqual(
			get_prints_with_money(get_doctypes(), hooks.doc_events), [], f"Add before_print: {PRINT_HOOK}"
		)

	def test_each_money_method_and_report_refuses(self):
		source = get_app_source()
		self.assertEqual(get_unguarded_methods(source), [], "Call require_paid() first")
		self.assertEqual(get_unguarded_reports(get_shipped("Report"), source), [], "Call require_paid()")

	def test_no_money_card_stays(self):
		cards = [*get_shipped("Number Card"), *get_shipped("Dashboard Chart")]
		self.assertEqual(get_shown_money_cards(get_shipped("Workspace"), cards, get_doctypes()), [])

	def test_a_planted_money_field_is_found(self):
		def field(fieldname, fieldtype="Data", **kwargs):
			return {"fieldname": fieldname, "fieldtype": fieldtype, **kwargs}

		paid = "eval:frappe.boot.campit_paid"
		fields = [
			field("payer", "Select"),
			field("total", "Currency", depends_on="eval:doc.title"),
			field("price", depends_on=f"{paid} || doc.title"),
			field("fee", depends_on=paid, in_list_view=1),
			field("discount", depends_on=f"{paid} && doc.title"),
			field("money", "Section Break", depends_on=paid),
			field("balance"),
			field("plain", "Section Break"),
			field("deposit_amount"),
			field("title"),
		]
		self.assertEqual(
			get_shown_money_fields({"Cmp Group Reservation": {"fields": fields}}),
			[
				"Cmp Group Reservation.payer: no depends_on",
				"Cmp Group Reservation.total: no depends_on",
				"Cmp Group Reservation.price: no depends_on",
				"Cmp Group Reservation.fee: a list shows it in Free",
				"Cmp Group Reservation.deposit_amount: no depends_on",
			],
		)

	def test_a_planted_print_with_money_is_found(self):
		fee = {"fieldname": "fee", "depends_on": "eval:frappe.boot.campit_paid"}
		extras = {"fieldname": "extras", "fieldtype": "Table", "options": "Cmp Extra"}
		doctypes = {
			"Cmp Extra": {"istable": 1, "fields": [fee]},
			"Cmp Cabin": {"fields": [extras]},
			"Cmp Bus": {"fields": [fee]},
			"Cmp Trip": {"fields": [fee]},
			"Cmp Payment": {"module": MONEY_MODULE, "fields": [fee]},
			"Cmp Tribe": {"fields": [{"fieldname": "bus", "fieldtype": "Link", "options": "Cmp Bus"}]},
		}
		doc_events = {("Cmp Trip", "Cmp Van"): {"before_print": PRINT_HOOK}, "Cmp Bus": {"on_update": "a"}}
		self.assertEqual(get_prints_with_money(doctypes, doc_events), ["Cmp Cabin", "Cmp Bus"])

	def test_a_planted_money_method_and_report_are_found(self):
		source = AppSource(
			{
				"campit.cmp_money.api": "from campit.payment_mode import require_paid\n"
				"def check():\n\trequire_paid()\n"
				"@frappe.whitelist()\ndef take_cash():\n\tpass\n"
				"@frappe.whitelist()\ndef take_check():\n\tcheck()\n",
				"campit.cmp_camp.api": "@frappe.whitelist()\ndef record_payment():\n\tpass\n"
				"@frappe.whitelist()\ndef get_roster():\n\tpass\n",
				"campit.cmp_money.report.camp_balances_due.camp_balances_due": "def execute():\n\tpass\n",
			}
		)
		self.assertEqual(
			get_unguarded_methods(source),
			["campit.cmp_money.api.take_cash", "campit.cmp_camp.api.record_payment"],
		)
		reports = [{"name": name, "module": MONEY_MODULE} for name in ("Camp Balances Due", "Camp Export")]
		self.assertEqual(get_unguarded_reports(reports, source), ["Camp Balances Due", "Camp Export"])

	def test_a_planted_money_card_is_found(self):
		cards = [{"name": "Camp Total Paid", "document_type": "Cmp Registration"}]
		workspaces = [
			{"name": "Camp", "number_cards": [{"number_card_name": "Camp Total Paid"}]},
			{"name": "Camp Money", "number_cards": [{"number_card_name": "Camp Total Paid"}]},
		]
		self.assertEqual(get_shown_money_cards(workspaces, cards, {}), ["Camp: Camp Total Paid"])
