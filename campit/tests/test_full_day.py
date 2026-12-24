# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A full day of the sample camp, with each method of the staff app, the reports, the prints and the jobs of a night.
After it no log, no message, no job and no public file says what a medicine, a restriction, an incident, a visit or a
health form says.
"""

from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.desk.form.load import getdoc
from frappe.desk.query_report import run
from frappe.model.document import Document
from frappe.realtime import clear_realtime_log
from frappe.utils import get_files_path

from campit.cmp_staff.duty import JOBS, NURSE
from campit.sealed import SEALED_DOCTYPES, SealedError
from campit.tests.camp_day import CampDayTestCase
from campit.tests.logs import empty_log, end_request, get_rows
from campit.tests.test_sample_data import make_email_account
from campit.tests.test_staff_app_access import METHODS, RECORDS, REPORTS
from campit.tests.test_who_prints import HEALTH_PRINTS, WEEK_PRINTS
from campit.tests.test_who_reads_sealed_data import LOGS, to_text

PLACES = (*LOGS, "Prepared Report", "Route History", "Scheduled Job Log")
# Whose words may stand nowhere else. An exception at the gate and a decision are as private as the sealed ones.
PRIVATE_DOCTYPES = (*SEALED_DOCTYPES, "Cmp Check In", "Cmp Decision", "Cmp Standing Order")
TEXTS = ("Small Text", "Text", "Long Text", "Text Editor")
NAMES = ("medication_name",)
# The parameters of `frappe.enqueue` that say how a job runs, and not what it gets.
HOW = (
	"queue",
	"timeout",
	"now",
	"enqueue_after_commit",
	"job_id",
	"deduplicate",
	"at_front",
	"is_async",
	"event",
)
# It takes the demo site down and builds it again.
NOT_AT_NIGHT = {"campit.setup.demo.reload_demo"}
EMIT = "frappe.realtime.emit_via_redis"
MISTAKE = RuntimeError("The program made a mistake")


def get_private_words() -> set[str]:
	"""All that somebody wrote in a record of PRIVATE_DOCTYPES."""
	words = set()
	for doctype in PRIVATE_DOCTYPES:
		fields = frappe.get_meta(doctype).fields
		names = [field.fieldname for field in fields if field.fieldtype in TEXTS or field.fieldname in NAMES]
		if names:
			rows = frappe.get_all(doctype, fields=names)
			words |= {value.strip() for row in rows for value in row.values() if value and value.strip()}
	return words


def keep_versions(save: Callable) -> Callable:
	"""*save* of a document as it is outside of a test, where Frappe writes a Version."""

	def run(doc: Document, ignore_permissions=None, ignore_version=None) -> Document:
		return save(doc, ignore_permissions=ignore_permissions, ignore_version=bool(ignore_version))

	return run


def get_public_files() -> set[Path]:
	return {path for path in Path(get_files_path()).rglob("*") if path.is_file()}


class TestFullDay(CampDayTestCase):
	def setUp(self):
		super().setUp()
		make_email_account()
		self.queued, self.arguments, self.sent = [], [], []
		for place in ("frappe.enqueue", "frappe.utils.background_jobs.enqueue"):
			self.enterContext(patch(place, self.queue))
		for place in ("campit.cmp_camp.delivery.send_text", "campit.cmp_camp.alarms.send_text", EMIT):
			self.enterContext(patch(place, self.send))
		# The jobs commit, and would keep what this test makes.
		self.enterContext(patch.object(frappe.db, "commit"))
		self.enterContext(patch.object(Document, "_save", keep_versions(Document._save)))
		for log in PLACES:
			empty_log(log)
		self.files = get_public_files()

	def queue(self, method: str | Callable, *_queue, **values) -> None:
		"""In place of `enqueue`: remember what the job gets, and run it when the request ends."""
		arguments = {name: value for name, value in values.items() if name not in HOW}
		self.arguments.append((str(method), arguments))
		self.queued.append((method, arguments))

	def send(self, *values) -> bool:
		"""In place of a text to a phone, and of a live message to a browser."""
		self.sent.append(values)
		return True

	def end(self) -> None:
		"""What Frappe does after a commit, and then each job. Nothing is committed here."""
		frappe.db.after_commit.run()
		while self.queued:
			method, arguments = self.queued.pop(0)
			with self.set_user("Administrator"):
				frappe.call(method, **arguments)
			frappe.db.after_commit.run()

	def request(self, user: str, method: Callable, **values) -> None:
		"""*method* as a request brings it, once with a mistake of the program after its work, and once in earnest."""
		with self.set_user(user):
			frappe.local.form_dict = frappe._dict(values)
			frappe.db.savepoint("campit_mistake")
			try:
				with patch.object(Document, "run_post_save_methods", side_effect=MISTAKE):
					method(**values)
			except (SealedError, RuntimeError) as error:
				self.mistakes += 1
				frappe.db.rollback(save_point="campit_mistake")
				end_request(error)
			else:
				frappe.db.rollback(save_point="campit_mistake")
			frappe.db.after_commit.reset()
			clear_realtime_log()
			self.queued.clear()

			frappe.local.form_dict = frappe._dict(values)
			method(**values)
		self.end()

	def work(self) -> None:
		"""Each method of the staff app, by somebody whose job it is."""
		calls = self.get_calls()
		for path, values in calls.items():
			# A Camp Manager does the most at the gate.
			job = next(job for job in reversed(JOBS) if job in METHODS[path])
			with self.subTest(path):
				try:
					self.request(self.jobs[job], frappe.get_attr(path), **values)
				except frappe.DoesNotExistError:
					self.assertTrue(path.endswith("_photo"), path)

	def read(self) -> None:
		"""The records, the reports and the prints, by those who may open them."""
		for doctype, readers in RECORDS.items():
			name = frappe.get_all(doctype, limit=1, pluck="name")[0]
			for reader in readers:
				user = {**self.jobs, **self.others}[reader]
				self.request(user, getdoc, doctype=doctype, name=name)
		for report, [reader] in REPORTS.items():
			self.request(self.jobs[reader], run, report_name=report, filters={"session": self.nights})
		prints = {name: row[1] for name, row in WEEK_PRINTS.items()} | {
			name: {NURSE} for name in HEALTH_PRINTS
		}
		for name, readers in prints.items():
			job = next(job for job in JOBS if job in readers)
			self.request(
				self.jobs[job], frappe.get_print, doctype="Cmp Session", name=self.nights, print_format=name
			)

	def sleep(self) -> None:
		"""The jobs that Campit runs by itself."""
		events = dict(frappe.get_hooks("scheduler_events"))
		crons = events.pop("cron", {}).values()
		for methods in (*events.values(), *crons):
			for method in methods:
				if method.startswith("campit.") and method not in NOT_AT_NIGHT:
					with self.set_user("Administrator"):
						frappe.get_attr(method)()
					self.end()

	def test_a_full_day_says_nothing_private_elsewhere(self):
		self.mistakes = 0
		self.work()
		self.read()
		self.sleep()

		words = get_private_words()
		self.assertIn("Amoxicillin", words)
		self.assertGreater(len(words), 30)
		self.assertGreater(self.mistakes, 10)
		self.assertGreater(len(self.arguments), 5)
		self.assertGreater(len(self.sent), 5)
		self.assertEqual(self.find_told(words), {})
		self.assertEqual(get_public_files() - self.files, set())

		for log in ("Access Log", "Email Queue", "Error Log", "Notification Log", "Version", "View Log"):
			self.assertTrue(get_rows(log), f"{log} is empty, so this test proves nothing about it")
		frappe.get_doc({"doctype": "ToDo", "description": "Bring the Amoxicillin"}).insert()
		self.assertEqual(self.find_told(words), {"ToDo": {"Amoxicillin"}})

	def find_told(self, words: set[str]) -> dict[str, set[str]]:
		"""{place: those of *words* that stand there}."""
		texts = {log: to_text(get_rows(log)) for log in PLACES}
		texts |= {"job": to_text(self.arguments), "text or live message": to_text(self.sent)}
		found = {place: {word for word in words if word in text} for place, text in texts.items()}
		return {place: told for place, told in found.items() if told}
