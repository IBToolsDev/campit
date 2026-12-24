# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Emails about money: receipts, answers about help with the cost, and reminders.

They go to who sees the account of a household, or to who paid or asked, and their amounts stay out of the copy
that the camp keeps (`sending.hide_amounts`). A reminder is one Cmp Message for each household and day of its plan.
"""

from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_months, cint, comma_and, formatdate, getdate
from markupsafe import Markup

from campit.cmp_camp import delivery, email_templates
from campit.cmp_camp.audiences import BALANCE_KEY, LEAST_OWED, UNPAID, was_asked_for_forms_today
from campit.cmp_camp.consent import is_globally_unsubscribed
from campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose import CAMP_UPDATES
from campit.cmp_camp.household import get_account_readers
from campit.cmp_camp.placeholders import get_person_values, get_values, render
from campit.cmp_camp.recipients import Recipient, get_readers, leave_out_shared
from campit.cmp_camp.seats import CANCELLED, CONFIRMED
from campit.cmp_camp.sending import (
	get_copies,
	get_how_to_pay,
	get_registrations,
	get_subject,
	queue_email,
	render_registrations,
	send_email,
	show_amount,
)
from campit.cmp_money.account import (
	HOUSEHOLD,
	MONTHLY,
	PAID,
	get_balance,
	get_balances,
	get_due,
	get_lines,
	get_payments,
	share_out,
)
from campit.cmp_money.amounts import round_money
from campit.cmp_money.statements import split_payments
from campit.payment_mode import is_paid

# How many days before the day of a monthly part its reminder goes.
REMIND_DAYS = 5
# How many days before the camp week the last reminder goes.
LAST_DAYS = 3


def send_receipt(payment: str) -> None:
	"""Thank the payer of *payment*, and say what the money was for. A payer without an address gets none.

	Only who sees the account reads what is still to pay, and not a grandparent who paid a part of it.
	"""
	payment = frappe.get_doc("Cmp Payment", payment)
	if payment.status != PAID or not payment.email or is_globally_unsubscribed(payment.email):
		return

	values = get_values({"first_name": payment.payer_name, "full_name": payment.payer_name})
	if payment.person:
		values = get_person_values([payment.person])[payment.person]
	sees_account = bool(payment.organization) or payment.person in get_account_readers(payment.household)
	balance = get_balance(*payment.account).balance if sees_account else 0
	values.update(
		payment_date=formatdate(payment.received_on),
		amount=show_amount(payment.amount),
		payment_method=_(payment.payment_method),
		payment_for=list_what_it_paid(payment, sees_account),
		still_to_pay=Markup(_("Still to pay: {0}")).format(show_amount(balance)) if balance else "",
	)
	subject, message = email_templates.get_template(email_templates.RECEIPT)
	subject, message = render(subject, values), render(message, values, is_html=True)
	about = ("Cmp Payment", payment.name)
	if payment.person:
		recipient = Recipient(payment.person, payment.email)
		send_email(recipient, subject, message, [about], template=email_templates.RECEIPT)
	else:
		queue_email(payment.email, subject, message, about)


def list_what_it_paid(payment: Document, sees_account: bool) -> Markup:
	"""The registrations that *payment* covers as the account stands now, and what of it is credit.

	Who does not see the account reads only of the campers whose emails they get, and of the rest whose account it
	is on. So does whoever shares their address with someone whom a pickup restriction keeps from a camper.
	"""
	lines = get_lines(*payment.account)
	readers = get_readers(get_subject(line) for line in lines)
	payer = {payment.person: frappe._dict(primary_email=payment.email)}
	reached = leave_out_shared({subject: list(payer) for subject in readers}, payer, "primary_email")
	titles = {
		line.name: line.title
		for line in lines
		if reached[get_subject(line)] and (sees_account or payment.person in readers[get_subject(line)])
	}
	for row, parts in split_payments(get_payments(*payment.account), lines):
		if row.name != payment.name:
			continue
		amounts = [(titles[name], part) for name, part in parts.items() if name in titles]
		others = round_money(sum(part for name, part in parts.items() if name not in titles))
		credit = round_money(row.money - sum(parts.values()))
		if not sees_account:
			others, credit = round_money(others + credit), 0
		rest = ((payment.account_title, others), (_("Credit"), credit))
		amounts += [(title, part) for title, part in rest if part]
		items = [Markup("<li>{}: {}</li>").format(title, show_amount(part)) for title, part in amounts]
		return Markup("<ul>{}</ul>").format(Markup("").join(items))
	return Markup("")


def send_aid_answer(registration: str) -> None:
	"""Tell the family with how much of the cost of the order of *registration* the camp helps."""
	order_key = frappe.db.get_value("Cmp Registration", registration, "order_key")
	rows = get_registrations(**({"order_key": order_key} if order_key else {"name": registration}))
	rows = [row for row in rows if row.status != CANCELLED]
	copies = get_copies(rows, {row.name: get_money_readers(row) for row in rows})
	filters = {"name": ("in", [row.name for row in rows])}
	aid = dict(
		frappe.get_all("Cmp Registration", filters=filters, fields=["name", "aid_amount"], as_list=True)
	)
	subject, message = email_templates.get_template(email_templates.AID)
	names = get_person_values([recipient.person for recipient in copies])
	for recipient, about in copies.items():
		values = {
			**names[recipient.person],
			"campers": comma_and(list(dict.fromkeys(row.attendee_name for row in about)), add_quotes=False),
			"camp_weeks": comma_and(list(dict.fromkeys(row.week.title for row in about)), add_quotes=False),
			"answer": get_aid_sentence(sum(aid[row.name] for row in about)),
			"registrations": Markup(render_registrations(about, recipient.person)),
		}
		send_email(
			recipient,
			render(subject, values),
			render(message, values, is_html=True),
			[("Cmp Registration", row.name) for row in about],
			template=email_templates.AID,
		)


def get_money_readers(row: frappe._dict) -> list[str]:
	"""Who hears what the registration *row* costs: its readers and whoever registered them, if they see the account
	that pays it. An Other Adult or a grown child who registered themselves hears it too.
	"""
	[readers] = get_readers([get_subject(row)]).values()
	see_account = get_account_readers(row.household) if row.household else []
	return [
		person
		for person in dict.fromkeys([*readers, row.person])
		if person in see_account or (person == row.person and person in readers)
	]


def get_aid_sentence(aid: float) -> str | Markup:
	if not aid:
		return _("We are sorry: the camp can't help with the cost this time.")
	return Markup(_("The camp helps with {0}.")).format(show_amount(aid))


def send_balance_reminders() -> None:
	"""Daily: remind each household whose next day to pay has come. A second run sends nothing."""
	if not is_paid() or delivery.get_sending_problem(delivery.EMAIL_CHANNEL):
		return
	# Nobody asks a family for money while it waits to hear whether the camp helps.
	asked = {"aid_requested": 1, "aid_answered_on": ("is", "not set"), "status": ("!=", CANCELLED)}
	waiting = set(frappe.get_all("Cmp Registration", filters=asked, pluck="household"))
	for household, balance in get_balances(HOUSEHOLD).items():
		if household not in waiting and balance.balance >= LEAST_OWED:
			remind(household)


def remind(household: str) -> None:
	lines = get_lines(HOUSEHOLD, household)
	covered = share_out(get_payments(HOUSEHOLD, household), lines)
	today = getdate()
	starts = [
		getdate(line.week.start_date)
		for line in lines
		if line.status == CONFIRMED
		and covered[line.name] < line.share
		and getdate(line.week.start_date) > today
	]
	if not starts:
		return

	plan = frappe.db.get_value(HOUSEHOLD, household, "payment_plan")
	day = get_reminder_day(plan, min(starts), today)
	due = get_due(HOUSEHOLD, household)
	if not day or due.amount < LEAST_OWED:
		return
	# A family gets one reminder a day, so this one waits for tomorrow, unless it is then too late for it.
	tomorrow = getdate(add_days(today, 1))
	can_wait = tomorrow < min(starts) and get_reminder_day(plan, min(starts), tomorrow) == day
	if can_wait and was_asked_for_forms_today(household):
		return

	phone = frappe.get_cached_doc("Cmp Settings").phone
	# The names stay as placeholders, which the message fills in for each reader.
	values = {key: Markup(f"{{{{ {key} }}}}") for key in ("first_name", "last_name", "full_name")}
	values.update(
		camp_name=get_values({})["camp_name"],
		amount=show_amount(due.amount),
		due_on=formatdate(due.due_on),
		still_to_pay=show_amount(due.balance),
		how_to_pay=get_how_to_pay(),
		or_call=" " + _("or call {0}").format(phone) if phone else "",
	)
	subject, message = email_templates.get_template(email_templates.BALANCE_DUE)
	delivery.send_once(
		f"{BALANCE_KEY}{household}-{day}",
		channel=delivery.EMAIL_CHANNEL,
		purpose=CAMP_UPDATES,
		send_to=UNPAID,
		household=household,
		subject=render(subject, values),
		message=render(message, values, is_html=True),
	)


def get_reminder_day(plan: str | None, start: date, today: date) -> date | None:
	"""The day of the plan that a reminder is for when it goes *today*, or None. *start* is the first day of the
	first camp week that is not paid.

	Pay in Full: the last day to pay, `balance_due_days_before` the start, and once more shortly before the
	start. Monthly: also some days before each monthly part.
	"""
	days = cint(frappe.get_cached_doc("Cmp Settings").balance_due_days_before)
	last_day = getdate(add_days(start, -days))
	shortly = max(getdate(add_days(start, -LAST_DAYS)), last_day)
	if today >= shortly:
		return shortly
	if today >= last_day:
		return last_day
	if plan != MONTHLY:
		return None
	# The parts are due on the same day of each month as the last one (`account.get_month`).
	for months in range(12):
		due = getdate(add_months(last_day, -months))
		if getdate(add_days(due, -REMIND_DAYS)) <= today <= due:
			return due
	return None
