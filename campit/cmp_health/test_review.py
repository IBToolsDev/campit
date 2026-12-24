# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The nurse's review: what it keeps, what a later change does to it, and an email that says nothing."""

from unittest.mock import patch

import frappe
from frappe.model.document import Document

from campit.cmp_camp.test_pickup import restrict
from campit.cmp_camp.test_sending import SendingTestCase, get_queued, make_address
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import (
	FOLLOW_UP,
	NOT_REVIEWED,
	REVIEWED,
)
from campit.cmp_health.doctype.cmp_health_profile.test_cmp_health_profile import make_medication, make_profile
from campit.cmp_health.flags import SHOWN
from campit.cmp_health.review import review, send_question
from campit.tests.people import make_household, make_person, make_user

# A fact for each field that a family types in, so that a test finds the field that says too much.
FACTS = {
	"has_allergies": "Yes",
	"allergies": "Bee stings",
	"food_allergies": "Peanuts",
	"allergy_severity": "Severe",
	"needs_epinephrine": "Yes",
	"has_special_diet": "Yes",
	"diet": "Vegetarian",
	"has_conditions": "Yes",
	"conditions": "Epilepsy",
	"medical_notes": "Sleepwalks",
	"has_activity_limits": "Yes",
	"activity_limits": "No diving after surgery",
	"insurance_company": "Beta Insurance",
	"insurance_policy_number": "PX-4471",
	"physician_name": "Dr. Lane",
	"physician_phone": "555-0171",
	"emergency_contact_name": "Aunt Carol",
	"emergency_contact_phone": "555-0172",
}


def change_as_family(profile: Document, **values) -> Document:
	"""Save *values* as the web app does for a family."""
	profile.reload()
	profile.update(values)
	profile.flags.from_family = True
	profile.save(ignore_permissions=True)
	return profile


class ReviewTestCase(SendingTestCase):
	def setUp(self):
		super().setUp()
		self.nurse = make_user("Camp Nurse")
		self.profile = make_profile(self.anna.name, **FACTS)

	def review(
		self, status: str = REVIEWED, note: str | None = None, limits: str | None = None, **options
	) -> None:
		user, modified = options.pop("user", self.nurse), options.pop("modified", None)
		with self.set_user(user):
			review(
				self.profile.name, status, note, limits, modified or self.profile.reload().version, **options
			)
		self.profile.reload()


class TestReview(ReviewTestCase):
	def test_reviewed_keeps_what_staff_may_know(self):
		self.review(note=" Ask Anna to sit out when she is tired. ", limits="No diving")
		self.assertEqual(self.profile.review_status, REVIEWED)
		self.assertEqual(self.profile.staff_note, "Ask Anna to sit out when she is tired.")
		self.assertEqual(
			(self.profile.staff_activity_limits, self.profile.reviewed_by), ("No diving", self.nurse)
		)
		self.assertEqual(self.profile.get_reviewed()["food_allergies"], "Peanuts")

	def test_only_camp_health_reviews(self):
		for profile in ("Camp Office", "Camp Treasurer", "Camp Counselor", "Camp Family"):
			with self.subTest(profile), self.assertRaises(frappe.PermissionError):
				self.review(user=make_user(profile))
		self.assertEqual(self.profile.review_status, NOT_REVIEWED)

	def test_a_form_that_the_family_changed_meanwhile_is_read_again(self):
		seen = self.profile.reload().version
		change_as_family(self.profile, medical_notes="Sleepwalks, and is afraid of the dark")
		with self.assertRaisesRegex(frappe.ValidationError, "look at it again"):
			self.review(modified=seen)
		self.assertEqual(self.profile.review_status, NOT_REVIEWED)

	def test_a_second_try_passes_and_asks_once(self):
		seen = self.profile.reload().version
		with patch.object(frappe, "enqueue") as enqueue:
			for _attempt in range(2):
				self.review(FOLLOW_UP, "Rest at noon", question="How often?", modified=seen)
			self.assertEqual(enqueue.call_count, 1)
			self.review(FOLLOW_UP, "Rest at noon and at night", question="How often?")
			self.assertEqual(enqueue.call_count, 1, "Only the note is new")
			self.review(FOLLOW_UP, question="How often, and since when?")
			self.assertEqual(enqueue.call_count, 2)

	def test_a_question_is_needed_to_ask_and_goes_with_the_review(self):
		with self.assertRaisesRegex(frappe.ValidationError, "want to ask"):
			self.review(FOLLOW_UP, question=" ")
		self.assertRaises(frappe.ValidationError, self.review, NOT_REVIEWED)
		self.review(FOLLOW_UP, question="How often?")
		self.assertEqual(self.profile.review_question, "How often?")
		self.review()
		self.assertIsNone(self.profile.review_question)

	def test_each_change_by_the_family_waits_for_the_nurse_again(self):
		self.review(FOLLOW_UP, "Rest at noon", question="How often?")
		change_as_family(self.profile, conditions="Epilepsy since 2024")
		self.assertEqual(
			(self.profile.review_status, self.profile.staff_note), (NOT_REVIEWED, "Rest at noon")
		)
		self.assertEqual(self.profile.review_question, "How often?")

	def test_the_review_shows_old_and_new(self):
		self.assertEqual(self.profile.get_changes(), [], "Everything is new before the first review")
		self.review()
		change_as_family(self.profile, food_allergies=None, diet="No milk")
		found = [(change["before"], change["now"]) for change in self.profile.get_changes()]
		self.assertEqual(found, [("Peanuts", None), ("Vegetarian", "No milk")])
		self.review(FOLLOW_UP, question="No peanut allergy any more?")
		self.assertEqual(len(self.profile.get_changes()), 2, "A question approves nothing")
		self.review()
		self.assertEqual(self.profile.get_changes(), [])

	def test_what_the_nurse_types_in_needs_no_review(self):
		self.review()
		with self.set_user(self.nurse):
			self.profile.update({"food_allergies": "Peanuts and cashews"}).save()
		self.assertEqual(self.profile.review_status, REVIEWED)
		self.assertEqual(self.profile.get_changes(), [])


class TestQuestion(ReviewTestCase):
	def test_the_email_says_only_that_the_nurse_has_a_question(self):
		make_medication(self.anna.name, medication_name="Valproate")
		self.review(FOLLOW_UP, "Rest at noon", "No diving", question="How often are the seizures?")
		send_question(self.profile.name)

		[email] = get_queued(self.address)
		self.assertIn("The nurse has a question. Please call the camp.", email["text"])
		self.assertIn("Anna", email["text"])
		copy = frappe.get_last_doc("Communication", {"recipients": self.address})
		texts = f"{email['subject']} {email['text']} {email['html']} {copy.subject} {copy.content}"
		secrets = [value for value in FACTS.values() if value not in ("Yes",)]
		for secret in (
			*secrets,
			"Valproate",
			"seizures",
			"Rest at noon",
			"No diving",
			"allerg",
			"Testfamily",
		):
			self.assertNotIn(secret, texts)
		# The office and Camp Finance open the page of a person too, and only the nurse the health form.
		self.assertEqual(
			(copy.reference_doctype, copy.reference_name), (self.profile.doctype, self.profile.name)
		)
		self.assertEqual({row.link_doctype for row in copy.timeline_links}, {self.profile.doctype})

	def test_it_goes_to_each_household_of_the_child_and_never_to_the_child(self):
		father = make_person("Peter", 41, primary_email=self.other_address)
		make_household("Otherfamily", {father.name: "Adult", self.anna.name: "Child"})
		self.review(FOLLOW_UP, question="How often?")
		send_question(self.profile.name)
		self.assertEqual(len(get_queued(self.address)), 1)
		self.assertEqual(len(get_queued(self.other_address)), 1)
		self.assertEqual(get_queued(self.anna.primary_email), [])

	def test_an_address_that_a_restricted_person_reads_too_gets_nothing(self):
		"""The office sees on the form that no email reaches the mother, and calls her."""
		father = make_person("Peter", 41, primary_email=self.address.upper())
		aunt = make_person("Carol", 39, primary_email=self.other_address)
		make_household("Otherfamily", {father.name: "Adult", aunt.name: "Adult", self.anna.name: "Child"})
		restrict(self.anna.name, father.name)
		self.review(FOLLOW_UP, question="How often?")
		send_question(self.profile.name)
		self.assertEqual(get_queued(self.address), [])
		self.assertEqual(len(get_queued(self.other_address)), 1)
		self.profile.run_method("onload")
		[problem] = self.profile.get_onload("email_problems")
		self.assertIn("no email address of their own", problem)

	def test_an_adult_without_a_household_gets_their_own(self):
		address = make_address()
		adult = make_person("Micah", 25, primary_email=address)
		self.profile = make_profile(adult.name)
		self.review(FOLLOW_UP, question="How often?")
		send_question(self.profile.name)
		self.assertEqual(len(get_queued(address)), 1)

	def test_nothing_goes_out_when_the_family_was_faster(self):
		self.review(FOLLOW_UP, question="How often?")
		change_as_family(self.profile, medical_notes="Twice a year")
		send_question(self.profile.name)
		self.assertEqual(get_queued(self.address), [])

	def test_the_form_names_whom_no_email_reaches(self):
		self.change_mother(primary_email=None)
		self.review(FOLLOW_UP, question="How often?")
		self.profile.run_method("onload")
		self.assertIn("no email address", self.profile.get_onload("email_problems")[0])

	def test_every_shown_flag_is_a_fact(self):
		self.assertLessEqual(set(SHOWN), set(FACTS))


class TestContacts(ReviewTestCase):
	def restrict(self, **values) -> Document:
		restriction = {
			"doctype": "Cmp Pickup Restriction",
			"child": self.anna.name,
			"reason": "A court said so",
		}
		return frappe.get_doc({**restriction, **values}).insert()

	def get_notices(self) -> list:
		"""What the Camp Manager got since the last call."""
		fields = ["subject", "document_name"]
		found = frappe.get_all("Notification Log", filters={"for_user": self.manager}, fields=fields)
		frappe.db.delete("Notification Log")
		return found

	def test_the_camp_managers_hear_of_a_contact_who_must_not_collect_the_child(self):
		self.manager = make_user("Camp Office")
		self.get_notices()
		someone = self.restrict(restricted_name="Someone Else")
		self.assertEqual(self.get_notices(), [])

		# The family names someone after the camp wrote the restriction.
		change_as_family(self.profile, emergency_contact_2_name="Someone Else")
		[notice] = self.get_notices()
		self.assertEqual(notice.document_name, someone.name)
		self.assertIn("Ask the nurse", notice.subject)
		self.assertNotIn("Someone", notice.subject)
		change_as_family(self.profile, diet="Vegan")
		self.assertEqual(self.get_notices(), [])

		# And the other way round.
		aunt = self.restrict(restricted_name="aunt  CAROL")
		self.assertIn(aunt.name, [notice.document_name for notice in self.get_notices()])
