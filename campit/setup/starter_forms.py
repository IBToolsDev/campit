# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The waivers that a camp starts with. The texts are samples, not legal advice.

Each is switched off until the camp has had its own lawyer or insurance company read it. From then on it is the
camp's, so nothing here changes one that exists.
"""

import frappe

RELEASE_WAIVER, MEDICAL_CONSENT, RETREAT_WAIVER = "Release Waiver", "Medical Consent", "Retreat Waiver"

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

TEXTS = {
	RELEASE_WAIVER: RELEASE_TEXT,
	MEDICAL_CONSENT: MEDICAL_TEXT,
	RETREAT_WAIVER: RETREAT_TEXT,
}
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
		add_forms(FORMS_OF_CAMP_TYPE.get(settings.camp_type, (RELEASE_WAIVER, MEDICAL_CONSENT)))


def get_body(title: str) -> str:
	text = "".join(TEXTS[title].splitlines()).replace("<li>", EDITOR_POINT)
	return f'<div class="ql-editor read-mode">{text}</div>'


def add_forms(titles: tuple[str, ...]) -> None:
	for title in titles:
		if frappe.db.exists("Cmp Question Set", {"title": title}):
			continue
		form = {
			"doctype": "Cmp Question Set",
			"title": title,
			"kind": "Waiver",
			"body": get_body(title),
			"requires_signature": 1,
			"needed_for": "Every Camper",
			"valid_for": "Annual",
			"blocks_check_in": 1,
			"with_health_form": int(title == MEDICAL_CONSENT),
			"is_active": 0,
			"is_sample": 1,
		}
		frappe.get_doc(form).insert(ignore_permissions=True)
