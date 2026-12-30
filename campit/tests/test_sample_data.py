# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Sample data and Delete All Data leave the site as it was, and a demo site is the only one that opens
without a password.
"""

from functools import partial
from unittest.mock import MagicMock, patch

import frappe
from frappe.desk.query_report import run
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, nowdate

from campit.accounts import create_account, get_address
from campit.cmp_camp.copy_season import get_season_to_copy
from campit.cmp_camp.derived import get_season
from campit.cmp_camp.doctype.cmp_message.cmp_message import get_summary
from campit.cmp_camp.doctype.cmp_question_set.test_cmp_question_set import make_waiver
from campit.cmp_camp.hiring import RESPONSE, get_referees
from campit.cmp_camp.readiness import save_summaries
from campit.cmp_camp.required_forms import get_form_state, get_required_forms
from campit.cmp_camp.test_questions import make_form
from campit.cmp_health.flags import get_flags
from campit.cmp_staff.clearance import is_cleared
from campit.cmp_staff.reports import get_clearance
from campit.form_page import get_form
from campit.home import get_home, get_own_registrations
from campit.register import get_register
from campit.setup import demo, sample_data
from campit.setup.sample_camp_days import DAYS, NIGHTS
from campit.staff_applications import get_staff_page
from campit.tests.clock import at
from campit.tests.logs import SEPARATE_LOGS, get_rows
from campit.tests.people import make_household, make_person, make_user
from campit.tests.shipped import get_doctypes

# What Frappe writes about any change and Delete All Data leaves, because it names no Campit record.
FRAMEWORK_TABLES = {"tabError Log", "tabScheduled Job Log"}


def get_row_counts() -> dict[str, int]:
	counts = {
		table: frappe.db.sql(f"select count(*) from `{table}`")[0][0] for table in frappe.db.get_tables()
	}
	counts.update({f"tab{log}": len(get_rows(log)) for log in SEPARATE_LOGS})
	return {table: count for table, count in counts.items() if table not in FRAMEWORK_TABLES}


def get_series() -> dict[str, int]:
	return dict(frappe.db.sql("select name, `current` from tabSeries"))


def get_unlisted(doctypes: dict[str, dict]) -> list[str]:
	listed = (*sample_data.RECORD_TYPES, *sample_data.KEPT_TYPES)
	return [name for name, record in doctypes.items() if not record.get("istable") and name not in listed]


class TestDeleteList(UnitTestCase):
	def test_each_doctype_is_emptied_or_kept(self):
		self.assertEqual(
			get_unlisted(get_doctypes()), [], "Add it to RECORD_TYPES or KEPT_TYPES in setup/sample_data.py"
		)

	def test_a_new_doctype_is_found(self):
		self.assertEqual(get_unlisted({"Cmp Tent": {}, "Cmp Row": {"istable": 1}}), ["Cmp Tent"])


class TestSampleData(IntegrationTestCase):
	def setUp(self):
		# A camp that is set up gets its starter forms back (test_starter_forms.py).
		self.addCleanup(frappe.clear_document_cache, "Cmp Settings")
		frappe.db.set_single_value("Cmp Settings", "is_set_up", 0)
		sample_data.delete_all_data()

	def test_create_and_delete_leave_every_table_as_it_was(self):
		before, series = get_row_counts(), get_series()
		sample_data.create_sample_data()
		self.assertEqual(sample_data.get_own_counts(), [])
		sample_data.delete_all_data()

		after = get_row_counts()
		changed = {table: (before[table], count) for table, count in after.items() if count != before[table]}
		self.assertEqual(changed, {})
		self.assertEqual(get_series(), series)
		self.assertEqual(make_person("Anna").name, "CPER-0001")

	def test_a_long_log_is_deleted_to_its_end(self):
		for _ in range(25):
			frappe.get_doc(doctype="Access Log", export_from="Cmp Person").insert(ignore_permissions=True)

		sample_data.delete_all_data()

		self.assertEqual(frappe.get_all("Access Log", filters={"export_from": "Cmp Person"}), [])

	def test_a_second_create_adds_nothing(self):
		sample_data.create_sample_data()
		before = get_row_counts()
		sample_data.create_sample_data()
		self.assertEqual(get_row_counts(), before)

	def test_a_sample_login_is_signed_out_before_the_next_camp(self):
		sample_data.create_sample_data()
		director = sample_data.get_login_users()["director"]
		row = (frappe.generate_hash(), director)
		frappe.db.sql(
			"insert into tabSessions (sid, user, lastupdate, status) values (%s, %s, now(), 'Active')", row
		)

		with patch.object(frappe.db, "commit") as commit:
			sample_data.delete_all_data()
			self.assertFalse(frappe.db.exists("Sessions", {"user": director}))
			sample_data.create_sample_data()

		commit.assert_not_called()

	def test_the_sample_camp_has_each_kind_of_family_and_registration(self):
		sample_data.create_sample_data()
		rows = frappe.get_all("Cmp Household Member", fields=["member", "household_role"])
		children = [row.member for row in rows if row.household_role == "Child"]
		self.assertGreater(len(children), len(set(children)))
		self.assertIn("Other Adult", {row.household_role for row in rows})
		grades = frappe.get_all("Cmp Person", filters={"name": ("in", children)}, pluck="grade")
		self.assertIn("Grade 12", grades)
		statuses = set(frappe.get_all("Cmp Registration", pluck="status"))
		self.assertEqual(statuses, {"Confirmed", "Waitlisted", "Pending"})
		users = sample_data.get_login_users()
		self.assertEqual(list(users), list(sample_data.LOGINS))
		for login, user in users.items():
			with self.subTest(login=login):
				self.assertTrue(frappe.db.exists("Cmp Person", {"user": user}))
				self.assertFalse(frappe.db.sql("select 1 from __Auth where name = %s", user))
		# The card on camp-setup links each address to its user.
		for login in sample_data.get_sample_data()["logins"]:
			self.assertEqual(get_address(login["user"]), login["email"])

	def test_the_sample_nurse_has_one_health_form_to_review(self):
		sample_data.create_sample_data()
		waiting = frappe.get_all("Cmp Health Profile", {"review_status": "Not Reviewed"}, pluck="person_name")
		self.assertEqual(waiting, ["Mark Jerusalem"])

		joel = frappe.db.get_value("Cmp Person", {"first_name": "Joel", "last_name": "Ramah"})
		flags = get_flags([joel])[joel]
		self.assertEqual(
			(flags["is_reviewed"], flags["allergy_severity"], flags["needs_epinephrine"]),
			(True, "Severe", True),
		)
		self.assertIn("nut-free", flags["staff_note"])

	def test_the_sample_staff_have_checks_in_several_states(self):
		sample_data.create_sample_data()
		statuses = set(frappe.get_all("Cmp Background Check", pluck="status"))
		self.assertEqual(statuses, {"Cleared", "Expired", "Requested"})
		sample_data.delete_all_data()
		self.assertTrue(
			frappe.db.exists("Cmp Background Check Type", "Background Check"), "The camp's own list"
		)

	def test_one_of_the_sample_staff_is_cleared(self):
		sample_data.create_sample_data()
		weeks = dict(frappe.get_all("Cmp Session", fields=["name", "title"], as_list=True))
		places = {(place.attendee_name, weeks[place.event]): place for place in get_clearance()}
		# test_sample_camp_days.py looks at those who serve now.
		places = {key: place for key, place in places.items() if key[1] not in (NIGHTS, DAYS)}
		self.assertEqual(
			{key: (bool(place.is_cleared), place.missing) for key, place in places.items()},
			{
				("Timothy Lystra", "Junior Week"): (True, ["Health form"]),
				("Timothy Lystra", "Middle School Week"): (True, ["Health form"]),
				("Titus Crete", "Junior Week"): (False, ["Health form", "Staff Agreement"]),
			},
		)
		for place in places.values():
			last_day = frappe.db.get_value("Cmp Session", place.event, "end_date")
			self.assertEqual(is_cleared(place.attendee, place.selection, last_day), place.is_cleared)
		titus = places["Titus Crete", "Junior Week"]
		self.assertEqual({row.state for row in titus.checks.values()}, {"Waiting", "Missing"})
		with self.set_user(sample_data.get_login_users()["counselor"]):
			page = get_staff_page()
		self.assertEqual(page["application"]["stage"], "Hired")
		self.assertEqual(
			(len(page["weeks"]), [item["label"] for item in page["items"]]), (3, ["Health form"])
		)

	def test_half_of_the_campers_of_last_season_are_back(self):
		self.enterContext(self.change_settings("Cmp Settings", season_start_month="September"))
		with at("2027-01-15 12:00:00"):
			sample_data.create_sample_data()
			total = run("Camp Returning Campers")["result"][-1]
			self.assertEqual((total["came"], total["back"]), (8, 4))
			open_things = [(row["what"], row["detail"]) for row in run("Camp Season Close")["result"]]
			self.assertEqual([what for what, _detail in open_things], ["Incident"])

			message = frappe.get_doc(doctype="Cmp Message", send_to="Returning Families", subject="Hello")
			summary = get_summary(message.insert().name)
			self.assertIsNone(summary["too_early"])
			invited = [person["label"] for person in summary["people"]]
			self.assertCountEqual(invited, ["Amram Goshen", "Damaris Troas", "Jethro Midian"])
			left_out = {
				row["reason"]: [person["label"] for person in row["people"]] for row in summary["left_out"]
			}
			self.assertEqual(
				left_out,
				{
					# The father of Moses is invited.
					"Said no to such emails, or somebody with the same address did": ["Jochebed Goshen"],
					"No camp week fits": ["Hobab Midian"],
				},
			)

			users = sample_data.get_login_users()
			with self.set_user(users["director"]):
				weeks = get_season_to_copy()["sessions"]
			self.assertEqual(
				[(week["title"], bool(week["copy"])) for week in weeks],
				[("Day Camp 2026", True), ("Teen Week 2026", True)],
			)
			with self.set_user(users["parent"]):
				again = [person["first_name"] for person in get_home()["again"]]
			self.assertEqual(again, ["Moses"], "Aaron is at camp now, and Miriam comes in a month")

		last = {"event.start_date": ("<", "2026-12-01")}
		fields = ["status", "payment_status", "override_reason", "overridden_by"]
		rows = frappe.get_all("Cmp Registration", filters=last, fields=fields, as_list=True, distinct=True)
		self.assertEqual(list(rows), [("Confirmed", "Paid", None, None)])
		copied_from = frappe.db.get_value("Cmp Session", {"title": "Day Camp 1"}, "copied_from")
		self.assertEqual(frappe.db.get_value("Cmp Session", copied_from, "title"), "Day Camp 2026")

	def test_last_season_is_another_season_on_any_day(self):
		first_week = sample_data.SESSIONS[0][2]
		for number in range(366):
			day = add_days("2027-01-01", number)
			last = get_season(add_days(day, -sample_data.DAYS_AGO))
			self.assertLess(last, get_season(add_days(day, first_week)), day)

	def test_the_sample_applications_are_in_two_stages(self):
		sample_data.create_sample_data()
		filters = {"kind": "Application"}
		applications = frappe.get_all(RESPONSE, filters=filters, fields=["name", "full_name", "stage"])
		self.assertEqual(
			{(row.full_name, row.stage) for row in applications},
			{("Timothy Lystra", "Hired"), ("Martha Bethany", "Interview")},
		)
		for row in applications:
			answered = [referee.status != "Requested" for referee in get_referees(row.name)]
			with self.subTest(row.full_name):
				self.assertEqual(sorted(answered), [row.stage == "Hired", True])
				self.assertTrue(all(answer.answer for answer in frappe.get_doc(RESPONSE, row.name).answers))
		self.assertFalse(
			frappe.db.exists("Email Queue Recipient", {"recipient": ("like", "%@campit.example.com")})
		)

	def test_a_camp_with_its_own_questions_gets_no_sample_application(self):
		make_form([{"label": "Why?"}], title="Staff Application", kind="Application")
		sample_data.create_sample_data()
		self.assertFalse(frappe.db.exists(RESPONSE, {"kind": ("in", ("Application", "Reference"))}))
		reference = {"title": "Staff Reference"}
		self.assertFalse(frappe.db.get_value("Cmp Question Set", reference, "is_active"))

	def test_the_sample_waivers_are_in_each_state(self):
		sample_data.create_sample_data()
		forms = [form for form in get_required_forms() if form.needed_for == "Every Camper"]
		self.assertEqual([form.title for form in forms], ["Medical Consent", "Release Waiver"])
		coming = {"status": "Confirmed", "is_staff": 0, "event.start_date": (">", nowdate())}
		names = frappe.get_all("Cmp Registration", filters=coming, pluck="name")
		states = {
			tuple(get_form_state(form, frappe.get_doc("Cmp Registration", name)).state for form in forms)
			for name in names
		}
		self.assertEqual(states, {("Done", "Done"), ("Missing", "Done"), ("Missing", "Needs Correction")})
		with patch.object(frappe.db, "set_value") as set_value:
			save_summaries({"name": ("in", names)})
		set_value.assert_not_called()

		with self.set_user(sample_data.get_login_users()["parent"]):
			miriam = get_own_registrations({**coming, "attendee_name": "Miriam Goshen"})[0]
			people = get_form(forms[1].name, miriam.name)["people"]
		states = {person["first_name"]: person["state"] for person in people}
		self.assertEqual(states, {"Miriam": "Needs Correction", "Aaron": "Done"})

	def test_a_waiver_that_the_camp_uses_gets_no_sample_signature(self):
		waiver = make_waiver(title="Release Waiver")
		sample_data.create_sample_data()
		self.assertFalse(frappe.db.exists("Cmp Form Response", {"question_set": waiver.name}))

	def test_the_sample_parent_can_sign_up_each_child(self):
		sample_data.create_sample_data()
		with self.set_user(sample_data.get_login_users()["parent"]):
			register = get_register()
		self.assertTrue(register["children"])
		for child in register["children"]:
			with self.subTest(child["first_name"]):
				states = {choice["state"] for choice in register["choices"][child["name"]].values()}
				self.assertIn("Open", states)

	def test_the_camps_own_records_are_counted_then_deleted_and_other_users_stay(self):
		user = make_user("Camp Family")
		sample_data.create_sample_data()
		person = make_person("Anna", user=user)
		person.add_comment("Comment", "Called the office")
		make_household("Testfamily", {person.name: "Adult"})
		self.assertEqual(
			sample_data.get_own_counts(),
			[{"label": "Person", "count": 1}, {"label": "Household", "count": 1}],
		)

		roles = frappe.get_roles(user)
		sample_data.delete_all_data()
		self.assertEqual(
			[frappe.db.count(doctype) for doctype in sample_data.RECORD_TYPES],
			[0] * len(sample_data.RECORD_TYPES),
		)
		self.assertFalse(frappe.db.exists("Comment", {"reference_doctype": "Cmp Person"}))
		self.assertEqual(frappe.get_roles(user), roles)

	def test_the_spreadsheets_of_an_import_of_camp_records_are_deleted(self):
		camp, camp_file = make_import("Cmp Person")
		other, other_file = make_import("Contact")

		sample_data.delete_all_data()

		self.assertFalse(frappe.db.exists("Data Import", camp))
		self.assertFalse(frappe.db.exists("File", camp_file))
		self.assertTrue(frappe.db.exists("Data Import", other))
		self.assertTrue(frappe.db.exists("File", other_file))

	def test_nothing_is_deleted_after_an_online_payment(self):
		make_person("Anna")
		with patch.object(sample_data, "has_online_payment", return_value=True):
			self.assertRaises(frappe.ValidationError, sample_data.delete_all_data)
			self.assertRaises(frappe.ValidationError, sample_data.delete_data, "Campit")
		self.assertEqual(frappe.db.count("Cmp Person"), 1)

	def test_the_camp_name_must_be_typed(self):
		with patch.object(sample_data, "start_job") as start:
			self.assertRaises(frappe.ValidationError, sample_data.delete_data, "Some other camp")
			start.assert_not_called()
			sample_data.delete_data(sample_data.get_camp()["name"])
			start.assert_called_once()

	def test_only_a_system_manager_uses_the_card(self):
		with self.set_user(make_user("Camp Director")):
			self.assertRaises(frappe.PermissionError, sample_data.get_sample_data)
			self.assertRaises(frappe.PermissionError, sample_data.add_sample_data)
			self.assertRaises(frappe.PermissionError, sample_data.delete_data, "Campit")

	def test_a_second_job_is_refused(self):
		with patch.object(sample_data, "is_job_enqueued", return_value=True):
			self.assertRaises(frappe.ValidationError, sample_data.add_sample_data)

	def test_no_email_goes_to_a_sample_address(self):
		make_email_account()
		sample = sample_data.get_login_emails()["parent"]
		queued = frappe.sendmail([sample, "someone@example.com"], subject="Hello", message="Hello")
		statuses = {row.recipient: row.status for row in queued.recipients}
		self.assertEqual(statuses, {sample: "Sent", "someone@example.com": "Not Sent"})

		queued = frappe.sendmail([sample], subject="Hello", message="Hello")
		self.assertEqual(queued.status, "Sent")


def make_file(**values) -> str:
	file = {"doctype": "File", "file_name": f"{frappe.generate_hash(length=8)}.csv", "is_private": 1}
	content = f"First Name\n{frappe.generate_hash()}"
	return frappe.get_doc({**file, "content": content, **values}).insert(ignore_permissions=True).name


def make_import(doctype: str) -> tuple[str, str]:
	"""An import of *doctype* and the spreadsheet attached to it."""
	values = {"doctype": "Data Import", "reference_doctype": doctype, "import_type": "Insert New Records"}
	name = frappe.get_doc(values).insert(ignore_permissions=True).name
	return name, make_file(attached_to_doctype="Data Import", attached_to_name=name)


def make_email_account() -> None:
	if not frappe.db.exists("Email Account", {"default_outgoing": 1}):
		account = {
			"doctype": "Email Account",
			"email_account_name": "Camp Test",
			"email_id": "office@example.com",
			"enable_outgoing": 1,
			"default_outgoing": 1,
			"smtp_server": "localhost",
			"no_smtp_authentication": 1,
		}
		with patch("frappe.email.doctype.email_account.email_account.EmailAccount.validate_smtp_conn"):
			frappe.get_doc(account).insert(ignore_permissions=True)
		# Frappe remembers the account it found, also after the rollback that takes it away at the end of a test.
		frappe.db.after_rollback.add(partial(setattr, frappe.local, "outgoing_email_account", {}))


class TestDemoSite(IntegrationTestCase):
	def setUp(self):
		sample_data.delete_all_data()
		frappe.defaults.clear_default(key=demo.MARK, parent="__global")
		self.login_manager = MagicMock()
		patcher = patch.object(frappe.local, "login_manager", self.login_manager, create=True)
		patcher.start()
		self.addCleanup(patcher.stop)

	def sign_in(self, login: str) -> str:
		# Without the rate limit, which needs a request.
		return demo.sign_in.__wrapped__(login)

	def test_without_the_switch_no_sample_login_signs_in(self):
		sample_data.create_sample_data()
		frappe.db.set_global(demo.MARK, 1)
		self.assertEqual(demo.get_logins(), [])
		self.assertRaises(frappe.PermissionError, self.sign_in, "director")
		demo.reload_now()
		self.login_manager.login_as.assert_not_called()

	def test_the_switch_alone_deletes_nothing_on_a_real_camp(self):
		person = make_person("Anna").name
		with patch.dict(frappe.conf, {"campit_demo": 1}):
			demo.reload_now()
			self.assertFalse(demo.is_demo_site())
			self.assertRaises(frappe.PermissionError, self.sign_in, "director")
		self.assertTrue(frappe.db.exists("Cmp Person", person))

	def test_the_reload_deletes_what_visitors_left_under_a_sample_login(self):
		with patch.dict(frappe.conf, {"campit_demo": 1}):
			demo.reload_now()
			data_import, attached = make_import("Contact")
			loose = make_file()
			note = frappe.get_doc({"doctype": "Note", "title": frappe.generate_hash()}).insert().name
			director = sample_data.get_login_users()["director"]
			for doctype, name in (("Data Import", data_import), ("File", loose), ("Note", note)):
				frappe.db.set_value(doctype, name, "owner", director, update_modified=False)
			kept = make_file()

			demo.reload_now()

		for doctype, name in (
			("Data Import", data_import),
			("File", attached),
			("File", loose),
			("Note", note),
		):
			self.assertFalse(frappe.db.exists(doctype, name), f"{doctype} {name}")
		self.assertTrue(frappe.db.exists("File", kept))

	def test_a_demo_site_reloads_and_offers_the_sample_logins(self):
		with patch.dict(frappe.conf, {"campit_demo": 1}):
			demo.reload_now()
			self.assertTrue(demo.is_demo_site())
			make_person("Visitor")
			frappe.db.set_single_value("Cmp Settings", "camp_name", "Changed by a visitor")
			demo.reload_now()
			self.assertEqual(sample_data.get_own_counts(), [])
			self.assertEqual(frappe.get_cached_doc("Cmp Settings").camp_name, demo.CAMP["camp_name"])

			logins = [offered["login"] for offered in demo.get_logins()]
			self.assertEqual(logins, list(sample_data.LOGINS))
			self.assertEqual(self.sign_in("director"), "/desk")
			self.assertEqual(self.sign_in("parent"), "/camp")
			self.assertRaises(frappe.PermissionError, self.sign_in, "Administrator")

			# A visitor's own address is never taken into a new account.
			self.assertRaises(
				frappe.ValidationError, create_account.__wrapped__, "visitor@example.com", "Vera Visitor"
			)

			make_email_account()
			queued = frappe.sendmail(["someone@example.com"], subject="Hello", message="Hello")
			self.assertEqual(queued.status, "Sent")
