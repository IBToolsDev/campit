# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Paying by card: a payment waits until the gateway says that the money came.

What CampIT relies on in the Payments app:

- The address of the checkout holds the amount, the currency and the payment, and the browser sends them back to a
  method that is open to guests. So anyone can charge another amount, or use another gateway of the site.
- After a charge the gateway keeps what it charged as an Integration Request with the status Completed. Only that
  proves a payment, and only for this payment, this amount and this currency.
- Then it calls `on_payment_authorized` of the payment. It has not committed "Completed" yet, it hides each error of
  the call, tells the family that all is well, and commits what was done until then. So `answer_charge` first keeps
  "Completed", and undoes its own work after an error. A job then does it again.
- It opens the page that the callback returns, and not one that the browser asked for.
- A card that is refused leaves only an Integration Request that is not Completed.
"""

from collections.abc import Callable

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_to_date, escape_html, fmt_money, get_datetime, getdate, now_datetime

from campit.accounts import get_address
from campit.cmp_camp.derived import ADULT
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import (
	GAVE_UP,
	HOLD_HOURS,
	HOLD_OVER,
	queue_change,
)
from campit.cmp_camp.household import get_person, role_of
from campit.cmp_camp.seats import (
	CANCELLED,
	CONFIRMED,
	PENDING,
	lock_orders,
	lock_sessions,
	retry_when_busy,
)
from campit.cmp_money.account import (
	PAID,
	PAID_FIELDS,
	PAYMENT_LINKS,
	RECEIVED,
	get_balance,
	get_due,
	get_lines,
	is_own,
	lock_account,
)
from campit.cmp_money.amounts import round_money
from campit.cmp_money.doctype.cmp_payment.cmp_payment import ONLINE
from campit.cmp_money.notices import notify_finance
from campit.payment_mode import can_pay_online, get_test_gateways, require_paid
from campit.setup.demo import is_demo_site
from campit.web_app import get_camp

# How long a payment waits for its card. A charge that comes later still counts.
DAYS_TO_PAY = 1
# How far back the hourly job looks for charges. Frappe keeps Integration Requests for 30 days.
DAYS_TO_LOOK_BACK = 30


def make_payment(
	account: tuple[str, str],
	amount: float,
	person: str,
	order_key: str | None = None,
	group_reservation: str | None = None,
	is_due_only: bool = False,
) -> str:
	"""A payment of *amount* that waits for the card of *person*, or the one that waits for the same thing already.

	*account* is (doctype, name). With *is_due_only* the family chose to pay only what the camp needs now: the
	deposits of an order, or what `get_due` says about an account. Otherwise the payment is for all that is open.
	"""
	lock_account(*account)
	doctype, name = account
	values = {
		PAYMENT_LINKS[doctype]: name,
		"amount": round_money(amount),
		"order_key": order_key,
		"group_reservation": group_reservation,
		"payment_method": ONLINE,
		"status": PENDING,
		"payment_gateway": frappe.get_cached_doc("Cmp Settings").payment_gateway,
	}
	filters = {field: value or ("is", "not set") for field, value in values.items()}
	values["is_due_only"] = filters["is_due_only"] = int(is_due_only)
	if waiting := frappe.db.get_value("Cmp Payment", filters, "name", for_update=True):
		return waiting

	payment = frappe.new_doc("Cmp Payment", person=person)
	payment.save_by_code(**values)
	return payment.name


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def start_checkout(payment: str) -> dict:
	"""{url}: where the browser goes, so that the family can pay the waiting *payment* by card.

	The places that it is for stay held for one more hour. The amount is worked out again, and another one makes a
	new payment. When the card was charged already, the address is that of the page after the checkout.
	"""
	lock_orders()
	require_paid()
	payment = get_own_payment(payment)
	if payment.status in RECEIVED or get_new_charges(payment):
		confirm_payment(payment.name)
		return {"url": get_return_page(payment)}

	if is_demo_site():
		frappe.throw(_("This is a camp to try things out. No card is charged here."))
	if not can_pay_online():
		frappe.throw(_("You can't pay by card right now. Please call the camp."))
	if payment.status == CANCELLED:
		frappe.throw(_("Something has changed. Please load the page again."))
	payment = renew(payment)
	# The gateway can take long to answer, and nobody else may wait for that.
	frappe.db.commit()  # nosemgrep: frappe-manual-commit (ends the locks before the call to the gateway)
	return {"url": get_checkout_page(payment)}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def cancel_checkout(payment: str) -> None:
	"""The family does not pay *payment* now: give the places of its order back at once. A second call changes nothing.

	A place that came later, with days to pay for it, stays.
	"""
	lock_orders()
	require_paid()
	payment = get_own_payment(payment)
	if get_new_charges(payment):
		confirm_payment(payment.name)
		return
	if payment.status != PENDING:
		return

	payment.save_by_code(status=CANCELLED)
	if payment.order_key:
		last = add_to_date(now_datetime(), hours=HOLD_HOURS)
		held = [row for row in get_places(payment, PENDING) if get_datetime(row.hold_expires_on) <= last]
		lock_sessions(row.event for row in held)
		for row in held:
			frappe.get_doc("Cmp Registration", row.name, for_update=True).release(GAVE_UP, None)


def get_own_payment(name: str) -> Document:
	"""The payment *name*, for whoever ordered, an Adult of its household, or the leader of its group.

	All others read that it does not exist, because names of payments can be guessed.
	"""
	person = get_person(frappe.session.user)
	payment = frappe.db.exists("Cmp Payment", name) and frappe.get_doc("Cmp Payment", name, for_update=True)
	if not (person and payment and may_pay(person, payment)):
		frappe.throw(_("There is no such payment."), frappe.PermissionError)
	return payment


def may_pay(person: str, payment: Document) -> bool:
	if person == payment.person:
		return True
	if payment.household:
		household = frappe.db.get_value("Cmp Person", person, "family")
		return household == payment.household and role_of(person) == ADULT
	group = payment.group_reservation
	return bool(group) and person == frappe.db.get_value("Cmp Group Reservation", group, "leader")


def renew(payment: Document) -> Document:
	"""*payment*, or a new one when its amount or its gateway is another one now. Its places stay held for an hour."""
	places = get_places(payment, PENDING)
	lock_sessions(row.event for row in places)
	now = now_datetime()
	for row in places:
		if get_datetime(row.hold_expires_on) < now:
			frappe.get_doc("Cmp Registration", row.name, for_update=True).release_expired_hold()

	amount = get_open_amount(payment)
	if amount <= 0:
		frappe.throw(
			_("The time to pay ran out, so the camp no longer holds this place. Please register again.")
			if places
			else _("There is nothing to pay any more. Please load the page again.")
		)
	hold = add_to_date(now, hours=HOLD_HOURS)
	ending = [row.name for row in places if now <= get_datetime(row.hold_expires_on) < hold]
	if ending:
		filters = {"name": ("in", ending)}
		frappe.db.set_value("Cmp Registration", filters, "hold_expires_on", hold, update_modified=False)

	gateway = frappe.get_cached_doc("Cmp Settings").payment_gateway
	if (amount, gateway) == (round_money(payment.amount), payment.payment_gateway):
		return payment
	payment.save_by_code(status=CANCELLED)
	name = make_payment(
		payment.account,
		amount,
		payment.person,
		order_key=payment.order_key,
		group_reservation=payment.group_reservation,
		is_due_only=bool(payment.is_due_only),
	)
	return frappe.get_doc("Cmp Payment", name)


def get_open_amount(payment: Document) -> float:
	"""What is still to pay of what *payment* is for: its order, its group, or the whole account."""
	doctype, name = payment.account
	if not (payment.order_key or payment.group_reservation):
		due = get_due(doctype, name, for_update=True)
		return due.amount if payment.is_due_only else due.balance
	part = "first_part" if payment.is_due_only else "share"
	lines = [line for line in get_lines(doctype, name, for_update=True) if is_own(payment, line)]
	return round_money(sum(max(line[part] - line[PAID_FIELDS[doctype]], 0) for line in lines))


def get_places(payment: Document, *statuses: str) -> list[frappe._dict]:
	"""The registrations with one of *statuses* that *payment* can confirm: those of its order, or of the household.

	A Pending one is only here when it waits for a payment, also when the time for that is over.
	"""
	if not payment.household:
		# An organization pays for places that are Confirmed.
		return []
	filters = {"household": payment.household, "status": ("in", statuses)}
	if payment.order_key:
		filters["order_key"] = payment.order_key
	fields = ["name", "event", "attendee", "status", "hold_expires_on", "cancel_reason", "cancelled_on"]
	rows = frappe.db.get_values(
		"Cmp Registration", filters, fields, order_by="name asc", for_update=True, as_dict=True
	)
	return [row for row in rows if row.status != PENDING or row.hold_expires_on]


def get_checkout_page(payment: Document) -> str:
	"""The address where the gateway asks for the card. It names no child, because the gateway keeps it."""
	from payments.utils import get_payment_gateway_controller

	controller = get_payment_gateway_controller(payment.payment_gateway)
	controller.validate_transaction_currency(payment.currency)
	if hasattr(controller, "validate_minimum_transaction_amount"):
		controller.validate_minimum_transaction_amount(payment.currency, payment.amount)
	camp = get_camp()["name"]
	try:
		return controller.get_payment_url(
			amount=payment.amount,
			currency=payment.currency,
			title=camp,
			# Camp Finance finds the charge at the gateway by the name of the payment.
			description=_("{0}, payment {1}").format(camp, payment.name),
			reference_doctype=payment.doctype,
			reference_docname=payment.name,
			order_id=payment.name,
			payer_name=payment.payer_name,
			payer_email=get_address(frappe.session.user),
			payment_gateway=payment.payment_gateway,
			redirect_to=get_return_page(payment),
		)
	except Exception:
		frappe.clear_messages()
		frappe.log_error("CampIT checkout did not open", defer_insert=True)
		frappe.throw(
			_(
				"The page for your card did not open, and nothing was charged. Please try again, or call the camp."
			)
		)


def get_return_page(payment: Document) -> str:
	"""The page of the web app after the checkout. Only a path, so that it never leads to another site."""
	if payment.order_key:
		return f"/camp/register/done?order={payment.order_key}"
	return f"/camp/group/{payment.group_reservation}" if payment.group_reservation else "/camp/account"


def get_payment_state(order_key: str, is_over: bool) -> dict:
	"""{payment_state, payment_amount} of the order *order_key*. *is_over*: each registration of it is cancelled.

	- On Its Way: the card was charged, and CampIT books it soon.
	- Waiting: nothing was charged. The family pays with `start_checkout`, or gives up with `cancel_checkout`.
	- Paid.
	- Over: nobody paid in time, or the family gave up.
	- None: there is nothing to pay by card.
	"""
	fields = ["name", "status", "amount", "integration_request", "problem"]
	filters = {"order_key": order_key, "payment_method": ONLINE}
	payments = frappe.get_all("Cmp Payment", filters=filters, fields=fields, order_by="creation desc")
	charged = [payment for payment in payments if get_new_charges(payment)]
	waiting = [payment for payment in payments if payment.status == PENDING and not is_over]
	paid = [payment for payment in payments if payment.status in RECEIVED]
	for state, found in (("On Its Way", charged), ("Waiting", waiting), ("Paid", paid), ("Over", payments)):
		if found:
			return {"payment_state": state, "payment_amount": found[0].amount}
	return {"payment_state": None, "payment_amount": 0}


def answer_charge(payment: Document) -> str:
	"""The callback of the gateway: confirm *payment*, and return the page that the family sees next."""
	# Keeps "Completed" for the jobs, and lets the reads below see what others stored until now.
	frappe.db.commit()  # nosemgrep: frappe-manual-commit (Payments did not store the charge yet)
	try:
		confirm_payment(payment.name)
	except Exception:
		frappe.db.rollback()
		frappe.clear_messages()
		frappe.log_error(
			"CampIT payment was not confirmed", reference_doctype=payment.doctype, reference_name=payment.name
		)
		# Soon, because the hourly job can come when the place is gone.
		frappe.enqueue("campit.checkout.confirm_payment", payment=payment.name)
	return get_return_page(payment)


def confirm_payment(payment: str) -> None:
	"""Book what the gateway charged for *payment*, in every payment mode. A second call changes nothing.

	The callback and the jobs come here. It believes only the gateway, so it needs no other check.
	"""
	lock_orders()
	payment = frappe.get_doc("Cmp Payment", payment, for_update=True)
	for charge in get_new_charges(payment):
		if not is_right(charge, payment):
			sentence = _(
				"A card paid {0} {1} for this, and not {2} {3}. Check it where your camp takes cards."
			)
			sentence = sentence.format(
				fmt_money(charge.data.get("amount")),
				charge.data.get("currency"),
				fmt_money(payment.amount),
				payment.currency,
			)
			report_problem(payment, sentence, charge)
		elif payment.status in RECEIVED:
			sentence = _(
				"A card paid this a second time. Pay the second charge back where your camp takes cards."
			)
			report_problem(payment, sentence, charge)
		else:
			book(payment, charge)


def get_new_charges(payment: Document | frappe._dict) -> list[frappe._dict]:
	"""What the gateway charged for *payment* and nobody has booked or reported yet."""
	charges = frappe.get_all(
		"Integration Request",
		filters={
			"reference_doctype": "Cmp Payment",
			"reference_docname": payment.name,
			"status": "Completed",
		},
		fields=["name", "creation", "integration_request_service as service", "data"],
		order_by="creation, name",
	)
	for charge in charges:
		charge.data = frappe.parse_json(charge.data or "{}")
	return [charge for charge in charges if is_new(charge.name, payment)]


def is_on_its_way(**filters: str) -> bool:
	"""True while the gateway has taken the money of a payment that *filters* find, and the camp has not counted it.

	That can be a payment that the family gave up.
	"""
	fields = ["name", "integration_request", "problem"]
	filters = {"status": ("in", (PENDING, CANCELLED)), **filters}
	payments = frappe.get_all("Cmp Payment", filters=filters, fields=fields)
	return any(get_new_charges(payment) for payment in payments)


def is_new(charge: str, payment: Document | frappe._dict) -> bool:
	return charge != payment.integration_request and charge not in (payment.problem or "")


def is_right(charge: frappe._dict, payment: Document) -> bool:
	"""True when the gateway of *payment* charged its amount in its currency."""
	return (
		bool(charge.service)
		and payment.payment_gateway.lower().startswith(charge.service.lower())
		and str(charge.data.get("currency")).upper() == payment.currency
		and round_money(charge.data.get("amount")) == round_money(payment.amount)
	)


def report_problem(payment: Document, sentence: str, charge: frappe._dict | None = None) -> None:
	"""Write on *payment* what Camp Finance has to do by hand, and tell them once.

	The name of *charge* stays there too, by which `is_new` knows that they heard of it.
	"""
	if charge:
		sentence = f"{sentence} ({charge.name})"
	payment.save_by_code(problem=f"{payment.problem}\n{sentence}" if payment.problem else sentence)
	notify_finance(payment.doctype, payment.name, escape_html(f"{payment.title}: {sentence}"))


def book(payment: Document, charge: frappe._dict) -> None:
	"""The money is there: mark *payment* as Paid, and confirm the places that it pays for."""
	taken_back, gone = take_places_back(payment)
	payment.save_by_code(status=PAID, integration_request=charge.name, received_on=getdate(charge.creation))
	close_others(payment)
	for registration in taken_back:
		is_confirmed = frappe.db.get_value(registration.doctype, registration.name, "status") == CONFIRMED
		# The family heard from `account.allocate` of each place that it confirmed.
		if not (registration.status == PENDING and is_confirmed):
			queue_change(registration.name, "Reinstated")
	for registration in gone:
		queue_change(registration.name, "Paid Too Late")

	if gone:
		titles = "; ".join(registration.title for registration in gone)
		sentence = _("There was no place any more for {0}. Pay the money back, or find another camp week.")
		report_problem(payment, sentence.format(titles))
	elif credit := get_balance(*payment.account, for_update=True).credit:
		sentence = _("{0} of this is more than there was to pay. Pay it back, or keep it for the next time.")
		report_problem(payment, sentence.format(fmt_money(credit, currency=payment.currency)))
	if others := [name for name in get_test_gateways() if name != payment.payment_gateway]:
		sentence = _("A test card may have paid this, because {0} is still on this site. Delete it.")
		report_problem(payment, sentence.format(", ".join(others)))


def take_places_back(payment: Document) -> tuple[list[Document], list[Document]]:
	"""Hold the places again whose time ended while *payment* was on its way: (those held, those that are gone)."""
	lost = [row for row in get_places(payment, PENDING, CANCELLED) if is_lost(row, payment)]
	sessions = lock_sessions(row.event for row in lost)
	taken_back, gone = [], []
	for row in lost:
		registration = frappe.get_doc("Cmp Registration", row.name, for_update=True)
		session = sessions[row.event]
		has_begun = getdate(session.start_date) < getdate()
		standing = None if has_begun else registration.find_place(session, registration.get_taken(session))
		if standing:
			registration.save_by_code(**standing, cancel_reason=None, cancelled_on=None)
			taken_back.append(registration)
			continue
		if registration.status == PENDING:
			registration.release(HOLD_OVER, None)
		gone.append(registration)
	return taken_back, gone


def is_lost(row: frappe._dict, payment: Document) -> bool:
	"""True when the time to pay for *row* ended after *payment* was made. What anyone cancelled stays cancelled."""
	if row.status == PENDING:
		return get_datetime(row.hold_expires_on) < now_datetime()
	if row.cancel_reason not in (HOLD_OVER, GAVE_UP) or row.cancelled_on < payment.creation:
		return False
	# The family can have registered again meanwhile. Then the money goes there.
	again = {"attendee": row.attendee, "event": row.event, "status": ("!=", CANCELLED)}
	return not frappe.db.get_value("Cmp Registration", again, "name", for_update=True)


def close_others(payment: Document) -> None:
	"""Cancel the other payments that wait for the same thing, so that nobody pays for it a second time."""
	doctype, name = payment.account
	filters = {
		"name": ("!=", payment.name),
		PAYMENT_LINKS[doctype]: name,
		"order_key": payment.order_key or ("is", "not set"),
		"group_reservation": payment.group_reservation or ("is", "not set"),
		"payment_method": ONLINE,
		"status": PENDING,
	}
	for other in frappe.db.get_values("Cmp Payment", filters, "name", for_update=True, pluck=True):
		frappe.get_doc("Cmp Payment", other, for_update=True).save_by_code(status=CANCELLED)


def reconcile_payments() -> None:
	"""Every hour: book the charges whose callback did not end well, and cancel the payments that nobody made."""
	run_each(confirm_payment, get_unconfirmed())
	filters = {
		"payment_method": ONLINE,
		"status": PENDING,
		"creation": ("<", add_days(now_datetime(), -DAYS_TO_PAY)),
	}
	run_each(close_payment, frappe.get_all("Cmp Payment", filters=filters, order_by="name", pluck="name"))


def get_unconfirmed() -> list[str]:
	"""The payments, also Paid and Cancelled ones, with a charge that nobody has booked or reported yet."""
	Request = frappe.qb.DocType("Integration Request")
	Payment = frappe.qb.DocType("Cmp Payment")
	rows = (
		frappe.qb.from_(Request)
		.join(Payment)
		.on(Payment.name == Request.reference_docname)
		.select(Payment.name, Payment.integration_request, Payment.problem, Request.name.as_("charge"))
		.where(
			(Request.reference_doctype == "Cmp Payment")
			& (Request.status == "Completed")
			& (Request.creation > add_days(now_datetime(), -DAYS_TO_LOOK_BACK))
		)
	).run(as_dict=True)
	return sorted({row.name for row in rows if is_new(row.charge, row)})


def run_each(function: Callable, names: list[str]) -> None:
	"""Run *function* for each of *names* in a transaction of its own, so that an error stops only that one."""
	for name in names:
		try:
			# The reads before now end here. The next ones would answer from the same moment.
			frappe.db.commit()
			function(name)
			frappe.db.commit()
		except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):
			# The next run does it.
			frappe.db.rollback()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(f"CampIT payment {name}")


def close_payment(name: str) -> None:
	lock_orders()
	payment = frappe.get_doc("Cmp Payment", name, for_update=True)
	if payment.status == PENDING and not get_new_charges(payment):
		payment.save_by_code(status=CANCELLED)
