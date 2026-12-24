# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Money that a household or an organization paid: cash and checks that the office records, and cards.

A payment is never changed into another one. The amount and the account stay as they were stored, a mistake is
put right with a refund and a new payment, and so the books keep both.
"""

import frappe
from frappe import _
from frappe.model import display_fieldtypes
from frappe.utils import flt, fmt_money, getdate, now_datetime, nowdate

from campit.cmp_camp.seats import SharedDocument, lock_orders, retry_when_busy
from campit.cmp_money.account import (
	HOUSEHOLD,
	ORGANIZATION,
	PAID,
	PAYMENT_LINKS,
	RECEIVED,
	REFUNDED,
	allocate,
)
from campit.cmp_money.amounts import round_money
from campit.payment_mode import require_paid
from campit.sealed import sealed_request

ONLINE = "Online"
# What a save from the form changes on a stored payment, and on one by card.
OPEN_FIELDS = ("payment_method", "transaction_reference", "received_on", "notes")
OPEN_CARD_FIELDS = ("notes",)


class CmpPayment(SharedDocument):
	def onload(self):
		# Imported late, here and below, because it imports orders, which imports this module.
		from campit.cmp_money import office_actions

		office_actions.add_payment_onload(self)

	def before_insert(self):
		lock_orders()

	def take_locks(self):
		lock_orders()

	def validate(self):
		if not self.flags.set_by_code:
			require_paid()
			self.check_form()
		self.refuse_impossible_values()
		if self.is_new():
			self.set_payer()
			self.currency = self.currency or frappe.db.get_default("currency")
		if self.status in RECEIVED:
			self.status = PAID if self.refund_amount < self.amount else REFUNDED
			self.received_on = self.received_on or nowdate()
			self.counted_at = self.counted_at or now_datetime()
		else:
			self.received_on = self.counted_at = None
		self.title = get_title(self.account_title, self.amount)

	def on_update(self):
		before = self.get_doc_before_save()
		had_money = bool(before) and before.status in RECEIVED
		if had_money or self.status in RECEIVED:
			allocate(*self.account)
		if self.status == PAID and not had_money and not frappe.flags.campit_sample:
			frappe.enqueue(
				"campit.cmp_money.reminders.send_receipt", payment=self.name, enqueue_after_commit=True
			)

	def on_trash(self):
		lock_orders()

	def after_delete(self):
		if self.status in RECEIVED:
			allocate(*self.account)

	@property
	def account(self) -> tuple[str, str]:
		"""Whose money this is, as (doctype, name)."""
		return (HOUSEHOLD, self.household) if self.household else (ORGANIZATION, self.organization)

	@property
	def account_title(self) -> str:
		doctype, name = self.account
		return frappe.db.get_value(doctype, name, frappe.get_meta(doctype).title_field)

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def record_refund(self, amount: float, reason: str, refunded_on: str | None = None) -> None:
		"""Record that money went back to who paid it. Camp Finance."""
		frappe.only_for("Camp Finance")
		from campit.cmp_money import office_actions

		office_actions.record_refund(self, amount, reason, refunded_on)

	def check_form(self):
		"""Take from the form only what someone may type: on a new payment, and later on a stored one."""
		before = self.get_doc_before_save()
		is_by_card = bool(before) and before.payment_method == ONLINE
		if before:
			open_fields = OPEN_CARD_FIELDS if is_by_card else OPEN_FIELDS
			closed = [field for field in self.meta.fields if field.fieldname not in open_fields]
		else:
			closed = self.meta.get("fields", {"read_only": 1})
		for field in closed:
			if field.fieldtype not in display_fieldtypes:
				self.set(field.fieldname, before.get(field.fieldname) if before else None)

		if self.payment_method == ONLINE and not is_by_card:
			frappe.throw(_("Families pay by card in the camp app. Choose how this money came."))
		if not before:
			# The office has the money already.
			self.status, self.received_by = PAID, frappe.session.user

	def refuse_impossible_values(self):
		if bool(self.household) == bool(self.organization):
			frappe.throw(_("Choose who paid: a household or an organization."))
		self.amount = round_money(self.amount)
		self.refund_amount = round_money(sum(flt(row.amount) for row in self.refunds))
		if self.amount <= 0:
			frappe.throw(_("Enter an amount above 0."))
		if self.refund_amount > self.amount:
			frappe.throw(
				_("A refund can't be more than the payment, which was {0}.").format(
					self.get_formatted("amount")
				)
			)
		if self.received_on and getdate(self.received_on) > getdate():
			frappe.throw(_("Received On can't be after today."))
		if self.group_reservation and self.organization != frappe.db.get_value(
			"Cmp Group Reservation", self.group_reservation, "organization"
		):
			frappe.throw(_("This group belongs to another organization."))

	def set_payer(self):
		"""Name the primary contact when nobody is named, and keep the name and the address of today.

		The office types only a name when someone paid who is not in Campit, such as a grandparent.
		"""
		if not self.payer_name:
			self.person = self.person or frappe.db.get_value(*self.account, "primary_contact")
		if self.person:
			fields = ["full_name", "primary_email"]
			name, email = frappe.db.get_value("Cmp Person", self.person, fields)
			self.payer_name, self.email = self.payer_name or name, self.email or email
		self.payer_name = self.payer_name or self.account_title

	def on_payment_authorized(self, status: str | None = None) -> str:
		"""What Payments calls after a charge. Returns the page that the family sees next."""
		from campit.checkout import answer_charge

		return answer_charge(self)

	def save_by_code(self, **values):
		"""Save *values*, which no form may change. The caller has checked the right to do this."""
		self.update(values)
		self.flags.set_by_code = True
		try:
			self.save(ignore_permissions=True)
		finally:
			self.flags.set_by_code = False


def get_title(account_title: str, amount: float) -> str:
	"""Such as "Hale, 150.00"."""
	return f"{account_title}, {fmt_money(amount)}"


def refresh_titles(doctype: str, name: str) -> None:
	"""After a new name of a household or an organization: the titles of its payments."""
	account_title = frappe.db.get_value(doctype, name, frappe.get_meta(doctype).title_field)
	filters = {PAYMENT_LINKS[doctype]: name}
	for payment in frappe.get_all("Cmp Payment", filters=filters, fields=["name", "amount"]):
		title = get_title(account_title, payment.amount)
		frappe.db.set_value("Cmp Payment", payment.name, "title", title, update_modified=False)
