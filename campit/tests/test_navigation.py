# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What each role finds on the Apps screen, the dock and the workspaces, in Free and when families pay."""

from collections.abc import Callable
from unittest.mock import patch

import frappe
from frappe.desk.desk_views import DeskViews
from frappe.desk.desktop import get_workspaces
from frappe.desk.doctype.number_card.number_card import get_result
from frappe.desk.form.meta import get_meta as get_form_meta
from frappe.desk.query_report import run
from frappe.tests import IntegrationTestCase

from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_camp.test_questions import make_form
from campit.navigation import apply_payment_mode, extend_bootinfo, get_desktop_page, has_app_permission
from campit.tests.people import make_person

# The users of the test, with their roles.
USERS = {
	"campit-nav-manager@example.com": ["Camp Manager"],
	"campit-nav-nurse@example.com": ["Camp Health"],
	"campit-nav-treasurer@example.com": ["Camp Finance"],
	"campit-nav-office@example.com": ["Desk User"],
	"campit-nav-family@example.com": ["Camp User"],
	"campit-nav-system@example.com": ["System Manager"],
}
MANAGER, NURSE, TREASURER, OFFICE, FAMILY, SYSTEM_MANAGER = USERS
MONEY = {"Camp Money", "Camp Manual: Money"}


def get_user_id(user: str) -> str:
	"""The ID of *user*, an address of USERS or a standard user."""
	return frappe.db.get_value("User", {"email": user}) or user


def set_payment_mode(payment_mode: str, payment_gateway: str | None = None) -> None:
	"""Turn the switch, to Free also while accounts are open, because a test leaves its families behind."""
	settings = frappe.get_doc("Cmp Settings")
	settings.update({"payment_mode": payment_mode, "payment_gateway": payment_gateway})
	with patch.object(settings, "refuse_open_accounts"):
		settings.save()


def keep_payment_mode(test: IntegrationTestCase) -> None:
	"""Turn the switch back when *test* ends. The rollback leaves it, because Frappe caches the settings."""
	settings = frappe.get_doc("Cmp Settings")
	test.addCleanup(set_payment_mode, settings.payment_mode or "Free", settings.payment_gateway)


def count_card(name: str) -> None:
	card = frappe.get_doc("Number Card", name)
	if card.type == "Custom":
		frappe.get_attr(card.method)()
	else:
		get_result(card.as_dict(), card.filters_json)


def draw_chart(name: str) -> None:
	run(frappe.db.get_value("Dashboard Chart", name, "report_name"))


def forget_workspaces() -> None:
	"""The desk reads the workspaces once in a request."""
	frappe.local.request_cache.clear()


class TestNavigation(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for email, roles in USERS.items():
			user = {"doctype": "User", "email": email, "first_name": "Test", "send_welcome_email": 0}
			if not frappe.db.exists("User", {"email": email}):
				frappe.get_doc(user).insert().add_roles(*roles)

	def setUp(self):
		super().setUp()
		frappe.db.set_single_value("Cmp Settings", "enable_health_center", 1)
		keep_payment_mode(self)
		set_payment_mode("Free")

	def get_boot(self, user: str) -> frappe._dict:
		rows = [{"link_to": row.link_to, "hidden": 0} for row in frappe.get_doc("Dock", "campit").items]
		with self.set_user(get_user_id(user)):
			bootinfo = frappe._dict(
				dock={"campit": rows},
				user=frappe.get_user().load_user(),
				allowed_reports=DeskViews.get_allowed_reports(),
			)
			forget_workspaces()
			extend_bootinfo(bootinfo)
		return bootinfo

	def get_rail(self, user: str) -> list[str]:
		return [row["link_to"] for row in self.get_boot(user).dock["campit"] if not row["hidden"]]

	def get_workspace_names(self, user: str) -> set[str]:
		with self.set_user(get_user_id(user)):
			forget_workspaces()
			return {page.name for page in get_workspaces()["pages"]}

	def has_tile(self, user: str) -> bool:
		with self.set_user(get_user_id(user)):
			return has_app_permission()

	def test_the_tile_is_for_the_desk_roles(self):
		self.assertEqual(
			[self.has_tile(user) for user in (MANAGER, NURSE, OFFICE, FAMILY, "Administrator")],
			[True, True, False, False, True],
		)

	def test_each_role_finds_its_modules(self):
		self.assertEqual(self.get_rail(MANAGER), ["Camp", "Camp Staff"])
		self.assertEqual(self.get_rail(NURSE), ["Camp Health"])
		self.assertEqual(self.get_rail(OFFICE), [])

	def test_every_card_and_chart_that_a_page_shows_answers(self):
		"""Frappe shows each of them to a System Manager, who has no answer from a card of Campit."""
		shown = {user: self.get_answers(user) for user in (MANAGER, NURSE, SYSTEM_MANAGER)}
		for user, answers in shown.items():
			with self.subTest(user):
				self.assertEqual([name for name, is_answered in answers.items() if not is_answered], [])
		self.assertEqual(shown[SYSTEM_MANAGER], {})
		self.assertIn("Camp Registrations by Camp Week", shown[MANAGER])
		self.assertIn("Camp Open Health Visits", shown[NURSE])

	def get_answers(self, user: str) -> dict[str, bool]:
		"""{number card or chart: whether it has an answer} on the pages of Campit that *user* can open."""
		answers = {}
		for name in self.get_workspace_names(user):
			if not frappe.get_cached_value("Workspace", name, "module").startswith("Cmp "):
				continue
			with self.set_user(get_user_id(user)):
				page = get_desktop_page(frappe.as_json({"name": name, "title": name, "public": 1}))
				for row in page["number_cards"]["items"]:
					answers[row.number_card_name] = self.has_answer(count_card, row.number_card_name)
				for row in page["charts"]["items"]:
					answers[row.chart_name] = self.has_answer(draw_chart, row.chart_name)
		return answers

	def has_answer(self, ask: Callable, name: str) -> bool:
		try:
			ask(name)
		except frappe.PermissionError:
			return False
		return True

	def test_only_who_can_open_data_import_gets_its_button(self):
		for user, sees_button in ((MANAGER, False), ("Administrator", True)):
			with self.subTest(user):
				self.assertEqual("Cmp Person" in self.get_boot(user).user.can_import, sees_button)

	def test_free_camp_shows_no_money(self):
		self.assertFalse(self.get_boot(MANAGER).campit_paid)
		self.assertEqual(self.get_workspace_names(MANAGER) & MONEY, set())
		self.assertNotIn("Camp Money", self.get_rail("Administrator"))
		self.assertFalse(self.has_tile(TREASURER))
		# The connections of a household and the search bar go by this list.
		boot = self.get_boot("Administrator")
		self.assertNotIn("Cmp Payment", boot.user.can_read)
		self.assertIn("Camp Enrollment", boot.allowed_reports)
		self.assertNotIn("Camp Balances Due", boot.allowed_reports)

	def test_saving_a_paid_mode_shows_money_and_free_hides_it_again(self):
		set_payment_mode("Pay at Camp")
		self.assertTrue(self.get_boot(MANAGER).campit_paid)
		self.assertEqual(self.get_workspace_names(MANAGER) & MONEY, MONEY)
		self.assertEqual(self.get_rail(MANAGER), ["Camp", "Camp Staff", "Camp Money"])
		self.assertTrue(self.has_tile(TREASURER))
		self.assertEqual(self.get_rail(TREASURER), ["Camp Money"])
		boot = self.get_boot(TREASURER)
		self.assertIn("Cmp Payment", boot.user.can_read)
		self.assertIn("Camp Balances Due", boot.allowed_reports)

		set_payment_mode("Free")
		self.assertEqual(self.get_workspace_names(MANAGER) & MONEY, set())

	def test_a_statement_is_offered_for_print_only_when_families_pay(self):
		def get_offered() -> list[bool]:
			return [
				any("Statement" in row.name for row in get_form_meta(doctype).get("__print_formats"))
				for doctype in ("Cmp Household", "Cmp Organization")
			]

		self.assertEqual(get_offered(), [False] * 2)
		set_payment_mode("Pay at Camp")
		self.assertEqual(get_offered(), [True] * 2)
		set_payment_mode("Free")
		self.assertEqual(get_offered(), [False] * 2)

	def test_a_print_shows_money_only_when_families_pay(self):
		session = make_open_session(deposit_amount=25, selections=[{"selection": "Camper", "price": 90}])
		for mode, labels in (("Free", []), ("Pay at Camp", ["Deposit", "Price"]), ("Free", [])):
			set_payment_mode(mode)
			html = frappe.get_print("Cmp Session", session.name, doc=session)
			with self.subTest(mode):
				self.assertIn("Camper", html)
				self.assertEqual([label for label in ("Deposit", "Price") if label in html], labels)

	def test_a_print_for_a_family_shows_no_key_and_no_name_of_code(self):
		set_payment_mode("Free")
		form = make_form()
		session = make_open_session(question_set=form.name, cancellation_fee=5)
		answers = [{"question": form.questions[0].fieldname, "answer": "Youth Medium"}]
		registration = make_registration(
			session, make_person("Anna", 10), answers=answers, order_key="order-1"
		)
		group = make_group(session, payer="Each Family")
		for doc in (registration, session, group):
			html = frappe.get_print(doc.doctype, doc.name, doc=frappe.get_doc(doc.doctype, doc.name))
			with self.subTest(doc.doctype):
				shown = [
					text
					for text in (registration.pass_key, "order-1", "Answer Name", "Who Pays", "$")
					if text in html
				]
				self.assertEqual(shown, [])

	def test_migrate_hides_money_again(self):
		frappe.db.set_value("Workspace", "Camp Money", "is_hidden", 0)
		apply_payment_mode()
		self.assertTrue(frappe.db.get_value("Workspace", "Camp Money", "is_hidden"))
