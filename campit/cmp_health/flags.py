# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The few health facts that staff may know about someone, for screens and prints outside Camp Health.

A warning shows at once, as the family gave it, and does not wait for the nurse. Everything else waits for her
words: the note for staff and the activity limits. The code that shows a flag checks who may see it.
"""

from datetime import date

import frappe
from frappe.utils import getdate

from campit.cmp_camp.derived import get_renewal_day
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import NO, REVIEWED, YES

# What staff read in the words of the family.
SHOWN = ("allergies", "food_allergies", "allergy_severity", "needs_epinephrine", "diet")
ANSWERS = {YES: True, NO: False}


def get_flags(people: list[str], start_date=None) -> dict[str, dict]:
	"""{person: what staff may know}, also for someone without a health form. The caller checks the reader.

	`has_allergies` and `needs_epinephrine` are None when nobody answered. `is_confirmed` says that the family
	finished the form for a camp week from *start_date*, or for one that starts today. `before_change` has the
	last reviewed value of each of SHOWN that the family has changed since, so that no warning just vanishes.
	`ask_nurse` says that the family's words about activity limits are newer than the review.
	"""
	profiles = frappe.get_all(
		"Cmp Health Profile",
		filters={"person": ("in", people)},
		fields=[
			"person",
			"confirmed_by_family_on",
			"review_status",
			"reviewed_facts",
			"has_allergies",
			*SHOWN,
			"has_activity_limits",
			"activity_limits",
			"staff_note",
			"staff_activity_limits",
		],
	)
	by_person = {profile.person: profile for profile in profiles}
	renewal_day = get_renewal_day(getdate(start_date))
	return {person: read(by_person.get(person, frappe._dict()), renewal_day) for person in people}


def read(profile: frappe._dict, renewal_day: date) -> dict:
	reviewed = frappe.parse_json(profile.reviewed_facts or "{}")
	changed = [field for field in SHOWN if reviewed and profile[field] != reviewed[field]]
	finished = profile.confirmed_by_family_on
	limits = profile.activity_limits
	return {
		"is_confirmed": bool(finished and finished >= renewal_day),
		"is_reviewed": profile.review_status == REVIEWED,
		"has_allergies": ANSWERS.get(profile.has_allergies),
		**{field: get_shown(field, profile.get(field)) for field in SHOWN},
		"before_change": {field: get_shown(field, reviewed[field]) for field in changed},
		"staff_note": profile.staff_note,
		"staff_activity_limits": profile.staff_activity_limits,
		"ask_nurse": limits != reviewed.get("activity_limits")
		or (profile.has_activity_limits == YES and not limits),
	}


def get_shown(field: str, value: str | None) -> str | bool | None:
	return ANSWERS.get(value) if field == "needs_epinephrine" else value
