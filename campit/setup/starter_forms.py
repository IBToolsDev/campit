# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The waivers that a camp starts with, and the questions for the people who want to serve and for their referees.
The texts are samples, not legal advice.

Each is switched off until the camp has read it, and a waiver until its own lawyer or insurance company has. From
then on it is the camp's, so nothing here changes one that exists.
"""

import frappe

from campit.cmp_camp.doctype.cmp_question_set.cmp_question_set import (
	APPLICATION,
	EVERY_CAMPER,
	EVERY_STAFF_MEMBER,
	REFERENCE,
	WAIVER,
)

RELEASE_WAIVER, MEDICAL_CONSENT, RETREAT_WAIVER = "Release Waiver", "Medical Consent", "Retreat Waiver"
STAFF_AGREEMENT = "Staff Agreement"
STAFF_APPLICATION, STAFF_REFERENCE = "Staff Application", "Staff Reference"

RELEASE_TEXT = """
<p>Camp is active. Campers swim, hike, climb, play games and sometimes ride in a vehicle with their group. We plan for safety, but no camp can prevent every accident or illness.</p>
<p><strong>What I know</strong></p>
<ul>
<li>I am the parent or legal guardian of each child for whom I sign, or I am an adult and sign for myself.</li>
<li>Camp has risks, such as falls, injuries, illness, insects and bad weather. Some of them are serious.</li>
</ul>
<p><strong>What I agree to</strong></p>
<ul>
<li>The camper may take part in all activities of the camp, except the ones that I tell the camp about in writing.</li>
<li>I accept the risks of camp for the camper and for myself.</li>
<li>As far as the law allows, I do not hold the camp, its staff or its volunteers responsible for an injury, an illness or a loss that comes from these risks. This does not cover harm that someone causes on purpose or through gross negligence.</li>
<li>The camper follows the rules of the camp. The camp may send home a camper who puts others in danger, and I will then come for the camper.</li>
<li>The camp does not pay for lost or broken belongings.</li>
</ul>
"""
MEDICAL_TEXT = """
<p>If a camper gets sick or hurt, we call you first. This consent is for the time until we reach you.</p>
<ul>
<li>I am the parent or legal guardian of each child for whom I sign, or I am an adult and sign for myself.</li>
<li>The camp may give the camper first aid and everyday care.</li>
<li>In an emergency, the camp may call an ambulance or bring the camper to a doctor or a hospital. If the camp cannot reach me in time, a licensed doctor may give the care that the camper needs, such as X-rays, medicine or surgery.</li>
<li>The camp may show the health form to the people who treat the camper.</li>
<li>My insurance or I pay for this care.</li>
<li>What I wrote in the health form is true and complete. I tell the camp about each change before camp starts.</li>
</ul>
"""
RETREAT_TEXT = """
<p>A retreat has games, time outdoors and shared rooms. We plan for safety, but we cannot prevent every accident or illness.</p>
<ul>
<li>I am the parent or legal guardian of each child for whom I sign, or I am an adult and sign for myself.</li>
<li>I accept the risks of the retreat for the guest and for myself. As far as the law allows, I do not hold the camp, its staff or its volunteers responsible for an injury, an illness or a loss that comes from them. This does not cover harm that someone causes on purpose or through gross negligence.</li>
<li>In an emergency, the camp may get medical care for the guest. The camp calls the family as soon as it can.</li>
</ul>
"""

STAFF_TEXT = """
<p>Thank you for serving at camp. Children and their parents trust us, so each of us keeps these rules.</p>
<p><strong>With children</strong></p>
<ul>
<li>I am never alone with one child where nobody can see us.</li>
<li>I touch a child only in ways that are open and safe, and never in anger.</li>
<li>I keep no secrets with a child, and I do not write to campers in private.</li>
<li>I take photos of campers only when the camp asks me to.</li>
<li>When a child is hurt or in danger, or tells me so, I tell the camp director at once. I also report it to the authorities when the law asks me to.</li>
</ul>
<p><strong>At camp</strong></p>
<ul>
<li>I follow the safety rules of the camp and what its leaders ask me to do.</li>
<li>I use no alcohol, tobacco or illegal drugs while I serve.</li>
<li>I keep private what I learn about campers and their families.</li>
<li>What I told the camp about myself is true. I tell the camp when something changes.</li>
<li>The camp may end my service at any time.</li>
</ul>
"""

TEXTS = {
	RELEASE_WAIVER: RELEASE_TEXT,
	MEDICAL_CONSENT: MEDICAL_TEXT,
	RETREAT_WAIVER: RETREAT_TEXT,
	STAFF_AGREEMENT: STAFF_TEXT,
}
LONG_ANSWER, CHOICE = "Small Text", "Select"
# Title: what is not the same for each form of questions.
QUESTIONS = {
	STAFF_APPLICATION: {
		"kind": APPLICATION,
		"references_needed": 2,
		"description": "We are glad that you would like to serve at our camp. Please tell us about yourself.",
		"questions": [
			{
				"label": "What experience do you have with children or at a camp?",
				"question_type": LONG_ANSWER,
				"is_required": 1,
			},
			{
				"label": "Which weeks can you serve?",
				"question_type": "Data",
				"help_text": "Such as all summer, or June 7 to 19.",
				"is_required": 1,
			},
			{"label": "Which church do you belong to?", "question_type": "Data", "is_required": 1},
			{
				"label": "How did you come to faith in Jesus Christ, and what does he mean to you today?",
				"question_type": LONG_ANSWER,
				"is_required": 1,
			},
			{
				"label": "I agree with the statement of faith of the camp",
				"question_type": "Check",
				"help_text": "If you do not know it yet, please ask the camp for it.",
				"is_required": 1,
			},
		],
	},
	STAFF_REFERENCE: {
		"kind": REFERENCE,
		"questions": [
			{
				"label": "How long have you known this person, and from where?",
				"question_type": "Data",
				"is_required": 1,
			},
			{
				"label": "How do they work with children?",
				"question_type": LONG_ANSWER,
				"help_text": "An example helps us most.",
				"is_required": 1,
			},
			{
				"label": "Is there any reason why this person should not work with children?",
				"question_type": CHOICE,
				"options": "No\nYes",
				"is_required": 1,
			},
			{
				"label": "What is the reason?",
				"question_type": LONG_ANSWER,
				"help_text": "If you would rather tell us on the phone, write that here.",
				"is_required": 1,
				"depends_on_field": "Is there any reason why this person should not work with children?",
				"depends_on_value": "Yes",
			},
			{
				"label": "Would you let them look after your own child?",
				"question_type": CHOICE,
				"options": "Yes\nNo\nI am not sure",
				"is_required": 1,
			},
			{"label": "What else should we know?", "question_type": LONG_ANSWER},
		],
	},
}
# A camp of every type needs people who serve.
STAFF_FORMS = (*QUESTIONS, STAFF_AGREEMENT)
# At a family camp the parents are there, so nobody else consents to a doctor for their child.
FORMS_OF_CAMP_TYPE = {
	"Family Camp": (RELEASE_WAIVER,),
	"Weekend Retreats": (RETREAT_WAIVER,),
}


# How Frappe's text editor keeps a point of a list. Without it, a read-only text shows no bullets.
EDITOR_POINT = '<li data-list="bullet"><span class="ql-ui" contenteditable="false"></span>'


def add_starter_forms() -> None:
	"""Give a camp that is set up the starter forms of its type. One whose title exists is skipped."""
	settings = frappe.get_cached_doc("Cmp Settings")
	if settings.is_set_up:
		waivers = FORMS_OF_CAMP_TYPE.get(settings.camp_type, (RELEASE_WAIVER, MEDICAL_CONSENT))
		add_forms((*waivers, *STAFF_FORMS))


def add_staff_forms() -> None:
	"""Patch: give a camp that was set up before them the forms about staff. The waivers that it deleted stay away."""
	if frappe.get_cached_doc("Cmp Settings").is_set_up:
		add_forms(STAFF_FORMS)


def get_body(title: str) -> str:
	text = "".join(TEXTS[title].splitlines()).replace("<li>", EDITOR_POINT)
	return f'<div class="ql-editor read-mode">{text}</div>'


def add_forms(titles: tuple[str, ...]) -> None:
	for title in titles:
		if not frappe.db.exists("Cmp Question Set", {"title": title}):
			values = QUESTIONS.get(title) or get_waiver(title)
			form = {"doctype": "Cmp Question Set", "title": title, "is_active": 0, "is_sample": 1, **values}
			frappe.get_doc(form).insert(ignore_permissions=True)


def get_waiver(title: str) -> dict:
	return {
		"kind": WAIVER,
		"body": get_body(title),
		"requires_signature": 1,
		"needed_for": EVERY_STAFF_MEMBER if title == STAFF_AGREEMENT else EVERY_CAMPER,
		"valid_for": "Annual",
		"blocks_check_in": 1,
		"with_health_form": int(title == MEDICAL_CONSENT),
	}
