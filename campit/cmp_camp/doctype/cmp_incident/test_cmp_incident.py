# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What an incident keeps, and that nobody but Camp Safeguarding learns of a confidential one, whichever way of Frappe
they try."""

from unittest.mock import patch

import frappe
from frappe import client
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.desk.form.linked_with import get as get_linked
from frappe.desk.form.save import savedocs
from frappe.desk.form.utils import add_comment
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from campit.accounts import get_address
from campit.tests.people import make_person, make_user
from campit.tests.reads import REFUSED, answer, get_reads, request
from campit.tests.test_sample_data import make_email_account

INCIDENT = "Cmp Incident"
# In the place, which a list can filter, and in the text.
FACT = "Wombatshed"
REVIEWED = "This incident was reviewed. Add a comment for what you learned later."


def make_incident(person: str | None = None, **values) -> Document:
	"""An incident as the signed-in user reports it. *person* was in it."""
	incident = {
		"doctype": INCIDENT,
		"incident_type": "Injury",
		"narrative": f"Fell at the {FACT}",
		"area": FACT,
		"persons": [{"person": person} if person else {"person_name": "A visitor"}],
		**values,
	}
	return frappe.get_doc(incident).insert()


class IncidentTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		"""Once for all tests: Frappe refuses more than 60 new users in an hour."""
		super().setUpClass()
		cls.manager, cls.nurse = make_user("Camp Office"), make_user("Camp Nurse")
		cls.counselor, cls.safeguarding = make_user("Camp Counselor"), make_user("Camp Family")
		frappe.get_doc("User", cls.safeguarding).add_roles("Camp Safeguarding")
		cls.person = make_person("Anna", 9).name

	def setUp(self):
		for name in ("request", "form_dict", "response"):
			self.addCleanup(setattr, frappe.local, name, getattr(frappe.local, name, None))
		frappe.db.delete(INCIDENT)
		frappe.db.delete("Cmp Incident Person")
		frappe.db.delete("Notification Log")

	def report(self, user: str, **values) -> Document:
		with self.set_user(user):
			return make_incident(self.person, **values)

	def change(self, user: str, incident: Document, **values) -> Document:
		"""What the form does when *user* saves it."""
		with self.set_user(user):
			doc = frappe.get_doc(INCIDENT, incident.name)
			doc.update(values).save()
		return incident.reload()

	def assert_change_refused(self, user: str, incident: Document, **values) -> None:
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			self.change(user, incident, **values)
		incident.reload()


class TestAnIncident(IncidentTestCase):
	def test_the_first_report_stays_as_it_was_sent(self):
		values = {"reported_by": self.manager, "first_narrative": "Something else"}
		incident = self.report(self.nurse, **values)
		self.assertEqual(incident.reported_by, self.nurse)
		first = incident.first_narrative
		self.assertEqual(first, f"Fell at the {FACT}")
		self.change(self.manager, incident, narrative="Slipped on the wet step", action_taken="Ice")
		self.assertEqual((incident.first_narrative, incident.narrative), (first, "Slipped on the wet step"))
		changes = {
			"first_narrative": "Nothing",
			"reported_by": self.manager,
			"occurred_on": add_days(now_datetime(), -1),
		}
		for field, value in changes.items():
			with self.subTest(field):
				self.assert_change_refused(self.manager, incident, **{field: value})
				with self.set_user(self.manager), self.assertRaises(frappe.ValidationError):
					client.set_value(INCIDENT, incident.name, field, str(value))

	def test_each_person_is_chosen_or_typed(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Choose each person"):
			self.report(self.manager, persons=[{"person_name": " "}])

	def test_after_the_review_only_the_status_changes(self):
		incident = self.report(self.manager, persons=[{"person": self.person}, {"person_name": "Sam"}])
		self.change(self.manager, incident, status="Reviewed")
		changes = [
			{"narrative": "Nothing happened"},
			{"severity": "Minor", "incident_type": "Other"},
			{"action_taken": "Nothing"},
			{"persons": []},
			{"persons": [{"person": self.person}, {"person_name": "Tom"}]},
			{"status": "Open"},
		]
		for values in changes:
			with self.subTest(values), self.assertRaisesRegex(frappe.ValidationError, REVIEWED):
				self.change(self.manager, incident, **values)
		self.change(self.manager, incident, status="Closed")
		self.assertEqual((incident.status, len(incident.persons)), ("Closed", 2))
		self.assert_change_refused(self.manager, incident, status="Open")
		with self.set_user(self.nurse):
			add_comment(INCIDENT, incident.name, "The parents called", self.nurse, "Ruth")

	def test_a_row_of_a_person_is_never_saved_alone(self):
		incident = self.report(self.manager)
		row = incident.persons[0].name
		with self.set_user(self.manager):
			# Frappe's own form of this goes through the incident, and in Frappe 17 the API does so too.
			client.set_value("Cmp Incident Person", row, "role", "Witness")
			with self.assertRaisesRegex(frappe.ValidationError, "together with"):
				frappe.get_doc("Cmp Incident Person", row).save()
		self.change(self.manager, incident, status="Reviewed")
		with self.set_user(self.manager):
			with self.assertRaisesRegex(frappe.ValidationError, REVIEWED):
				client.set_value("Cmp Incident Person", row, "person_name", "Someone else")
			with self.assertRaisesRegex(frappe.ValidationError, f"together with|{REVIEWED}"):
				request("PUT", f"/resource/Cmp Incident Person/{row}", person_name="Someone else")

	def test_a_nurse_changes_only_her_own_and_reviews_none(self):
		own, other = self.report(self.nurse), self.report(self.manager)
		self.change(self.nurse, own, action_taken="Ice")
		self.assertEqual(own.action_taken, "Ice")
		self.assert_change_refused(self.nurse, own, status="Reviewed")
		self.assert_change_refused(self.nurse, other, action_taken="Ice")
		with self.set_user(self.nurse), self.assertRaises(frappe.PermissionError):
			make_incident(self.person, status="Closed")
		with self.set_user(self.nurse):
			self.assertTrue(frappe.get_doc(INCIDENT, other.name).has_permission("read"))

	def test_nobody_else_has_a_way_in(self):
		incident = self.report("Administrator")
		admin = make_user("Camp Family")
		frappe.get_doc("User", admin).add_roles("System Manager")
		users = {
			"counselor": self.counselor,
			"gate": make_user("Camp Gate Volunteer"),
			"treasurer": make_user("Camp Treasurer"),
			"parent": make_user("Camp Family"),
			"System Manager": admin,
			"guest": "Guest",
		}
		reads = get_reads(INCIDENT, incident.name, "area", self.person, {"area": FACT})
		for role, user in users.items():
			for way, read in reads.items():
				with self.subTest(role=role, way=way), self.set_user(user):
					self.assertRaises(REFUSED, answer, read)
			with self.subTest(role=role, way="insert"), self.set_user(user):
				self.assertRaises(REFUSED, make_incident)


class TestAConfidentialIncident(IncidentTestCase):
	def setUp(self):
		super().setUp()
		self.open = self.report(self.manager, narrative="A split lip")
		self.readers = {"Camp Manager": self.manager, "Camp Health": self.nurse}

	def report_confidential(self, user: str | None = None, **values) -> Document:
		values = {"incident_type": "Behavior", "is_confidential": 1, **values}
		return self.report(user or self.safeguarding, **values)

	def try_to(self, call) -> str:
		"""The whole answer of *call*, also when it is a refusal."""
		try:
			return answer(call)
		except (*REFUSED, frappe.ValidationError) as error:
			messages = [message.message for message in frappe.local.message_log]
			return f"{type(error).__name__}: {error} {messages}"

	def get_lists(self, filters: dict) -> dict:
		"""{way: call} for each way that names no record: a list, a count, a chart, a filter that guesses."""
		reads = get_reads(INCIDENT, self.open.name, "incident_type", self.person, filters)
		# These two begin with the name, and each PDF with the time. Nobody may export or print.
		for way in ("form", "timeline", "client.get", "client.validate_link", "resource", "v2"):
			reads.pop(way)
		for way in ("export", "data export", "print", "PDF"):
			reads.pop(way)
		people = {"doctype": "Cmp Incident Person", "parent": INCIDENT}
		guess = {"narrative": ["like", f"%{FACT}%"]}
		return {
			**reads,
			"guess": lambda: client.get(INCIDENT, filters=guess),
			"guess the tick": lambda: client.get(INCIDENT, filters={"is_confidential": 1}),
			"guess the person": lambda: client.get(filters={"person_name": "Tom"}, **people),
			"people": lambda: client.get_list(**people, fields=["name", "person", "parent"]),
			"linked records": lambda: get_linked("Cmp Person", self.person),
		}

	def read_lists(self, user: str, filters: dict) -> dict[str, str]:
		with self.set_user(user):
			return {way: self.try_to(read) for way, read in self.get_lists(filters).items()}

	def test_no_list_and_no_count_changes_when_there_is_one(self):
		"""The answer of each way is the same before and after it, so nothing in it can tell."""
		filters = {"area": FACT}
		before = {role: self.read_lists(user, filters) for role, user in self.readers.items()}
		saw = self.read_lists(self.safeguarding, filters)
		self.report_confidential(persons=[{"person": self.person}, {"person_name": "Tom"}])
		for role, user in self.readers.items():
			after = self.read_lists(user, filters)
			for way, text in before[role].items():
				with self.subTest(role=role, way=way):
					self.assertEqual(after[way], text)
		after = self.read_lists(self.safeguarding, filters)
		# Each other way does show it to Camp Safeguarding, or the test proves nothing.
		same = {way for way, text in after.items() if text == saw[way]}
		self.assertEqual(same, {"client.get_value", "link search", "linked records"})

	def test_the_record_itself_is_refused(self):
		incident = self.report_confidential()
		reads = get_reads(
			INCIDENT, incident.name, "narrative", self.person, {"narrative": incident.narrative}
		)
		for role, user in {**self.readers, "reporter": self.counselor}.items():
			for way, read in reads.items():
				with self.subTest(role=role, way=way), self.set_user(user):
					text = self.try_to(read)
					self.assertNotIn(FACT, text)
					if way != "client.get":
						self.assertNotIn(self.person, text)
		for way in ("form", "timeline", "client.get", "client.validate_link", "resource", "v2"):
			with self.subTest(way=way), self.set_user(self.safeguarding):
				self.assertIn("Behavior" if way == "form" else incident.name, answer(reads[way]))
			with self.subTest(way=way), self.set_user(self.manager):
				self.assertNotIn(
					incident.name, self.try_to(reads[way]).replace(f"{INCIDENT} {incident.name}", "")
				)

	def test_no_way_of_writing_is_open(self):
		incident = self.report_confidential()
		edited = {**incident.as_dict(), "is_confidential": 0}
		attempts = {
			"set_value": lambda: client.set_value(INCIDENT, incident.name, "is_confidential", 0),
			"savedocs": lambda: savedocs(frappe.as_json(edited), "Save"),
			"resource": lambda: request("PUT", f"/resource/{INCIDENT}/{incident.name}", is_confidential=0),
			"comment": lambda: add_comment(INCIDENT, incident.name, "Hm", self.manager, "Ruth"),
			"delete": lambda: client.delete(INCIDENT, incident.name),
		}
		for role, user in self.readers.items():
			for way, write in attempts.items():
				with self.subTest(role=role, way=way), self.set_user(user):
					self.assertRaises(REFUSED, answer, write)
		self.assertTrue(incident.reload().is_confidential)

	def test_only_camp_safeguarding_takes_the_tick_away(self):
		incident = self.change(self.manager, self.open, is_confidential=1)
		self.assert_change_refused(self.manager, incident, is_confidential=0)
		self.assertTrue(incident.is_confidential)
		self.assertFalse(self.change(self.safeguarding, incident, is_confidential=0).is_confidential)
		with self.set_user(self.manager):
			self.assertTrue(frappe.get_doc(INCIDENT, incident.name).has_permission("read"))

	def test_whoever_ticks_it_reads_it_no_more(self):
		with self.set_user(self.nurse):
			doc = {"doctype": INCIDENT, "incident_type": "Behavior", "narrative": FACT, "is_confidential": 1}
			doc |= {"name": "new-cmp-incident-abc", "__islocal": 1, "persons": [{"person_name": "Tom"}]}
			savedocs(frappe.as_json(doc), "Save")
			self.assertEqual(client.get_count(INCIDENT, {"area": ["is", "not set"]}), 0)
		self.assertTrue(frappe.db.exists(INCIDENT, {"narrative": FACT}))

	def test_a_comment_hides_with_its_incident(self):
		with self.set_user(self.manager):
			add_comment(INCIDENT, self.open.name, FACT, self.manager, "Ruth")
		comments = {"doctype": "Comment", "fields": ["content"], "limit_page_length": 0}
		self.change(self.safeguarding, self.open, is_confidential=1)
		for role, user in {"Camp Health": self.nurse, "reporter": self.counselor}.items():
			with self.subTest(role), self.set_user(user):
				self.assertNotIn(FACT, self.try_to(lambda: client.get_list(**comments)))

	def test_it_takes_no_file_and_one_with_a_file_stays_open(self):
		file = {"doctype": "File", "file_name": "note.txt", "content": FACT, "is_private": 1}
		file |= {"attached_to_doctype": INCIDENT}
		incident = self.report_confidential()
		with (
			self.set_user(self.safeguarding),
			self.assertRaisesRegex(frappe.ValidationError, "takes no file"),
		):
			frappe.get_doc({**file, "attached_to_name": incident.name}).insert()
		attached = frappe.get_doc({**file, "attached_to_name": self.open.name}).insert()
		with self.assertRaisesRegex(frappe.ValidationError, "Delete the files"):
			self.change(self.manager, self.open, is_confidential=1)
		with self.assertRaisesRegex(frappe.ValidationError, "takes no file"):
			attached.reload().update({"attached_to_name": incident.name}).save()

	def test_no_message_goes_to_the_open_lists_of_others(self):
		def get_told(call) -> str:
			with patch("frappe.publish_realtime") as publish:
				call()
			return str(publish.call_args_list)

		self.assertIn("list_update", get_told(lambda: self.report(self.manager)))
		for user in (self.safeguarding, self.manager):
			told = get_told(lambda user=user: self.report_confidential(user))
			self.assertNotIn("list_update", told)
			self.assertNotIn(INCIDENT, told)
		incident = self.report_confidential()
		told = get_told(lambda: self.change(self.safeguarding, incident, narrative="Two boys"))
		told += get_told(lambda: self.change(self.safeguarding, incident, is_confidential=0))
		self.assertNotIn(INCIDENT, told)

	def test_the_name_of_the_next_one_shows_no_gap(self):
		names = [
			self.report(self.manager).name,
			self.report_confidential().name,
			self.report(self.manager).name,
		]
		for name in names:
			self.assertRegex(name, r"^[0-9a-z]{10}$")
		self.assertFalse(frappe.db.exists("Series", {"name": ("like", "%INC%")}))


class TestWhoIsTold(IncidentTestCase):
	def setUp(self):
		super().setUp()
		make_email_account()

	def get_told(self, user: str) -> list[str]:
		return frappe.get_all("Notification Log", filters={"for_user": user}, pluck="title")

	def report_and_run(self, **values) -> list[dict]:
		"""Report one, run its jobs, and return the emails that they queued."""
		frappe.db.delete("Email Queue")
		with patch("campit.cmp_camp.alarms.frappe.enqueue") as enqueue:
			self.report(self.manager, **values)
		for call in enqueue.call_args_list:
			# Frappe commits each step of an email.
			with self.set_user(self.manager), patch.object(frappe.db, "commit"):
				call.args[0](call.kwargs["reader"], call.kwargs["news"])
		self.jobs = str(enqueue.call_args_list)
		return frappe.get_all("Email Queue", fields=["message", "recipients.recipient as address"])

	def test_camp_safeguarding_hears_of_a_confidential_one_and_nobody_else(self):
		self.assertEqual(self.report_and_run(), [])
		self.assertEqual(self.get_told(self.manager), [])

		emails = self.report_and_run(is_confidential=1, severity="Urgent")
		[words] = self.get_told(self.safeguarding)
		self.assertEqual(words, "A new report waits for you in Campit. Please open Incidents.")
		self.assertEqual(self.get_told(self.manager) + self.get_told(self.nurse), [])
		addresses = [email.address for email in emails]
		self.assertIn(get_address(self.safeguarding), addresses)
		self.assertNotIn(get_address(self.manager), addresses)
		for text in (self.jobs, frappe.as_json(emails)):
			for word in (FACT, "Anna", "onfidential", "Injury", "Urgent"):
				self.assertNotIn(word, text)

	def test_the_office_hears_that_nobody_can_read_it(self):
		others = frappe.get_all("Has Role", filters={"role": "Camp Safeguarding", "parenttype": "User"})
		for row in others:
			frappe.db.set_value("Has Role", row.name, "role", "Desk User")
		self.assertEqual(self.report_and_run(is_confidential=1), [])
		[words] = self.get_told(self.manager)
		self.assertIn("nobody has the role Camp Safeguarding", words)
		self.assertNotIn(FACT, words)

	def test_a_comment_that_mentions_someone_mails_no_word_of_it(self):
		for doctype in (INCIDENT, "Cmp Check In", "Cmp Decision"):
			with self.subTest(doctype):
				log = {
					"type": "Mention",
					"document_type": doctype,
					"document_name": "abc",
					"subject": f"In {FACT}",
				}
				log = frappe._dict(log, email_content=f"<p>{FACT}</p>", from_user=self.manager)
				frappe.db.delete("Email Queue")
				frappe.db.delete("Notification Log", {"for_user": self.nurse})
				make_notification_logs(log, [self.nurse])
				[notice] = frappe.get_all("Notification Log", filters={"for_user": self.nurse}, fields=["*"])
				self.assertIn("asks you to open a page in Campit", notice.title)
				emails = frappe.get_all("Email Queue", fields=["message"])
				self.assertEqual(len(emails), 1)
				self.assertNotIn(FACT, frappe.as_json([notice, emails]))
