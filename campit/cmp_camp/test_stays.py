# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""One open stay for each person, what ends it, and what an undo gives back."""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.desk.form.utils import update_comment
from frappe.model.document import Document
from frappe.model.rename_doc import update_document_title
from frappe.utils import get_datetime

from campit.cmp_camp import stays
from campit.cmp_camp.doctype.cmp_check_in.cmp_check_in import ON_SITE, RELEASED, UNDONE
from campit.cmp_camp.doctype.cmp_group_reservation.test_cmp_group_reservation import make_group
from campit.cmp_camp.doctype.cmp_registration.test_cmp_registration import make_registration
from campit.cmp_camp.on_site import CHECK_IN, get_midnight
from campit.cmp_camp.test_on_site import OnSiteTestCase
from campit.cmp_camp.test_pickup import add_pickup
from campit.cmp_staff.duty import DIRECTOR, GATE
from campit.tests.clock import at
from campit.tests.people import make_household, make_person

NEXT_WEEK = "Stayed for the next camp week"
NOT_RECORDED = "The release was not recorded"
NOT_THE_NEWEST = "Only the newest entry of this person can be undone."
TOO_LATE = "You can undo your own tap for 15 minutes. After that, ask a Camp Manager."


class StayTestCase(OnSiteTestCase):
	def begin(self, registration: Document, moment: str, user: str | None = None) -> str:
		with at(moment):
			return self.call(user or self.users[GATE], stays.begin, registration).name

	def end(self, check_in: str, moment: str, user: str | None = None, **values) -> None:
		with at(moment):
			self.call(
				user or self.users[GATE], stays.end, self.get_stay(check_in), get_datetime(moment), **values
			)

	def get_stay(self, check_in: str) -> frappe._dict:
		[stay] = stays.get_stays({"name": check_in})
		return stay

	def get_rows(self, person: str) -> list[tuple]:
		return [(row.name, row.status, row.notes) for row in stays.get_stays({"person": person})]

	def undo(self, check_in: str, moment: str, user: str | None = None, reason: str = "Wrong child") -> None:
		is_manager = user == self.users[DIRECTOR]
		with at(moment):
			self.call(user or self.users[GATE], stays.undo, self.get_stay(check_in), reason, is_manager)

	def assert_undo_refused(self, words: str, *args, **kwargs) -> None:
		with self.assertRaises(frappe.ValidationError) as refusal:
			self.undo(*args, **kwargs)
		self.assertEqual(str(refusal.exception), words)
		frappe.clear_messages()


class TestOneStay(StayTestCase):
	def test_a_row_says_who_when_and_where(self):
		first = self.begin(self.anna, f"{self.day(0)} 14:00")
		stay = frappe.get_doc(CHECK_IN, first)
		self.assertEqual(
			(stay.person, stay.registration, stay.event, stay.status, stay.is_staff, stay.checked_in_by),
			(self.anna.attendee, self.anna.name, self.week.name, ON_SITE, 0, self.users[GATE]),
		)
		self.assertEqual(stay.arrived_on, get_datetime(f"{self.day(0)} 14:00"))

	def test_a_child_stays_from_one_camp_week_into_the_next(self):
		later = self.make_running_week("Senior Week", 4, 9)
		again = make_registration(later, frappe.get_doc("Cmp Person", self.anna.attendee))
		first = self.begin(self.anna, f"{self.day(-2)} 14:00")
		second = self.begin(again, f"{self.day(4)} 14:00")
		self.assertEqual(
			self.get_rows(self.anna.attendee), [(first, RELEASED, NEXT_WEEK), (second, ON_SITE, None)]
		)
		before = self.get_stay(first)
		self.assertEqual(before.collected_at, self.get_stay(second).arrived_on)
		self.assertEqual((before.collected_by_name, before.released_by), (None, self.users[GATE]))

	def test_a_day_that_nobody_recorded_ends_with_the_next_arrival(self):
		first = self.begin(self.ben, f"{self.day(-1)} 09:00")
		second = self.begin(self.ben, f"{self.day(0)} 09:00")
		self.assertEqual(
			self.get_rows(self.ben.attendee), [(first, RELEASED, NOT_RECORDED), (second, ON_SITE, None)]
		)
		# As long as `on_site.get_stays` counted it before.
		self.assertEqual(self.get_stay(first).collected_at, get_midnight(get_datetime(self.day(-1))))

	def test_who_can_move_on(self):
		for registration, moment, now, can_move in (
			(self.anna, f"{self.day(-2)} 14:00", f"{self.day(3)} 23:00", False),
			(self.anna, f"{self.day(-2)} 14:00", f"{self.day(4)} 09:00", True),
			(self.anna, f"{self.day(-2)} 14:00", f"{self.day(6)} 09:00", True),
			(self.ben, f"{self.day(0)} 09:00", f"{self.day(0)} 15:00", False),
			(self.ben, f"{self.day(0)} 09:00", f"{self.day(1)} 09:00", True),
		):
			with self.subTest(registration.title, now=now), at(now):
				stay = self.get_stay(self.begin(registration, moment))
				with at(now):
					self.assertEqual(stays.can_move_on(stay), can_move)

	def test_a_request_starts_over_when_a_list_changed_before_it_got_the_lock(self):
		household = make_household("Testfamily", {self.anna.attendee: "Child"}).name
		pickup = add_pickup(household, "Naomi Neighbor")
		stays.lock_registrations([self.anna.name])
		read = frappe.db.get_values

		def read_from_before(doctype, *args, for_update=False, **kwargs):
			rows = read(doctype, *args, for_update=for_update, **kwargs)
			return rows if for_update or doctype != pickup.doctype else [*rows, ("removed", None)]

		with patch.object(frappe.db, "get_values", read_from_before):
			self.assertRaises(frappe.QueryDeadlockError, stays.lock_registrations, [self.anna.name])

	def test_the_group_keeps_its_leader_while_a_child_leaves(self):
		group = make_group(self.week, status="Closed")
		self.anna.db_set("group_reservation", group.name)
		with patch.object(stays, "lock_rows", wraps=stays.lock_rows) as lock_rows:
			stays.lock_registrations([self.anna.name])
		locked = [call.args[0] for call in lock_rows.call_args_list]
		self.assertEqual(locked[0], "Cmp Group Reservation")
		self.assertEqual(lock_rows.call_args_list[0].args[1], {"name": ("in", [group.name])})


class TestUndo(StayTestCase):
	def test_the_gate_undoes_its_own_tap_for_a_quarter_of_an_hour(self):
		today = self.day(0)
		first = self.begin(self.anna, f"{today} 14:00")
		self.assert_undo_refused(TOO_LATE, first, f"{today} 14:16")
		self.assert_undo_refused("Write down why.", first, f"{today} 14:14", reason=" ")
		self.undo(first, f"{today} 14:14")
		self.assertEqual(self.get_rows(self.anna.attendee), [(first, UNDONE, None)])

		self.begin(self.anna, f"{today} 15:00", self.users[DIRECTOR])
		second = self.get_rows(self.anna.attendee)[1][0]
		self.assert_undo_refused(TOO_LATE, second, f"{today} 15:01")
		self.undo(second, f"{today} 18:00", self.users[DIRECTOR])

	def test_a_release_that_was_wrong(self):
		# A job deletes the comments of a stay after it, and the next one can have its number.
		frappe.db.delete("Comment", {"reference_doctype": CHECK_IN})
		today = self.day(0)
		first = self.begin(self.anna, f"{today} 09:00")
		father = make_person("Aaron", 40)
		values = {
			"collected_by_name": "Aaron Testfamily",
			"collected_by": father.name,
			"overridden_by": self.users[DIRECTOR],
			"override_reason": "He showed a card",
			"notes": "By car",
		}
		self.end(first, f"{today} 16:00", **values)
		self.undo(first, f"{today} 16:14", reason="Wrong <i>father</i>")
		doc = frappe.get_doc(CHECK_IN, first)
		self.assertEqual(doc.status, ON_SITE)
		self.assertFalse([doc.get(field) for field in stays.END_FIELDS if doc.get(field)])
		[comment] = frappe.get_all(
			"Comment",
			filters={"reference_doctype": CHECK_IN, "reference_name": first},
			fields=["name", "content", "comment_type", "owner"],
		)
		# Frappe sends each browser with the row open the text of a "Comment".
		self.assertEqual((comment.comment_type, comment.owner), ("Info", self.users[GATE]))
		with self.assertRaisesRegex(frappe.PermissionError, "stays as it was written"):
			update_comment(comment.name, "Left with Aaron")
		for words in (
			"Wrong &lt;i&gt;father",
			"with Aaron Testfamily",
			"He showed a card",
			"Joel Testfamily",
		):
			self.assertIn(words, comment.content)

		self.end(first, f"{today} 17:00")
		self.assert_undo_refused(TOO_LATE, first, f"{today} 17:16")

	def test_only_the_newest_entry(self):
		today = self.day(0)
		first = self.begin(self.anna, f"{today} 09:00")
		self.end(first, f"{today} 10:00")
		second = self.begin(self.anna, f"{today} 10:05")
		for user in (self.users[GATE], self.users[DIRECTOR]):
			self.assert_undo_refused(NOT_THE_NEWEST, first, f"{today} 10:06", user)
		self.undo(second, f"{today} 10:07")
		# The dentist was real, and the arrival after it was not.
		self.assertEqual(self.get_rows(self.anna.attendee), [(first, RELEASED, None), (second, UNDONE, None)])
		self.undo(first, f"{today} 10:08")
		self.assertEqual(self.get_stay(first).status, ON_SITE)

	def test_an_arrival_gives_back_the_stay_that_it_ended(self):
		later = self.make_running_week("Senior Week", 4, 9)
		again = make_registration(later, frappe.get_doc("Cmp Person", self.anna.attendee))
		first = self.begin(self.anna, f"{self.day(-2)} 14:00")
		second = self.begin(again, f"{self.day(4)} 14:00")
		self.undo(second, f"{self.day(4)} 14:05")
		self.assertEqual(self.get_rows(self.anna.attendee), [(first, ON_SITE, None), (second, UNDONE, None)])

		first = self.begin(self.ben, f"{self.day(-1)} 09:00")
		second = self.begin(self.ben, f"{self.day(0)} 09:00")
		self.undo(second, f"{self.day(0)} 09:05")
		self.assertEqual(self.get_stay(first).status, ON_SITE)


class TestMerge(StayTestCase):
	def merge(self, old: str, new: str) -> None:
		update_document_title(doctype="Cmp Person", docname=old, name=new, merge=True)

	def test_someone_who_arrived_twice_is_here_once(self):
		"""The same child in Campit twice, and each of the two is at camp."""
		twin = self.make_camper("Anna", self.day_camp)
		today = self.day(0)
		for first, second, note in (
			(self.anna, twin, stays.MERGED),
			(self.make_camper("Cleo", self.day_camp), self.make_camper("Cleo"), stays.MERGED),
		):
			with self.subTest(note), at(f"{today} 12:00"):
				older = self.begin(first, f"{today} 08:00")
				newer = self.begin(second, f"{today} 09:00")
				self.merge(first.attendee, second.attendee)
				self.assertEqual(
					self.get_rows(second.attendee), [(older, RELEASED, note), (newer, ON_SITE, None)]
				)

	def test_a_merge_leaves_one_stay_as_it_is(self):
		today = self.day(0)
		first = self.begin(self.anna, f"{today} 08:00")
		other = self.make_camper("Anna", self.day_camp)
		self.merge(other.attendee, self.anna.attendee)
		self.assertEqual(self.get_rows(self.anna.attendee), [(first, ON_SITE, None)])

	def test_the_day_that_nobody_recorded(self):
		twin = self.make_camper("Ben")
		older = self.begin(self.ben, f"{self.day(-1)} 08:00")
		newer = self.begin(twin, f"{self.day(0)} 08:00")
		with at(get_datetime(f"{self.day(0)} 09:00") + timedelta(minutes=1)):
			self.merge(self.ben.attendee, twin.attendee)
		self.assertEqual(
			self.get_rows(twin.attendee), [(older, RELEASED, NOT_RECORDED), (newer, ON_SITE, None)]
		)
