# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Camp Finance opens the page of a person, a household and a registration, and reads the same there before and after a
day at camp: nothing of a check-in, a swim test, a restriction, a visit, an incident or a decision.
"""

import frappe
from frappe import client
from frappe.desk.form.linked_with import get as get_linked
from frappe.desk.form.load import get_docinfo, getdoc
from frappe.desk.query_report import run
from frappe.utils.global_search import search

from campit.cabin_life import save_swim_level
from campit.cmp_camp.doctype.cmp_incident.test_cmp_incident import make_incident
from campit.cmp_camp.test_pickup import restrict
from campit.cmp_staff.duty import COUNSELOR, DIRECTOR, GATE
from campit.connections import get_open_count
from campit.depart import release
from campit.payment_mode import PAY_AT_CAMP
from campit.tests.money import keep_currency, take_payments
from campit.tests.people import make_user
from campit.tests.reads import REFUSED, answer, get_reads
from campit.tests.shipped import get_shipped
from campit.tests.test_arrive import GateTestCase
from campit.tests.test_navigation import keep_payment_mode

OPEN_TO_FINANCE = ("Cmp Person", "Cmp Household", "Cmp Registration")
KEPT = ("Cmp Check In", "Cmp Pickup Restriction", "Cmp Health Visit", "Cmp Incident", "Cmp Decision")


class TestCampFinance(GateTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		keep_currency(cls)

	def setUp(self):
		super().setUp()
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		keep_payment_mode(self)
		take_payments(PAY_AT_CAMP)
		self.bens.db_set({"price": 150, "amount_due": 150, "payment_status": "Unpaid"})
		self.set_switch("enable_decisions", 1)
		self.treasurer = make_user("Camp Treasurer")

	def spend_a_day_at_camp(self) -> dict[str, str]:
		"""Ben arrives, swims, visits the nurse, is in an incident, decides for Christ and leaves. Dan must not take him."""
		[stay] = self.arrive(self.bens)["arrived"]
		self.call(self.users[COUNSELOR], save_swim_level, self.bens.name, "Swimmer")
		restriction = restrict(self.ben.name, self.dan.name).name
		visit = {"doctype": "Cmp Health Visit", "person": self.ben.name, "complaint": "Zebrafish"}
		visit = frappe.get_doc({**visit, "registration": self.bens.name}).insert().name
		incident = self.call(self.users[DIRECTOR], make_incident, self.ben.name).name
		decision = {"doctype": "Cmp Decision", "person": self.ben.name, "event": self.week.name}
		decision = {**decision, "decision_type": "Salvation", "registration": self.bens.name}
		decision = frappe.get_doc(decision).insert().name
		self.call(self.users[GATE], release, [stay["check_in"]], {"key": self.lea.name})
		return dict(zip(KEPT, (stay["check_in"], restriction, visit, incident, decision), strict=True))

	def read_all(self) -> dict[str, str]:
		"""{what: all that it answers} of each page, list, count and report that Camp Finance opens."""
		names = dict(zip(OPEN_TO_FINANCE, (self.ben.name, self.home, self.bens.name), strict=True))
		reads = {}
		for doctype, name in names.items():
			reads |= {
				f"the form of {doctype}": lambda d=doctype, n=name: getdoc(d, n),
				f"the timeline of {doctype}": lambda d=doctype, n=name: self.get_timeline(d, n),
				f"the list of {doctype}": lambda d=doctype: client.get_list(d, fields=["*"], order_by="name"),
				f"the connections of {doctype}": lambda d=doctype, n=name: get_open_count(d, n),
				f"what is linked with {doctype}": lambda d=doctype, n=name: get_linked(d, n),
			}
		for report in get_shipped("Report"):
			if "Camp Finance" in [row["role"] for row in report["roles"]]:
				reads[report["name"]] = lambda name=report["name"]: self.run_report(name)
		reads["the search"] = lambda: search("Testfamily")
		reads["the notices"] = lambda: client.get_list("Notification Log", fields=["*"])
		with self.set_user(self.treasurer):
			return {what: answer(read) for what, read in reads.items()}

	def run_report(self, name: str) -> dict:
		return {**run(name), "execution_time": None}

	def get_timeline(self, doctype: str, name: str) -> dict:
		timeline = get_docinfo(doctype=doctype, name=name) or frappe.response["docinfo"]
		# Each time that somebody opens the form.
		return {key: value for key, value in timeline.items() if key != "views"}

	def test_a_day_at_camp_changes_nothing_that_camp_finance_reads(self):
		before = self.read_all()
		self.spend_a_day_at_camp()
		after = self.read_all()
		self.assertGreater(len(before), 20)
		for what, text in before.items():
			with self.subTest(what):
				self.assertEqual(after[what], text)

	def test_no_way_of_frappe_opens_one_of_them(self):
		for doctype, name in self.spend_a_day_at_camp().items():
			person = "child" if doctype == "Cmp Pickup Restriction" else "person"
			filters = {"area": "Zebrafish"} if doctype == "Cmp Incident" else {person: self.ben.name}
			for way, read in get_reads(doctype, name, "name", self.ben.name, filters).items():
				with self.subTest(doctype=doctype, way=way), self.set_user(self.treasurer):
					self.assertRaises(REFUSED, answer, read)
