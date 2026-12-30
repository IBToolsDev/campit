# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Email Templates that Campit sends with, and their first words.

Each is a starter record: a migrate adds one that is missing and changes none, so a camp's own words stay. A camp
that deletes one gets the first words back.
"""

import frappe

from campit.cmp_camp.placeholders import check_placeholders

CONFIRMED = "Camp Registration Confirmed"
WAITLISTED = "Camp Waitlisted"
PROMOTED = "Camp Promoted"
CHANGED = "Camp Registration Changed"
STAFF_PLACED = "Camp Staff Placed"
JOIN_LINK = "Camp Group Join Link"
INQUIRY = "Camp Inquiry Received"
HEALTH_QUESTION = "Camp Health Follow-Up"
CHECK_EXPIRING = "Camp Check Expiring"
REFERENCE_REQUEST = "Camp Reference Request"
STAFF_WELCOME = "Camp Staff Welcome"
FORMS_REMINDER = "Camp Forms Reminder"
BALANCE_DUE = "Camp Balance Due"
RECEIPT = "Camp Payment Receipt"
AID = "Camp Aid Awarded"
SEASON_THANK_YOU = "Camp Season Thank You"
SEASON_INVITATION = "Camp Season Invitation"

# What the emails about registrations fill in besides the names of the reader.
REGISTRATION_PLACEHOLDERS = ("campers", "camp_weeks", "registrations")

GREETING = "<p>Hello {{ first_name }},</p>"
CLOSING = "<p>If something is wrong or you have a question, answer this email.</p>"
# Template: subject, message, and the placeholders that it may use besides PLACEHOLDERS.
TEMPLATES = {
	CONFIRMED: (
		"Your registration at {{ camp_name }}",
		GREETING
		+ "<p>Thank you for registering with {{ camp_name }}. This is what we have for you.</p>"
		+ "{{ registrations }}"
		+ CLOSING,
		REGISTRATION_PLACEHOLDERS,
	),
	WAITLISTED: (
		"{{ campers }}: on the waitlist at {{ camp_name }}",
		GREETING
		+ "<p>There is no free place in {{ camp_weeks }} right now, so we put {{ campers }} on the waitlist."
		+ " You don't need to do anything.</p>"
		+ "{{ registrations }}"
		+ CLOSING,
		REGISTRATION_PLACEHOLDERS,
	),
	PROMOTED: (
		"A place at {{ camp_name }} for {{ campers }}",
		GREETING
		+ "<p>Good news: there is a place for {{ campers }} in {{ camp_weeks }}.</p>"
		+ "{{ registrations }}"
		+ "<p>If you can't come any more, please tell us soon, so that another camper can.</p>",
		REGISTRATION_PLACEHOLDERS,
	),
	CHANGED: (
		"A change for {{ campers }} at {{ camp_name }}",
		GREETING + "<p>{{ change }}</p>" + "{{ registrations }}" + CLOSING,
		(*REGISTRATION_PLACEHOLDERS, "change"),
	),
	# To the staff member, or to the guardian of a junior counselor, so `change` says who is on the staff and where.
	STAFF_PLACED: (
		"On the staff of {{ camp_name }}",
		GREETING
		+ "<p>{{ change }}</p>"
		+ "{{ registrations }}"
		+ "<p>Thank you for helping at camp. If these days don't work, please tell us soon.</p>"
		+ CLOSING,
		(*REGISTRATION_PLACEHOLDERS, "change"),
	),
	# To the leader, and to addresses that the leader typed, whose names the camp does not know.
	JOIN_LINK: (
		"{{ organization }}: register for {{ camp_week }}",
		"<p>Hello,</p>"
		+ "{{ leader_note }}"
		+ "<p>{{ organization }} has a group in {{ camp_week }} at {{ camp_name }}, {{ dates }}.</p>"
		+ '<p><a href="{{ join_link }}">Register with the group</a></p>'
		+ "<p>Or type this group code when you register: <b>{{ join_code }}</b></p>",
		("organization", "camp_week", "dates", "join_link", "join_code", "leader_note"),
	),
	# Anyone can type any address into the inquiry page, so nothing in here comes from the guest.
	INQUIRY: (
		"We got your request at {{ camp_name }}",
		"<p>Hello,</p>"
		+ "<p>Thank you for asking about bringing a group to {{ camp_name }}. We look at it, and then we write to"
		+ " you or call you.</p>"
		+ "<p>If you did not ask for this, you don't need to do anything.</p>",
		(),
	),
	# Anyone who sees the screen of a phone can read it, so it says nothing about health.
	HEALTH_QUESTION: (
		"{{ camper }}: please call {{ camp_name }}",
		GREETING + "<p>This is about {{ camper }}. The nurse has a question. Please call the camp.</p>",
		("camper",),
	),
	# It names no child and no form, for the same reason.
	FORMS_REMINDER: (
		"{{ camp_name }}: forms to finish before camp",
		GREETING
		+ "<p>Camp is coming, and we look forward to it. Something that we need from you before camp is not"
		+ " finished yet.</p>"
		+ '<p><a href="{{ forms_link }}">See what is missing</a></p>'
		+ "<p>You sign in first, so that nobody else sees it. If you have a question, answer this email.</p>",
		("forms_link",),
	),
	# The queue of emails keeps the subject for some weeks, so only the message names the check.
	CHECK_EXPIRING: (
		"{{ camp_name }}: something ends soon",
		GREETING
		+ "<p>{{ staff_check }} of {{ staff_member }} is good until {{ last_day }}. After that day the camp needs a"
		+ " new one.</p>"
		+ "<p>If you have it already, please send it to us. If you don't, answer this email, and we tell you what"
		+ " to do.</p>",
		("staff_check", "staff_member", "last_day"),
	),
	# An applicant can type any address, so of what they typed only the two names are in here.
	REFERENCE_REQUEST: (
		"{{ camp_name }} asks you for a reference",
		"<p>Hello {{ full_name }},</p>"
		+ "<p>{{ applicant }} would like to serve at {{ camp_name }} and named you as someone who knows them. We want"
		+ " to be sure about each person who works with children, so please answer a few questions.</p>"
		+ '<p><a href="{{ reference_link }}">Answer the questions</a></p>'
		+ "<p>The link is only for you. It works until {{ last_day }}, and you can send one answer. Only the camp"
		+ " reads what you write.</p>"
		+ "<p>If you do not know {{ applicant }}, you don't need to do anything.</p>",
		("applicant", "reference_link", "last_day"),
	),
	STAFF_WELCOME: (
		"You are on the staff of {{ camp_name }}",
		GREETING
		+ "<p>We are glad that you want to serve at {{ camp_name }}. Next, we place you in a camp week. Then the"
		+ " Staff screen of the camp app shows what you still need, such as the staff agreement, the health form and"
		+ " the staff checks.</p>"
		+ '<p><a href="{{ staff_link }}">Open the Staff screen</a></p>'
		+ CLOSING,
		("staff_link",),
	),
	BALANCE_DUE: (
		"{{ camp_name }}: still to pay for camp",
		GREETING
		+ "<p>Camp is coming, and we look forward to it. Please pay {{ amount }} by {{ due_on }}.</p>"
		+ "<p>Still to pay in all: {{ still_to_pay }}</p>"
		+ "<p>{{ how_to_pay }}</p>"
		+ "<p>If that is hard right now, please talk to us. Answer this email{{ or_call }}.</p>",
		("amount", "due_on", "still_to_pay", "how_to_pay", "or_call"),
	),
	RECEIPT: (
		"Your receipt from {{ camp_name }}",
		GREETING
		+ "<p>We received your payment. Thank you. Keep this email as your receipt.</p>"
		+ "<p><b>{{ camp_name }}</b><br>Date: {{ payment_date }}<br>Amount: {{ amount }}<br>Paid by: {{ payment_method }}</p>"
		+ "{{ payment_for }}"
		+ "<p>{{ still_to_pay }}</p>",
		("payment_date", "amount", "payment_method", "payment_for", "still_to_pay"),
	),
	AID: (
		"Help with the cost of camp for {{ campers }}",
		GREETING
		+ "<p>You asked for help with the cost for {{ campers }} in {{ camp_weeks }}.</p>"
		+ "<p>{{ answer }}</p>"
		+ "{{ registrations }}"
		+ CLOSING,
		(*REGISTRATION_PLACEHOLDERS, "answer"),
	),
	# The first words of a message that the office reads, changes and sends (campit/cmp_camp/season_close.py). They fit the
	# staff too, and a family whose camper could not come in the end. So they name no child and no money.
	SEASON_THANK_YOU: (
		"Thank you for this season at {{ camp_name }}",
		GREETING
		+ "<p>This season at {{ camp_name }} is over, and we thank God for it. Thank you to each of you who came, who sent"
		+ " someone, who served or who prayed. If you could not come in the end, we missed you.</p>"
		+ "<p>We will tell you when registration opens again. If you don't want that, say so on the"
		+ ' <a href="/camp/family">Family screen</a> of the camp app, or use the link at the end of this email. The link'
		+ " needs no account, and stops our other news too.</p>"
		+ "<p>We hope to see you again.</p>",
		(),
	),
	# The first words of a message to Returning Families. The link opens Register Again (campit/register_again.py), and the
	# usual first step for someone for whom nothing stands ready. A guardian in another home, who did not register the
	# child, can read it too, so it doesn't thank for last season.
	SEASON_INVITATION: (
		"{{ camp_name }} is open again",
		GREETING
		+ "<p>Registration at {{ camp_name }} is open again, and we would love to see you.</p>"
		+ '<p><a href="/camp/register/sessions?again=1">Register again</a></p>'
		+ "<p>You sign in first. If you registered with us before, most of it is filled in already.</p>"
		+ "<p>If you have a question, answer this email.</p>",
		(),
	),
}


def insert_starter_templates() -> None:
	"""Add each template that the site does not have."""
	for name, (subject, message, _extra) in TEMPLATES.items():
		if not frappe.db.exists("Email Template", name):
			values = {"doctype": "Email Template", "name": name, "subject": subject, "response": message}
			frappe.get_doc(values).insert(ignore_permissions=True)


def check_template(doc, method: str | None = None) -> None:
	"""Email Template validate: refuse a mistake in one of Campit's own now, and not when a family registers."""
	if doc.name in TEMPLATES:
		extra = TEMPLATES[doc.name][2]
		check_placeholders(doc.subject, doc.meta.get_translated_label("subject"), extra)
		check_placeholders(doc.response_, doc.meta.get_translated_label("response"), extra)


def get_template(name: str) -> tuple[str, str]:
	"""The subject and the message of one of Campit's own templates, in the words of the camp."""
	if not frappe.db.exists("Email Template", name):
		insert_starter_templates()
	template = frappe.get_doc("Email Template", name)
	return template.subject, template.response_
