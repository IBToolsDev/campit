# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who gets a health fact, a pickup restriction, or what a family or the office wrote, from Campit, over every
method, record, report and file of it.

The tables below say it. A new method or report without a line fails, so that someone decides who may read it.
`campit/cmp_health/test_privacy.py` tries every way that Frappe itself has.
"""

import ast
import json
from io import BytesIO
from unittest.mock import patch

import frappe
from frappe import client
from frappe.desk.form.linked_with import get as get_linked
from frappe.desk.form.load import getdoc
from frappe.desk.query_report import run
from frappe.handler import run_doc_method
from frappe.utils import add_days, add_years, now_datetime, nowdate, set_request
from frappe.utils.global_search import search
from frappe.utils.response import download_private_file

from campit.checkout import make_payment
from campit.cmp_camp.doctype.cmp_cabin.test_cmp_cabin import make_cabin
from campit.cmp_camp.doctype.cmp_check_in.test_cmp_check_in import make_check_in
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import (
	make_open_session,
	make_registration,
)
from campit.cmp_camp.required_forms import add_response
from campit.cmp_camp.test_pickup import add_pickup, restrict
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.doses import insert_dose
from campit.cmp_health.passes import get_due
from campit.cmp_health.review import review
from campit.cmp_money.account import HOUSEHOLD, get_balance
from campit.home import CANCEL_REASONS
from campit.roles import APP_ROLES, DESK_ROLES
from campit.sealed import SEALED_DOCTYPES
from campit.tests.logs import empty_log, get_rows
from campit.tests.money import keep_currency, take_payments
from campit.tests.payment_gateway import mock_gateway
from campit.tests.people import make_person
from campit.tests.shipped import get_app_source, get_decorator, get_doctypes, get_shipped
from campit.tests.test_navigation import keep_payment_mode
from campit.tests.test_orders import make_key
from campit.tests.test_photos import get_picture
from campit.tests.test_restrictions import RestrictionTestCase
from campit.urgent import make_urgent

PROFILE = "Cmp Health Profile"
# One word in each answer about health, and one in each text about the restriction.
FACT, REASON = "Zebrafishallergy", "Quaggaverdict"
# One in all that somebody wrote on the registration of the child, and in the cabin notes of its group.
NOTE = "Okapinote"
NOTE_FIELDS = ("notes", "override_reason", "roommate_request", "cancel_reason")

GUARDIAN, LEADER = "the guardian", "the leader of the group"
NURSE, OFFICE, FINANCE = "Camp Health", "Camp Manager", "Camp Finance"
# The whitelisted methods whose answer has one of the words, and for whom.
FACTS = {
	"cmp_camp.doctype.cmp_pickup_restriction.cmp_pickup_restriction.CmpPickupRestriction.settle": {OFFICE},
	# The red stop at the gate has the description, and test_depart.py looks that it has no more.
	"depart.find_departures": {OFFICE, "Camp Gate"},
	"cmp_health.after_camp.get_still_open": {NURSE},
	"cmp_health.arrivals.get_arrivals": {NURSE},
	"cmp_health.as_needed.get_as_needed": {NURSE},
	"cmp_health.as_needed.get_camper": {NURSE},
	"cmp_health.med_pass.get_pass": {NURSE},
	"cmp_health.records.compare_profiles": {NURSE},
	"cmp_health.visits.get_person": {NURSE},
	"cmp_health.visits.get_visits": {NURSE},
	"health_form.get_health_form": {GUARDIAN},
}
# The others give nobody a health fact or the text of a restriction, and nobody a hint in a refusal. Only
# get_staff_warnings says to a Camp Manager that there is one.
NO_FACTS = {
	"account_page.get_account",
	"account_page.get_placed_order",
	"account_page.get_statement",
	"account_page.pay",
	"account_page.pay_for_group",
	"account_page.pay_order",
	"account_page.save_payment_plan",
	"accounts.answer_invitation",
	"accounts.create_account",
	"accounts.save_about_you",
	"arrive.check_in",
	"arrive.confirm_place",
	"arrive.find_arrivals",
	"arrive.get_not_here_yet",
	"arrive.record_payment",
	"arrive.undo",
	"cabin_life.get_cabin",
	"cabin_life.get_swim_list",
	"cabin_life.report_missing",
	"cabin_life.save_swim_level",
	"charts.get_chart",
	"checkout.cancel_checkout",
	"checkout.start_checkout",
	"cmp_camp.cabins.fill_rotation",
	"cmp_camp.cabins.get_board",
	"cmp_camp.cabins.get_schedule",
	"cmp_camp.cabins.place",
	"cmp_camp.copy_season.copy_season",
	"cmp_camp.copy_season.get_season_to_copy",
	"cmp_camp.doctype.cmp_form_response.cmp_form_response.CmpFormResponse.make_reservation",
	"cmp_camp.doctype.cmp_message.cmp_message.CmpMessage.back_to_draft",
	"cmp_camp.doctype.cmp_message.cmp_message.CmpMessage.send",
	"cmp_camp.doctype.cmp_message.cmp_message.CmpMessage.send_test",
	"cmp_camp.doctype.cmp_message.cmp_message.get_summary",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.adjust",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.approve",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.award_aid",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.cancel",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.decline",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.move",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.reinstate",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.send_confirmation",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.set_sponsor",
	"cmp_camp.doctype.cmp_session.cmp_session.CmpSession.offer_it_freely",
	"cmp_camp.doctype.cmp_session.cmp_session.get_new_session_defaults",
	"cmp_camp.numbers.get_confirmed_card",
	"cmp_camp.numbers.get_missing_card",
	"cmp_camp.numbers.get_places_left_card",
	"cmp_camp.numbers.get_waiting_card",
	"cmp_camp.numbers.get_waitlist_card",
	"cmp_camp.pickup.receive_on_paper",
	"cmp_camp.required_forms.delete_response",
	"cmp_camp.required_forms.mark_for_correction",
	"cmp_camp.required_forms.receive_on_paper",
	"cmp_camp.season_close.write_thank_you",
	"cmp_camp.seasons.get_seasons",
	"cmp_camp.staff.add_staff",
	"cmp_camp.staff.get_staff_warnings",
	"cmp_health.as_needed.record_as_needed",
	"cmp_health.med_pass.correct_dose",
	"cmp_health.med_pass.record_dose",
	"cmp_health.medicines.accept",
	"cmp_health.medicines.add_medicine",
	"cmp_health.medicines.count_again",
	"cmp_health.medicines.give_back",
	"cmp_health.medicines.refuse_medicine",
	"cmp_health.medicines.stop",
	"cmp_health.medicines.take_over",
	"cmp_health.records.delete_health_records",
	"cmp_health.records.join_profiles",
	"cmp_health.reports.download_report",
	"cmp_health.reports.get_in_health_center_card",
	"cmp_health.reports.get_missed_card",
	"cmp_health.reports.get_not_reviewed_card",
	"cmp_health.reports.get_to_accept_card",
	"cmp_health.review.review",
	"cmp_health.visits.save_visit",
	"cmp_money.doctype.cmp_payment.cmp_payment.CmpPayment.record_refund",
	"cmp_money.numbers.get_month_card",
	"cmp_money.numbers.get_open_card",
	"cmp_money.numbers.get_refunds_card",
	"cmp_staff.doctype.cmp_background_check_type.cmp_background_check_type.get_positions",
	"cmp_staff.gate.let_work_at_gate",
	"cmp_staff.gate.take_gate_away",
	"cmp_staff.reports.get_not_cleared_card",
	"connections.get_open_count",
	"decisions.get_decisions",
	"decisions.record_decision",
	"depart.end_stays",
	"depart.get_collector_photo",
	"depart.release",
	"family.add_person",
	"family.get_family",
	"family.save_household",
	"family.save_person",
	"family.save_preferences",
	"form_page.get_form",
	"form_page.submit_form",
	"forms_page.get_forms",
	"groups.get_groups",
	"groups.hold_fewer",
	"groups.invite_families",
	"groups.save_cabin_notes",
	"health_form.confirm_health_form",
	"health_form.copy_from",
	"health_form.remove_document",
	"health_form.remove_medication",
	"health_form.save_health_form",
	"health_form.save_medication",
	"health_form.upload_document",
	"home.cancel_registration",
	"home.get_home",
	"home.get_pass",
	"incidents.report_incident",
	"inquiries.send_inquiry",
	"navigation.get_desktop_page",
	"office.approve_registrations",
	"office.get_exceptions",
	"office.register_camper",
	"orders.get_quote",
	"orders.place_order",
	"photos.get_photo",
	"photos.remove_photo",
	"photos.save_photo",
	"pickup_list.add_pickup",
	"pickup_list.confirm_pickup_list",
	"pickup_list.get_pickup_photo",
	"pickup_list.remove_pickup",
	"pickup_list.remove_pickup_photo",
	"pickup_list.save_pickup",
	"pickup_list.save_pickup_photo",
	"public_sessions.get_picture",
	"references.answer_reference",
	"references.ask_again",
	"register.get_register",
	"setup.demo.sign_in",
	"setup.sample_data.add_sample_data",
	"setup.sample_data.delete_data",
	"setup.sample_data.get_sample_data",
	"setup.security.get_security",
	"setup.security.send_test_email",
	"setup.wizard.become_camp_manager",
	"setup.wizard.get_setup",
	"setup.wizard.save_setup",
	"staff_app.get_camper_photo",
	"staff_app.get_staff_app",
	"staff_applications.get_application_form",
	"staff_applications.get_staff_page",
	"staff_applications.send_application",
	"staff_applications.withdraw_application",
	"today.get_came_card",
	"today.get_campers_card",
	"today.get_health_center_card",
	"today.get_left_card",
	"today.get_missed_doses_card",
	"today.get_staff_card",
	"today.get_to_come_card",
	"today.get_to_leave_card",
	"today.get_today",
	"unsubscribe.unsubscribe",
	"uploads.add_file",
	"urgent.get_reach",
	"urgent.get_result",
	"urgent.get_sent",
	"urgent.get_staff_reach",
	"urgent.message_staff",
	"urgent.send_again",
	"urgent.send_urgent",
}
# The methods whose answer has the word of the notes, and for whom. A button on a registration returns all of it.
REGISTRATION = "cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration"
NOTES = {
	# The office puts friends into one cabin.
	"cmp_camp.cabins.get_board": {OFFICE},
	f"{REGISTRATION}.cancel": {OFFICE},
	f"{REGISTRATION}.move": {OFFICE},
	"groups.get_groups": {LEADER},
}
# They commit, and answer nothing about a person.
NOT_RUN = {"setup.sample_data.add_sample_data", "setup.sample_data.delete_data"}
# Here they refuse everyone, for want of an email account, a demo site, a picture, an application, a place on the staff
# or another state of the record. test_staff_applications.py and test_references.py say who reads an application, and
# test_cabin_life.py, test_incidents.py, test_decisions.py and test_urgent.py who gets what in the staff app.
ALWAYS_REFUSED = {
	"accounts.create_account",
	"cmp_camp.cabins.get_schedule",
	"cabin_life.get_cabin",
	"cabin_life.get_swim_list",
	"cabin_life.report_missing",
	"cabin_life.save_swim_level",
	"cmp_camp.doctype.cmp_form_response.cmp_form_response.CmpFormResponse.make_reservation",
	"cmp_camp.doctype.cmp_message.cmp_message.CmpMessage.back_to_draft",
	"cmp_camp.doctype.cmp_message.cmp_message.CmpMessage.send",
	"cmp_camp.doctype.cmp_message.cmp_message.CmpMessage.send_test",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.approve",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.decline",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.reinstate",
	"cmp_camp.doctype.cmp_registration.cmp_registration.CmpRegistration.send_confirmation",
	"decisions.get_decisions",
	"decisions.record_decision",
	"depart.get_collector_photo",
	"groups.invite_families",
	"health_form.confirm_health_form",
	"incidents.report_incident",
	"photos.get_photo",
	"pickup_list.get_pickup_photo",
	"public_sessions.get_picture",
	"references.answer_reference",
	"references.ask_again",
	"setup.demo.sign_in",
	"setup.security.send_test_email",
	"staff_app.get_camper_photo",
	"staff_applications.send_application",
	"staff_applications.withdraw_application",
	"unsubscribe.unsubscribe",
	"urgent.message_staff",
	"urgent.send_again",
	"urgent.send_urgent",
}

# Each report, and who opens it. Those of the nurse are about health.
REPORTS = {
	"Camp Allergies by Cabin": {NURSE},
	"Camp Attendance": {OFFICE},
	"Camp Balances Due": {FINANCE},
	"Camp Birthdays at Camp": {OFFICE},
	"Camp Camperships": {FINANCE},
	"Camp Decisions": {OFFICE},
	"Camp Enrollment": {OFFICE},
	"Camp Forms Status": {OFFICE},
	"Camp Health Log": {NURSE},
	"Camp Health Profiles Not Reviewed": {NURSE},
	"Camp Household Account": {FINANCE},
	"Camp Ledger Export": {FINANCE},
	"Camp Medications by Pass Time": {NURSE},
	"Camp Missed Doses": {NURSE},
	"Camp Missing Items": {OFFICE},
	"Camp Payments by Day": {FINANCE},
	"Camp Returning Campers": {OFFICE},
	"Camp Revenue by Session": {FINANCE},
	"Camp Season Close": {OFFICE},
	"Camp Session Roster": {OFFICE},
	"Camp Staff Clearance": {OFFICE},
	"Camp Swim Levels": {OFFICE},
}
# It says whose form waits, and nothing of what the form says.
NOT_REVIEWED = "Camp Health Profiles Not Reviewed"
# The office puts friends into one cabin with it.
NOTE_REPORTS = {"Camp Session Roster"}
# The page of a child names its restriction to the office. No other record leads to a sealed one.
RECORDS = {**SEALED_DOCTYPES, "Cmp Person": (OFFICE,)}
NOTE_RECORDS = {"Cmp Registration": {OFFICE}, "Cmp Group Reservation": {OFFICE}}
# Where Frappe writes down what happens, for people who may not open the record itself.
LOGS = (
	"Access Log",
	"Activity Log",
	"Comment",
	"Communication",
	"Deleted Document",
	"Email Queue",
	"Error Log",
	"Notification Log",
	"ToDo",
	"Version",
	"View Log",
)


def to_text(value) -> str:
	"""All that is in *value*, also in the documents of a response."""
	return json.dumps(value, default=lambda part: part.as_dict() if hasattr(part, "as_dict") else str(part))


class TestWhoReadsSealedData(RestrictionTestCase):
	"""Ben has a health form, a medicine, their files, and a restriction that keeps his father from him. The camp takes
	cards, because a free one refuses whatever is about money.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		keep_currency(cls)

	def setUp(self):
		super().setUp()
		keep_payment_mode(self)
		take_payments("Online")
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		self.profile = make_profile(self.ben, conditions=FACT, food_allergies=FACT)
		self.medicine = make_medication(self.ben, medication_name=FACT)
		self.profile.reload()
		self.restriction = restrict(self.ben, self.dan, reason=REASON, description=REASON)
		self.nurse = self.make_worker(NURSE)
		with self.set_user(self.nurse):
			review(self.profile.name, "Reviewed", FACT, FACT, self.profile.version)
		self.profile.reload()
		self.registration.db_set(dict.fromkeys(NOTE_FIELDS, NOTE))
		answer = {"doctype": "Cmp Answer", "parenttype": "Cmp Registration", "parent": self.registration.name}
		answer = {**answer, "parentfield": "answers", "idx": 1, "label": "Why camp?", "answer": NOTE}
		frappe.get_doc(answer).db_insert()

		self.users = {
			"a guest": "Guest",
			"no role": self.make_worker(),
			GUARDIAN: self.parent,
			"the restricted guardian": self.father,
			LEADER: self.neighbor,
			**{role: self.make_worker(role) for role in (*APP_ROLES, *DESK_ROLES) if role != NURSE},
			NURSE: self.nurse,
			"System Manager": self.make_worker("System Manager"),
		}

	def make_worker(self, *roles: str) -> str:
		"""A new user with these roles and no other."""
		email = f"{frappe.generate_hash(length=10)}@example.com"
		user = {"doctype": "User", "email": email, "first_name": "Omar", "send_welcome_email": 0}
		user = frappe.get_doc(user)
		user.append_roles(*roles)
		return user.insert(ignore_permissions=True).name

	def ask(self, user: str, call) -> tuple[bool, bool, bool]:
		"""(whether *user* got an answer, whether they read about the health of Ben or the restriction, whether they
		read a note).

		What a refusal says counts too. Nothing that *call* did stays.
		"""
		frappe.db.savepoint("campit_ask")
		frappe.local.response, frappe.local.form_dict = frappe._dict(docs=[]), frappe._dict()
		frappe.local.message_log = []
		try:
			answer, has_answer = self.call(user, call), True
		except Exception as error:
			answer, has_answer = str(error), False
		frappe.db.rollback(save_point="campit_ask")
		read = to_text([answer, frappe.local.response, frappe.local.message_log])
		is_sealed = any(word in read for word in (FACT, REASON, self.restriction.name))
		return has_answer, is_sealed, NOTE in read

	def ask_all(self, call) -> list[set[str]]:
		"""Those of the users who got an answer to *call*, those who read about the child in it, and those who read a
		note.
		"""
		answers = {who: self.ask(user, call) for who, user in self.users.items()}
		return [{who for who, answer in answers.items() if answer[number]} for number in range(3)]

	def test_each_method(self):
		methods = {
			path.removeprefix("campit."): function
			for _module, path, function in get_app_source().get_whitelisted()
		}
		self.assertEqual(
			methods.keys(), FACTS.keys() | NO_FACTS, "Write each new method into FACTS or NO_FACTS"
		)
		self.prepare_methods()
		refused = set()
		for name in sorted(methods.keys() - NOT_RUN):
			with self.subTest(name):
				answered, read, noted = self.ask_all(self.make_call(name, methods[name]))
				self.assertEqual((read, noted), (FACTS.get(name, set()), NOTES.get(name, set())))
				if read or noted:
					self.assertTrue(get_decorator(methods[name], "sealed_request"))
				if not answered:
					refused.add(name)
		self.assertEqual(refused, ALWAYS_REFUSED, "Give each method what it needs in prepare_methods")

	def make_call(self, name: str, function: ast.FunctionDef):
		"""What asks for the method *name* as the web app or a page of the office does."""
		[*_modules, owner, method] = name.split(".")
		given = {**self.values, **self.special.get(method, {})}
		names = [argument.arg for argument in function.args.args if argument.arg in given]
		values = {argument: given[argument] for argument in names}
		is_get = "GET" in ast.unparse(get_decorator(function, "whitelist"))

		def call():
			data = None if is_get else {"file": (BytesIO(self.picture), "card.jpg")}
			set_request(path="/", method="GET" if is_get else "POST", data=data)
			# Each limit counts the calls from one place.
			frappe.local.request_ip = frappe.generate_hash(length=10)
			frappe.local.form_dict = frappe._dict(cmd=f"campit.{name}")
			if owner in self.documents:
				doctype, document = self.documents[owner]
				return run_doc_method(method, dt=doctype, dn=document, args=values)
			return frappe.get_attr(f"campit.{name}")(**values)

		return call

	def prepare_methods(self):
		"""The records that the methods are about, and what each parameter means."""
		self.picture = get_picture((60, 60))
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		frappe.db.set_single_value("Cmp Settings", {"is_set_up": 0, "enable_health_center": 1})
		self.session.reload().append("selections", {"selection": "Cook", "is_staff": 1})
		self.session.update({"capacity": 0}).save()
		later = self.make_later_week()
		group = make_group(self.session, 2, leader=self.ruth, cabin_notes=NOTE).name
		self.registration.db_set("group_reservation", group)
		waiver, paper = make_waiver(), make_waiver().name
		cabin = make_cabin().name
		signed = add_response(waiver, self.registration, person=self.anna, signer_name="Anna Smith")
		pickup = add_pickup(self.home, "Rosa Diaz").name
		message = {"doctype": "Cmp Message", "send_to": "Session", "event": self.session.name}
		message = frappe.get_doc({**message, "subject": "Hello", "message": "<p>Come early.</p>"}).insert()
		lilys = make_profile(self.lily, conditions=FACT, emergency_contact_name="Rosa Diaz")
		at_camp = self.make_camp_day()

		self.prepare_money(later)

		self.documents = {
			"CmpFormResponse": ("Cmp Form Response", signed),
			"CmpMessage": ("Cmp Message", message.name),
			"CmpPayment": ("Cmp Payment", self.paid),
			"CmpPickupRestriction": ("Cmp Pickup Restriction", self.restriction.name),
			"CmpRegistration": ("Cmp Registration", self.registration.name),
			"CmpSession": ("Cmp Session", later.name),
		}
		self.values = {
			**dict.fromkeys(("person", "attendee", "name"), self.ben),
			**dict.fromkeys(("session", "event"), self.session.name),
			"names": [self.registration.name],
			"registrations": [self.registration.name],
			**dict.fromkeys(("profile", "keep"), self.profile.name),
			**dict.fromkeys(("other", "remove"), lilys.name),
			**dict.fromkeys(("order_key", "send_key"), make_key()),
			**dict.fromkeys(("full_name", "person_name", "signer_name"), "Olive Hale"),
			**dict.fromkeys(("reason", "override_reason", "note", "staff_note"), "The director said yes"),
			"agreed": True,
			"amount": 10,
			"application": signed,
			"answers": {},
			"birth_date": add_years(nowdate(), -8),
			"cabin_notes": "Near the lake",
			"cart": self.make_cart(later, self.ben),
			"consents": [],
			"doctype": "Cmp Person",
			"email": f"{make_key()}@example.com",
			"family_name": "Smith",
			"field": "insurance_card",
			"first_name": "Olive",
			"form": waiver.name,
			"gender": "Female",
			"group": group,
			"household": self.home,
			"is_my_family": True,
			"key": "0" * 40,
			"last_name": "Hale",
			"login": "director",
			"medication": self.medicine.name,
			"message": message.name,
			"modified": self.profile.version,
			"payment": self.waiting,
			"payment_plan": "Monthly",
			"people": [pickup],
			"pickup": pickup,
			"primary_phone": "+1 555 010 0123",
			"query": "email=olive@example.com",
			"received_on": nowdate(),
			"reference": signed,
			"referees": [],
			"refunded_on": nowdate(),
			"registration": self.registration.name,
			"report": NOT_REVIEWED,
			"response": signed,
			"selection": "Camper",
			"source": self.lily,
			"sponsor": None,
			"spots_held": 1,
			"staff_activity_limits": None,
			"status": "Reviewed",
			"values": {"diet": "Vegetarian"},
			"version": waiver.version,
		}
		clash = {"household": self.home, "person": self.dan, "choice": "person"}
		rotation = {
			"days": [str(self.session.start_date)],
			"blocks": [{"start": "10:00", "end": "11:00"}],
			"cabins": [cabin],
			"activities": ["Canoeing"],
		}
		inquiry = {"organization": "Hill Chapel", "phone": "+1 555 010 0123", "group_size": "30"}
		# His father, on the staff of the camp week that he comes to.
		place = {"person": self.dan, "sessions": [self.session.name], "selection": "Cook"}
		# By the name of the method.
		self.special = {
			"add_staff": {**place, "confirmed": ["restriction"]},
			"get_chart": {
				"chart": {
					"document_type": "Cmp Registration",
					"chart_type": "Count",
					"type": "Bar",
					"based_on": "creation",
					"timespan": "Last Year",
					"time_interval": "Yearly",
				}
			},
			"cancel_registration": {"reason": CANCEL_REASONS[0]},
			"copy_season": {
				"season": str(later.start_date),
				"sessions": [later.name],
				"first_day": str(add_days(later.start_date, 364)),
			},
			"fill_rotation": rotation,
			"get_desktop_page": {"page": frappe.as_json({"name": "Camp Health", "title": "Camp Health"})},
			"get_placed_order": {"order_key": self.order_key},
			"get_schedule": {"day": str(self.session.start_date)},
			"get_staff_warnings": place,
			"invite_families": {"emails": ["olive@example.com"]},
			"join_profiles": {"modified": lilys.version},
			"let_work_at_gate": {"person": self.anna},
			"move": {"session": later.name},
			"place": {"registrations": {self.registration.name: None}, "cabin": cabin},
			"pay": {"amount": "Balance"},
			"place_order": {"cart": {**self.make_cart(later, self.ben), "due_shown": 300}},
			"pay_for_group": {"group": self.paying_group},
			"pay_order": {"order_key": self.order_key},
			"receive_on_paper": {"form": paper},
			"register_camper": {"session": later.name},
			"save_medication": {"values": {"dose": "2 tablets"}},
			"save_setup": {
				"answers": {"camp_name": "Pine Hollow", "camp_type": "Day Camp", "payment_mode": "Online"}
			},
			"send_inquiry": {"answers": inquiry},
			"settle": {"answers": [clash]},
			"take_gate_away": {"person": self.anna},
			"write_thank_you": {"season": str(self.make_old_week().start_date)},
			**at_camp,
			**self.prepare_gate(),
			**self.prepare_urgent_message(),
		}

	def prepare_urgent_message(self) -> dict:
		"""One that has left to the parents of Ben, whose father must not hear of him."""
		urgent = make_urgent("Email", subject="Fire", message="<p>Everyone is safe.</p>")
		urgent.save_by_code(send_key=make_key(), status="Sent")
		now = frappe.db.get_value("Cmp Check In", self.stay, "event")
		words = {"subject": "Hello", "message": "At nine."}
		return {
			"get_result": {"message": urgent.name},
			"get_staff_reach": {"session": now},
			"message_staff": {"session": now, "channel": "Email", **words},
			"send_again": {"message": urgent.name},
			"send_urgent": words,
		}

	def make_old_week(self):
		"""The only camp week of its season, which is over."""
		return make_open_session(title="Long Ago", start_date="2001-07-01", end_date="2001-07-06")

	def prepare_gate(self) -> dict:
		"""A day camp of today beside the camp week of Ben, with Lily, and Anna whom the office has not confirmed. The gate
		volunteer is somebody whom the camp knows. Returns what the methods of the gate need.
		"""
		frappe.db.set_value("Cmp Background Check Type", {"is_active": 1}, "is_active", 0)
		make_person("Joel", 30, user=self.users["Camp Gate"])
		days = {"start_date": add_days(nowdate(), -1), "end_date": add_days(nowdate(), 1)}
		days["session_type"] = "Day Camp Week"
		week = make_open_session(title="Day Camp", health_form_needed="Not Needed", **days)
		lilys, annas = (
			make_registration(
				week, frappe.get_doc("Cmp Person", person), household=self.home, override_reason="Late"
			)
			for person in (self.lily, self.anna)
		)
		annas.db_set("status", "Pending")
		grown = make_registration(week, make_person("Phoebe", 30), override_reason="Late")
		left_open = make_check_in(grown, arrived_on=days["start_date"]).name
		return {
			"check_in": {"registrations": [lilys.name], "client_key": make_key(), "override_reason": None},
			"confirm_place": {"registration": annas.name},
			"find_arrivals": {"search": "Ben"},
			"get_not_here_yet": {"session": week.name},
			"record_payment": {
				"payment_method": "Cash",
				"seen_balance": get_balance(HOUSEHOLD, self.home).balance,
			},
			"undo": {"check_in": self.stay, "status": "On Site"},
			"find_departures": {"search": "Ben"},
			"release": {"check_ins": [self.stay], "adult": {"key": self.anna}, "override_reason": None},
			"end_stays": {"check_ins": [left_open]},
			"get_collector_photo": {"check_in": self.stay, "key": self.anna},
		}

	def make_camp_day(self) -> dict[str, dict]:
		"""Ben is at camp today, with a medicine that is due, one as he needs it and an open visit, and the bag of a week
		that is over stands in the cabinet. Returns what the methods of the nurse need.
		"""
		person = frappe.get_doc("Cmp Person", self.ben)
		weeks = {}
		for title, first, last in (("Now", -1, 2), ("Before", -20, -15)):
			week = make_open_session(
				title=title, start_date=add_days(nowdate(), first), end_date=add_days(nowdate(), last)
			)
			weeks[title] = make_registration(week, person, override_reason="Yes")
		now = weeks["Now"]
		self.stay = make_check_in(now, arrived_on=add_days(now_datetime(), -1)).name

		def make_copy(registration, **values):
			values = {"registration": registration.name, "event": registration.event, **values}
			return make_medication(self.ben, medication_name=FACT, status="Accepted", **values)

		copy = make_copy(now, first_dose_on=add_days(now_datetime(), -1), at_breakfast=1)
		as_needed = make_copy(now, at_dinner=0, is_prn=1, prn_instructions="Hives")
		make_copy(weeks["Before"])
		visit = {"doctype": "Cmp Health Visit", "person": self.ben, "complaint": FACT}
		visit = frappe.get_doc(visit).insert()
		now_on = {"dose_date": nowdate(), "given_on": now_datetime()}
		dose = insert_dose(person=self.ben, medication_name=FACT, status="Given", **now_on)
		place, key = {"registration": now.name}, frappe.generate_hash(length=20)
		row = {"medication": self.medicine.name, "modified": str(self.medicine.modified)}
		return {
			"accept": {**place, **row, **self.get_first_dose(), "count_received": 5, "count_per_dose": 1},
			"add_medicine": {
				**place,
				"values": {"medication_name": "Salt", "dose": "1", "is_prn": 1, "prn_instructions": "Heat"},
				"send_key": key,
			},
			"delete_health_records": {"person": self.lily},
			"correct_dose": {
				"dose": dose.name,
				"given_on": None,
				"status": "Missed",
				"correction_reason": "Not him",
			},
			"count_again": {"medication": copy.name, "count_left": 5},
			"give_back": {"medication": copy.name},
			"record_as_needed": {"medication": as_needed.name, "dose_key": key},
			"record_dose": {"medication": copy.name, "status": "Held", **self.find_pass(copy)},
			"refuse_medicine": {**place, **row},
			"save_visit": {
				"visit": visit.name,
				"values": {"outcome": "Other"},
				"modified": str(visit.modified),
			},
			"stop": {"medication": copy.name},
			"take_over": place,
		}

	def get_first_dose(self) -> dict:
		return {"first_dose_on": f"{add_days(nowdate(), 1)} 18:00"}

	def find_pass(self, copy) -> dict:
		since = add_days(now_datetime(), -1)
		slot = get_due(since, now_datetime(), medication=copy.name)[0]
		return {"day": str(slot.day), "pass_time": slot.pass_time}

	def prepare_money(self, week):
		"""An order for Lily that waits for a card, a payment for Ben, and a group that pays for its campers."""
		self.enterContext(mock_gateway())
		# start_checkout ends its locks before it asks the gateway.
		self.enterContext(patch.object(frappe.db, "commit"))
		self.enterContext(patch("frappe.utils.print_utils.resolve_pdf_generator", return_value="wkhtmltopdf"))
		self.enterContext(patch("frappe.utils.pdf.get_pdf", side_effect=lambda html, **_options: html))
		for row in week.reload().selections:
			row.price = 0 if row.is_staff else 300
		week.save()
		self.order_key = make_key()
		self.registration.db_set({"price": 50, "amount_due": 50})
		values = {"household": self.home, "order_key": self.order_key}
		self.register(self.lily, week, **values).db_set("person", self.anna)
		self.waiting = make_payment((HOUSEHOLD, self.home), 300, self.anna, order_key=self.order_key)
		paid = frappe.new_doc("Cmp Payment")
		paid.save_by_code(household=self.home, amount=50, payment_method="Cash", status="Paid")
		self.paid = paid.name
		self.paying_group = make_group(week, 2, leader=self.ruth, payer="Group Pays").name
		self.register(self.ruth, week, group_reservation=self.paying_group)

	def test_each_record(self):
		"""Of every doctype, as a form, a list and a file of Frappe's API open it."""
		make_group(self.make_later_week(), 1, leader=self.ruth, cabin_notes=NOTE)
		for doctype, data in get_doctypes().items():
			if data.get("istable"):
				continue
			names = [doctype] if data.get("issingle") else frappe.get_all(doctype, pluck="name")
			with self.subTest(doctype):
				readers, note_readers = set(RECORDS.get(doctype, ())), NOTE_RECORDS.get(doctype, set())
				_answered, read, noted = self.ask_all(lambda: [getdoc(doctype, name) for name in names])
				self.assertEqual((read, noted), (readers if names else set(), note_readers))
				if not data.get("issingle"):
					readers = set(SEALED_DOCTYPES.get(doctype, ()))
					_answered, read, noted = self.ask_all(lambda: client.get_list(doctype, fields=["*"]))
					self.assertEqual((read, noted), (readers if names else set(), note_readers))

	def test_each_report(self):
		reports = {report["name"] for report in get_shipped("Report")}
		self.assertEqual(reports, REPORTS.keys(), "Write each new report into REPORTS")
		frappe.db.set_value(PROFILE, self.profile.name, "review_status", "Not Reviewed")
		self.make_camp_day()
		now = frappe.db.get_value("Cmp Check In", self.stay, "event")
		for name, readers in REPORTS.items():
			has_facts = NURSE in readers and name != NOT_REVIEWED
			filters = {"session": now if has_facts else self.session.name}
			with self.subTest(name):
				answered, read, noted = self.ask_all(lambda: run(name, filters=filters))
				self.assertEqual((answered, read), (readers, readers if has_facts else set()))
				self.assertEqual(noted, readers if name in NOTE_REPORTS else set())
				with self.set_user(self.users[next(iter(readers))]):
					has_form = self.profile.name in to_text(run(name, filters=filters))
				self.assertEqual(has_form, name == NOT_REVIEWED)

	def test_each_file(self):
		readers = {
			"photo": OFFICE,
			"court_order": OFFICE,
			"insurance_card": NURSE,
			"immunization_record": NURSE,
		}
		attached = {
			(doc.doctype, field.fieldname): doc
			for doc in (self.profile, self.medicine, self.restriction)
			for field in doc.meta.fields
			if field.fieldtype in ("Attach", "Attach Image")
		}
		self.assertEqual({field for _doctype, field in attached}, readers.keys())
		for (doctype, field), doc in attached.items():
			file = {"doctype": "File", "file_name": f"{field}.txt", "content": field, "is_private": 1}
			to = {"attached_to_doctype": doctype, "attached_to_name": doc.name, "attached_to_field": field}
			file = frappe.get_doc({**file, **to}).insert()
			frappe.db.set_value(doctype, doc.name, field, file.file_url)
			set_request(path="/", method="GET")
			for way, read in {
				"its page": lambda: getdoc("File", file.name),
				"its address": lambda: download_private_file(file.file_url),
			}.items():
				with self.subTest(field, way=way):
					self.assertEqual(self.ask_all(read)[0], {readers[field]})

	def test_nothing_of_it_is_found_anywhere_else(self):
		self.work_and_fail()
		for doctype in LOGS:
			with self.subTest(doctype):
				rows = to_text(get_rows(doctype))
				self.assertNotIn(FACT, rows)
				self.assertNotIn(REASON, rows)
				self.assertNotIn(NOTE, rows)
		self.assertTrue(frappe.db.exists("View Log", {"reference_name": self.restriction.name}))

		sealed = (PROFILE, "Cmp Medication", "Cmp Pickup Restriction")
		for doctype, name in {
			"Cmp Person": self.ben,
			"Cmp Household": self.home,
			"Cmp Registration": self.registration.name,
		}.items():
			for who, user in self.users.items():
				with self.subTest(who, linked_with=doctype), self.set_user(user):
					try:
						linked = get_linked(doctype, name)
					except frappe.PermissionError:
						linked = {}
					self.assertFalse(linked.keys() & set(sealed))
					self.assertEqual([*search(FACT), *search(REASON)], [])

	def work_and_fail(self):
		"""The nurse and the office open and change the sealed records and a registration, and a mistake of the program
		ends each save.
		"""
		empty_log("Error Log")
		breaks = {
			self.profile: "campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile.refuse_public_files",
			self.restriction: "campit.cmp_camp.pickup.get_names",
			self.registration: "campit.cmp_camp.doctype.cmp_registration.cmp_registration.get_summary",
		}
		users, fields = (self.nurse, self.manager, self.manager), ("diet", "reason", "notes")
		words = (FACT, REASON, NOTE)
		for (doc, broken), user, field, word in zip(breaks.items(), users, fields, words, strict=True):
			with self.set_user(user):
				doc.reload().add_viewed(force=True)
				client.set_value(doc.doctype, doc.name, field, f"{word} again")
				frappe.local.form_dict = frappe._dict(value=word, doctype=doc.doctype)
				with patch(broken, side_effect=RuntimeError(word)):
					try:
						client.set_value(doc.doctype, doc.name, field, f"{word} and again")
					except Exception as error:
						frappe.log_error(title=str(error))
					else:
						self.fail("The mistake did not come")
		self.assertEqual(len(get_rows("Error Log", {"method": "An error with private data"})), 3)
