# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""From one season to the next as a camp does it: nothing is left in Season Close, the thank-you goes out, the camp week
is copied and published, and a family registers again from the link in the invitation."""

import re
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

import frappe
from frappe.desk.query_report import run
from frappe.utils import get_url, getdate

from campit.arrive import check_in
from campit.cmp_camp.copy_season import copy_season, get_season_to_copy
from campit.cmp_camp.doctype.cmp_incident.test_cmp_incident import make_incident
from campit.cmp_camp.doctype.cmp_message.test_cmp_message import DeliveryTestCase
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.email_templates import SEASON_INVITATION, get_template
from campit.cmp_camp.readiness import get_missing
from campit.cmp_camp.season_close import write_thank_you
from campit.cmp_camp.test_questions import make_form
from campit.cmp_camp.test_season_close import NOTHING_LEFT, REPORT
from campit.cmp_camp.test_seasons import SeasonTestCase
from campit.cmp_camp.test_sending import get_queued
from campit.cmp_health.medicines import accept, give_back
from campit.cmp_money.account import HOUSEHOLD, get_balance
from campit.depart import release
from campit.form_page import get_form, submit_form
from campit.forms_page import get_forms
from campit.health_form import confirm_health_form, get_health_form, save_health_form, save_medication
from campit.home import get_home
from campit.orders import get_quote, place_order
from campit.payment_mode import FREE, PAY_AT_CAMP
from campit.register import get_register
from campit.tests.clock import at
from campit.tests.money import keep_currency, take_payments
from campit.tests.people import make_user
from campit.tests.test_health_form import HEALTHY
from campit.tests.test_navigation import keep_payment_mode, set_payment_mode
from campit.tests.test_orders import make_key

SPRING, FIRST_DAY, AUGUST = "2027-04-01 12:00:00", "2027-07-04 15:00:00", "2027-08-10 12:00:00"
WINTER, SPRING_AGAIN = "2028-01-10 12:00:00", "2028-04-01 12:00:00"
SEASON, PRICE = "2026-09-01", 150
SHIRT = {"label": "Shirt size", "question_type": "Select", "options": "Small\nLarge", "is_required": 1}
SWIMMER = {"label": "Can swim", "question_type": "Select", "options": "No\nYes", "is_required": 1}


class TestNextSeason(SeasonTestCase, DeliveryTestCase):
	"""Ruth sends Anna to Junior Week in July 2027, and Anna comes back in 2028."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		keep_currency(cls)

	def setUp(self):
		super().setUp()
		keep_payment_mode(self)
		self.enterContext(patch.object(frappe, "enqueue"))
		self.enterContext(self.change_settings("Cmp Settings", enable_health_center=1))
		frappe.local.request_ip = "192.0.2.7"
		for doctype in ("Cmp Message", "Cmp Incident", "Cmp Medication", "Cmp Form Response"):
			frappe.db.delete(doctype)
		# Nobody of another test has the gate, and no form of another test is needed.
		frappe.db.set_value("Cmp Person", {"user": ("is", "set")}, "user", None)
		frappe.db.set_value("Cmp Question Set", {"is_active": 1}, "is_active", 0)
		self.office, self.nurse, self.parent = map(make_user, ("Camp Office", "Camp Nurse", "Camp Family"))
		self.change_mother(user=self.parent)

	def call(self, user: str, method, *args, **kwargs):
		with self.set_user(user):
			return method(*args, **kwargs)

	def test_a_free_camp(self):
		set_payment_mode(FREE)
		self.go_from_one_season_to_the_next({})

	def test_a_camp_where_families_pay_at_camp(self):
		take_payments(PAY_AT_CAMP)
		self.go_from_one_season_to_the_next({"price": PRICE})

	def go_from_one_season_to_the_next(self, price: dict) -> None:
		with at(SPRING):
			self.register_the_first_time(price)
		with at(FIRST_DAY):
			self.leave_things_open()
		with at(AUGUST):
			self.close_the_season(is_paid=bool(price))
			self.say_thank_you()
			self.copy_the_camp_week()
		with at(WINTER):
			link = self.invite()
		with at(SPRING_AGAIN):
			again = self.register_again(link)
			self.do_the_forms_again(again)
			self.assertEqual(self.get_waiting(self.invitation), [])
			self.assertEqual(self.call(self.office, run, REPORT, {"season": SEASON})["result"], [])

		if price:
			balance = get_balance(HOUSEHOLD, self.household.name)
			self.assertEqual((balance.owed, balance.paid, balance.balance), (2 * PRICE, PRICE, PRICE))
		else:
			self.assertFalse(frappe.db.exists("Cmp Payment", {"household": self.household.name}))

	def register_the_first_time(self, price: dict) -> None:
		self.questions = make_form([SHIRT], title="Before You Come")
		self.junior = self.make_week(
			"2027-07-04",
			title="Junior Week 2027",
			question_set=self.questions.name,
			health_form_needed="Every Camper",
			capacity=40,
		)
		self.junior.update({"selections": [{"selection": "Camper", **price}]}).save()
		self.waiver = make_waiver(title="Camp Waiver")
		self.consent = make_waiver(title="Medical Consent", with_health_form=1)
		self.swimming = make_form([SWIMMER], title="Swimming", kind="Form", needed_for="Every Camper")

		self.registration = self.order(self.junior.name, "Camper", {"shirt_size": "Large"})
		self.sign_the_waiver(self.registration)
		answers = {"can_swim": "Yes"}
		self.call(self.parent, submit_form, self.swimming.name, [self.registration], answers, make_key())

		health = {**HEALTHY, "takes_medications": "Yes"}
		self.call(self.parent, save_health_form, self.anna.name, health, self.read_health()["modified"])
		medicine = {"medication_name": "Cetirizine", "dose": "1 tablet", "at_breakfast": 1}
		modified = self.read_health()["modified"]
		self.call(self.parent, save_medication, self.anna.name, None, medicine, modified)
		self.finish_the_health_form()
		self.assertEqual(get_missing(self.registration), [])

	def order(self, session: str, selection: str, answers: dict) -> str:
		"""The registration of Anna, with the amount that the family saw when it has to pay."""
		line = {"attendee": self.anna.name, "session": session, "selection": selection, "answers": answers}
		cart = {"lines": [line]}
		if frappe.db.get_single_value("Cmp Settings", "payment_mode") != FREE:
			cart["due_shown"] = self.call(self.parent, get_quote, cart)["due"]
			self.assertEqual(cart["due_shown"], PRICE)
		[registration] = self.call(self.parent, place_order, cart, make_key())["registrations"]
		self.assertEqual(registration["status"], "Confirmed")
		return registration["name"]

	def sign_the_waiver(self, registration: str) -> None:
		signature = {"version": self.waiver.version, "signer_name": "Ruth Testfamily", "agreed": True}
		self.call(self.parent, submit_form, self.waiver.name, [registration], {}, make_key(), **signature)

	def read_health(self) -> dict:
		return self.call(self.parent, get_health_form, self.anna.name)

	def finish_the_health_form(self, **values) -> None:
		form = self.read_health()
		consents = [
			{
				"form": self.consent.name,
				"registration": consent["registration"],
				"version": consent["version"],
				"answers": {},
				"signer_name": "Ruth Testfamily",
				"agreed": True,
			}
			for consent in form["consents"]
		]
		self.assertEqual(len(consents), 1)
		self.call(
			self.parent, confirm_health_form, self.anna.name, make_key(), consents, form["modified"], **values
		)

	def leave_things_open(self) -> None:
		"""Anna arrives and never leaves, her medicine stays in the cabinet, and nobody reads the incident."""
		[stay] = self.call(self.office, check_in, [self.registration], make_key())["arrived"]
		self.stay = stay["check_in"]
		[medicine] = self.read_health()["medications"]
		row = frappe.get_doc("Cmp Medication", medicine["medication"])
		self.medicine = self.call(
			self.nurse, accept, self.registration, row.name, "2027-07-05 08:00:00", 10, 1, str(row.modified)
		)
		self.incident = self.call(self.office, make_incident, self.anna.name, event=self.junior.name)

	def close_the_season(self, is_paid: bool) -> None:
		def pay():
			payment = {"household": self.household.name, "amount": PRICE, "payment_method": "Check"}
			frappe.new_doc("Cmp Payment").save_by_code(**payment, status="Paid", received_on="2027-08-10")

		steps = {
			"Still at camp": lambda: self.call(self.office, release, [self.stay], {"key": self.mother.name}),
			"Medicines": lambda: self.call(self.nurse, give_back, self.medicine),
			"Incident": lambda: self.call(self.office, self.incident.update({"status": "Reviewed"}).save),
			**({"Money": pay} if is_paid else {}),
		}
		while steps:
			report = self.call(self.office, run, REPORT)
			self.assertEqual([row["what"] for row in report["result"]], list(steps))
			steps.pop(next(iter(steps)))()
		report = self.call(self.office, run, REPORT)
		self.assertEqual((report["result"], report["message"]), ([], NOTHING_LEFT))

	def say_thank_you(self) -> None:
		message = frappe.get_doc("Cmp Message", self.call(self.office, write_thank_you, SEASON))
		self.call(self.office, self.send, message)
		[thanks] = get_queued(self.address)
		self.assert_nothing_private(thanks)

	def assert_nothing_private(self, email: dict) -> None:
		self.assertNotRegex(
			email["text"], re.compile(r"Anna|Cetirizine|[$]|\bpa(y|id)\b|\bowe", re.IGNORECASE)
		)

	def copy_the_camp_week(self) -> None:
		offer = self.call(self.office, get_season_to_copy)
		self.assertEqual(str(offer["season"]), SEASON)
		weeks = [row["session"] for row in offer["sessions"]]
		[copy] = self.call(self.office, copy_season, SEASON, weeks, str(offer["first_day"]))
		self.copy = frappe.get_doc("Cmp Session", copy)
		self.assertEqual((self.copy.title, self.copy.publish), ("Junior Week 2028", 0))
		self.assertEqual(self.call(self.parent, get_home)["again"], [])
		self.call(self.office, self.copy.update({"publish": 1}).save)

	def invite(self) -> str:
		"""The link in the message to Returning Families, with the words that its form fills in."""
		subject, message = get_template(SEASON_INVITATION)
		values = {"send_to": "Returning Families", "subject": subject, "message": message}
		self.invitation = self.call(self.office, self.make_message, **values)
		self.assertEqual(self.get_waiting(self.invitation), [self.mother.name])
		self.call(self.office, self.send, self.invitation)

		_thanks, invitation = get_queued(self.address)
		self.assert_nothing_private(invitation)
		# The guardian in another home reads it too, who did not register the child.
		self.assertNotRegex(invitation["text"], "last season|last time")
		[link] = re.findall(r'href="([^"]+/register/[^"]+)"', invitation["html"])
		self.assertEqual(link, get_url("/camp/register/sessions?again=1"))
		self.assertIn(f"Register again ({link})", invitation["text"])
		return link

	def register_again(self, link: str) -> str:
		"""The family opens *link* and sends what stands ready there."""
		values = dict(parse_qsl(urlsplit(link).query))
		again = self.call(self.parent, get_register, **values)["again"]
		self.assertEqual(list(again), [self.anna.name])
		[week] = again[self.anna.name]["weeks"]
		self.assertEqual(week["session"], self.copy.name)
		answers = again[self.anna.name]["answers"][self.questions.name]
		self.assertEqual(answers, {"answers": {"shirt_size": "Large"}, "open": []})
		registration = self.order(week["session"], week["selection"], answers["answers"])
		self.assertEqual(self.call(self.parent, get_home)["again"], [])
		return registration

	def do_the_forms_again(self, registration: str) -> None:
		[person] = self.call(self.parent, get_forms)["people"]
		self.assertFalse(person["ready"])

		form = self.call(self.parent, get_form, self.swimming.name, registration)
		self.assertEqual((form["is_again"], form["answers"]), (True, {"can_swim": "Yes"}))
		self.call(self.parent, submit_form, self.swimming.name, [registration], form["answers"], make_key())
		self.sign_the_waiver(registration)

		health = self.read_health()
		self.assertTrue(health["is_due_again"])
		self.assertEqual(health["values"]["emergency_contact_name"], HEALTHY["emergency_contact_name"])
		self.finish_the_health_form(still_taken=[row["medication"] for row in health["medications"]])
		self.assertEqual(self.read_health()["confirmed_on"], getdate())

		self.assertEqual(get_missing(registration), [])
		[person] = self.call(self.parent, get_forms)["people"]
		self.assertTrue(person["ready"])
