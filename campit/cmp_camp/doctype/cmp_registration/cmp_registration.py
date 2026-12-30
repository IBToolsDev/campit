# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""One camper or staff member in one camp week, and what moves them from one status to the next.

Pending waits for the office, or with `hold_expires_on` for a payment. Waitlisted waits for a free place. A
registration that the camp declines is Cancelled too, with DECLINED as its reason.

Who waits for the office: everyone where the camp week asks for it, and a camper of unknown gender where the camp
week counts girls and boys. What the office enters itself is approved, and a reason for an exception lets someone
in past the capacity, the dates of registration and the ages.

Who waits for a payment: whoever registers in the web app, when families pay by card and something is due today.
The allocation of the payment (`account.allocate`) then confirms them.

Only campit/cmp_camp/staff.py makes a registration with `is_staff`. It is Confirmed at once and never waits, it costs
nothing and is on no account, and nobody goes from a camper to the staff or back: that takes a new registration, with
its own questions and readers.
"""

from collections import Counter
from datetime import datetime

import frappe
from frappe import N_, _
from frappe.model.document import Document
from frappe.utils import add_to_date, cint, cstr, escape_html, flt, get_datetime, now_datetime

from campit.cmp_camp.eligibility import (
	get_camper,
	get_double_booking,
	get_gender_misfit,
	get_misfit,
	get_offered,
	get_staff_refusal,
	is_open_for_sign_up,
)
from campit.cmp_camp.history import PrivateHistory
from campit.cmp_camp.household import speaks_for_themselves
from campit.cmp_camp.on_site import refuse_while_on_site
from campit.cmp_camp.pickup import report_meetings
from campit.cmp_camp.questions import attach_files, check_answers
from campit.cmp_camp.readiness import CHECK, get_items, get_summary, is_to_fill_in
from campit.cmp_camp.recipients import get_email_problems, get_subject, replace_restricted
from campit.cmp_camp.seats import (
	CANCELLED,
	CONFIRMED,
	GENDERS,
	HELD,
	ITEM,
	PENDING,
	PLACES,
	WAITLISTED,
	SharedDocument,
	counts_genders,
	get_claims,
	get_item_refusal,
	get_taken,
	is_full,
	is_staff_selection,
	lock_orders,
	lock_session,
	lock_sessions,
	promote_waitlist,
	retry_when_busy,
)
from campit.cmp_camp.sending import send_again
from campit.cmp_money.account import HOUSEHOLD, is_held, settle
from campit.cmp_money.amounts import (
	PRICED_FIELDS,
	clear_amounts,
	get_cancellation_fee,
	get_code_refusal,
	get_deposit,
	get_earlier,
	set_amounts,
	set_due,
)
from campit.cmp_money.notices import notify_finance
from campit.payment_mode import can_pay_online, is_paid
from campit.sealed import sealed_request

CAMP_APP, DESK = "Camp App", "Office"
DECLINED = N_("Declined by the camp")
HOLD_OVER = N_("The time to pay ran out")
GAVE_UP = N_("The family stopped before paying")
PASS_KEY_LENGTH = 20
# How long a place waits for the payment of a family that is registering, and of one that nobody asked just now.
HOLD_HOURS = 1
LATER_HOLD_DAYS = 2
# Only code sets these. A save from the form puts the stored value back.
PROTECTED_FIELDS = (
	"is_staff",
	"status",
	"hold_expires_on",
	"owed_since",
	"approved_by",
	"cancel_reason",
	"cancelled_on",
	"overridden_by",
	"source",
	"order_key",
	"pass_key",
	"cabin",
	"forms_status",
	"missing_items",
	"swim_level",
	"swim_tested_on",
	"price",
	"discount",
	"adjustment",
	"adjustment_reason",
	"cancellation_fee",
	"amount_due",
	"amount_paid",
	"payment_status",
	"sponsor",
	"sponsor_amount",
	"sponsor_limit",
	"sponsor_paid",
	"aid_requested",
	"aid_amount_requested",
	"aid_reason",
	"aid_amount",
	"aid_answered_on",
)
# These too, once the registration is stored.
FIXED_FIELDS = ("event", "attendee")
# What `account.settle` changes while a registration is saved.
SETTLED_FIELDS = (
	"amount_paid",
	"sponsor_paid",
	"payment_status",
	"status",
	"hold_expires_on",
	"modified",
	"modified_by",
)


class CmpRegistration(PrivateHistory, SharedDocument):
	def onload(self):
		# Imported late, here and below, because it imports orders, which imports this module.
		from campit.cmp_money import office_actions

		office_actions.add_registration_onload(self)
		# Its own `has_permission` would tell everyone who only reads it that they have no access.
		if frappe.has_permission(self.doctype, "write", doc=self):
			self.add_office_onload()

	def add_office_onload(self):
		# Someone whom a pickup restriction keeps away gets no email and leaves the list, so it can tell of one.
		self.set_onload("email_problems", get_email_problems([get_subject(self)]))
		items = get_items(self.name)
		can_read_checks = frappe.has_permission("Cmp Background Check", "read")
		self.set_onload("items", [item for item in items if can_read_checks or item["kind"] != CHECK])
		is_open = any(is_to_fill_in(item) and item["kind"] != CHECK for item in items)
		user = frappe.db.get_value("Cmp Person", self.attendee, "user")
		self.set_onload("needs_account", is_open and not user and speaks_for_themselves(self.attendee))

	def before_insert(self):
		# Before Frappe locks its counter of registration numbers, because an order locks in this sequence.
		lock_orders()

	def take_locks(self):
		if is_paid():
			lock_orders()

	def validate(self):
		self.restore_protected_fields()
		has_moved = not self.is_new() and self.has_value_changed("event")
		if has_moved:
			# The group comes to the camp week that this registration left.
			self.group_reservation = None
		if has_moved or self.status in (CANCELLED, WAITLISTED):
			self.cabin = None
		if not self.cabin:
			self.bed_label = None
		self.set_names()
		if self.has_value_changed("override_reason"):
			self.overridden_by = frappe.session.user if self.override_reason else None
		if self.is_new():
			self.register()
		else:
			if self.status != CANCELLED and not self.flags.set_by_code:
				self.check_changes()
			if is_paid():
				self.set_money(frappe.get_cached_doc("Cmp Session", self.event))

	def before_save(self):
		self.update(get_summary(self))

	def after_insert(self):
		if self.answers:
			attach_files(self, frappe.db.get_value("Cmp Session", self.event, "question_set"))

	def on_update(self):
		self.tell_of_meetings()
		if is_paid() and not (self.is_staff or self.flags.is_settled):
			settle(self)
			self.tell_of_money_left_behind()
			self.update(frappe.db.get_value(self.doctype, self.name, SETTLED_FIELDS, as_dict=True))

	def tell_of_meetings(self):
		"""Tell the Camp Managers when someone of the staff now meets a child whom they must not collect."""
		# An order tells about all its registrations at once, when none was refused.
		if self.flags.is_in_order or self.status == CANCELLED:
			return
		before = self.get_doc_before_save()
		# Who goes from Pending or Waitlisted to Confirmed was told about already.
		is_back = before and before.status == CANCELLED
		if is_back or any(self.has_value_changed(field) for field in ("event", "selection")):
			report_meetings(self.attendee, [self.event])

	def tell_of_money_left_behind(self):
		"""Tell Camp Finance when another household owes this now than the one that has paid for it."""
		before = self.get_doc_before_save()
		if not before or before.household == self.household or not flt(before.amount_paid):
			return
		family = frappe.db.get_value(HOUSEHOLD, before.household, "family_name")
		title = _(
			"{0} is in another household now, and {1} paid for them. That money stays on the account of {1}."
		)
		notify_finance(HOUSEHOLD, before.household, escape_html(title.format(self.attendee_name, family)))

	def on_trash(self):
		if is_paid():
			lock_orders()

	def after_delete(self):
		if is_paid():
			settle(self)

	def restore_protected_fields(self):
		if self.flags.set_by_code:
			return
		before = self.get_doc_before_save()
		for fieldname in (*PROTECTED_FIELDS, *(FIXED_FIELDS if before else ())):
			self.set(fieldname, before.get(fieldname) if before else self.meta.get_field(fieldname).default)

	def set_names(self):
		if self.is_staff and speaks_for_themselves(self.attendee):
			self.person = self.attendee
		else:
			# Who must not collect a camper neither reads nor signs for them.
			self.person = replace_restricted(self.person or self.attendee, self.attendee, self.household)
		self.update(get_names(self))

	def register(self):
		"""Check a new registration under the lock of its session, and decide its status."""
		session = lock_session(self.event)
		if not (self.override_reason or self.is_staff or is_open_for_sign_up(session)):
			refuse(_("This camp week is not open for registration."))
		self.check_choices(session)
		taken = self.get_taken(session)
		self.check_place(session, taken)
		if not self.override_reason:
			refuse(get_misfit(get_camper(self.attendee), session, self.selection))
		self.set_answers(session.question_set)

		refuse(get_item_refusal(session, self.item_claims, taken))
		if self.source == DESK and self.needs_approval(session):
			self.approved_by = frappe.session.user
		if is_paid():
			self.set_money(session)
		self.update(self.get_standing(session, taken))
		self.pass_key = frappe.generate_hash(length=PASS_KEY_LENGTH)

	def set_money(self, session: Document):
		"""Work out what this registration costs in *session*, and who pays it."""
		before = self.get_doc_before_save()
		if self.discount_code and self.has_value_changed("discount_code"):
			refuse(get_code_refusal(self.discount_code, [session]))
		if (
			before
			and before.item_claims == self.item_claims
			# A form sends an empty field as "".
			and all(cstr(before.get(field)) == cstr(self.get(field)) for field in PRICED_FIELDS)
		):
			set_due(self, before)
		else:
			set_amounts(self, session, get_earlier(self, session), before)
		if self.amount_due and not self.household:
			refuse(
				_("There is something to pay for {0}, who is in no household. Add them to one first.").format(
					self.attendee_name
				)
			)

	def check_changes(self):
		"""Check another selection or group, or more extras, on the form of a stored registration."""
		before = self.get_doc_before_save()
		has_new_place = any(self.has_value_changed(field) for field in ("selection", "group_reservation"))
		more = {key: count for key, count in self.item_claims.items() if count > before.item_claims[key]}
		if not (has_new_place or more):
			return

		session = lock_session(self.event)
		self.check_choices(session)
		taken = self.get_taken(session)
		refuse(get_item_refusal(session, Counter(more), taken))
		if not has_new_place or self.override_reason:
			return
		refuse(get_misfit(get_camper(self.attendee), session, self.selection))
		if self.status != WAITLISTED and self.has_no_place(session, taken):
			refuse(_("There is no free place for {0}.").format(self.selection or self.attendee_name))

	def check_choices(self, session: Document):
		"""Refuse a selection, an extra or a group that *session* does not have."""
		self.check_selection(session)
		offered = {row.item for row in session.items}
		for row in self.items:
			if row.item not in offered:
				refuse(_("{0} is not an extra of this camp week.").format(row.item))
			if cint(row.my_quantity) < 1:
				refuse(_("Row {0}: the quantity must be 1 or more.").format(row.idx))
		if self.group_reservation and not frappe.db.exists(
			"Cmp Group Reservation", {"name": self.group_reservation, "event": session.name}
		):
			refuse(_("This group comes to another camp week."))

	def check_selection(self, session: Document):
		"""Refuse a selection that *session* does not have, and one for staff on the registration of a camper."""
		is_position = is_staff_selection(session, self.selection)
		if is_position and not self.is_staff and self.source == DESK:
			refuse(
				_("{0} is a position on the staff. Open the camp week and choose Add Staff.").format(
					self.selection
				)
			)
		offered = get_offered(session, self.is_staff)
		if offered and self.selection not in offered:
			refuse(_("Choose one of these for {0}: {1}.").format(self.attendee_name, ", ".join(offered)))
		if not offered and (self.is_staff or is_position):
			refuse(_("This camp week has no place for {0}.").format(self.selection))
		if not offered:
			self.selection = None

	def check_place(self, session: Document, taken: Counter):
		"""Refuse someone who is there already, and on the staff what else the office cannot do."""
		if self.is_staff:
			refuse(
				get_staff_refusal(
					self.attendee, session, self.selection, taken, exclude=self.name, for_update=True
				)
			)
		else:
			refuse(
				get_double_booking(
					self.attendee,
					session,
					exclude=self.name,
					for_update=True,
					for_family=self.is_new() and self.source == CAMP_APP,
				)
			)

	@property
	def item_claims(self) -> Counter:
		"""{key: quantity} of the extras, as `seats` counts them."""
		claims = Counter()
		for row in self.items:
			claims[ITEM, row.item] += cint(row.my_quantity)
		return claims

	def get_taken(self, session: Document) -> Counter:
		"""What the other registrations of *session* take, under its lock."""
		return get_taken([session], exclude=self.name, for_update=True)[session.name]

	def set_answers(self, question_set: str | None):
		"""Check the answers. The office may leave all of them out: a phone call rarely has them."""
		answers = {row.question: row.answer for row in self.answers}
		is_asked = question_set and (answers or self.source != DESK)
		self.set("answers", check_answers(question_set, answers) if is_asked else [])

	def save_standing(self, session: Document, taken: Counter, **values):
		"""Save *values*, and the status and the time to pay that this registration then gets in *session*."""
		self.update(values)
		if is_paid():
			# What is due decides whether the place waits for a payment.
			self.load_doc_before_save()
			self.set_money(session)
		self.take_place(self.get_standing(session, taken))

	def take_place(self, standing: dict):
		"""Save *standing*. Whom a free camp confirms owes nothing, also when it takes payments again later."""
		if standing["status"] == CONFIRMED and self.status != CONFIRMED and not is_paid():
			clear_amounts(self)
		self.save_by_code(**standing)

	def get_standing(self, session: Document, taken: Counter) -> dict:
		"""What `get_status` says, until when the place waits for a payment, and since when its family owes money.

		Its amounts are set already.
		"""
		status = self.get_status(session, taken)
		hold = self.get_hold(session) if status == CONFIRMED else None
		standing = {"status": PENDING if hold else status, "hold_expires_on": hold}
		owes_already = not self.is_new() and (self.status == CONFIRMED or self.hold_expires_on)
		# What the office types in has no order in time: a check and the form of a camper come in one envelope.
		if status == CONFIRMED and not owes_already and self.source != DESK and is_paid():
			standing["owed_since"] = self.flags.ordered_at or now_datetime()
		return standing

	def get_hold(self, session: Document) -> datetime | None:
		"""The end of the time to pay, or None when this place needs no payment before it is Confirmed.

		Whom the office registers pays later, and so does whoever was Confirmed before.
		"""
		is_new = self.is_new()
		if self.source == DESK or self.override_reason or (self.status == CONFIRMED and not is_new):
			return None
		if not can_pay_online() or not get_deposit(self, session):
			return None
		now = now_datetime()
		if is_new:
			return add_to_date(now, hours=HOLD_HOURS)
		# Nobody may sit in front of the checkout now, but the camp needs to know who comes.
		start = get_datetime(session.start_date)
		return min(add_to_date(now, days=LATER_HOLD_DAYS), start) if start > now else None

	def get_status(self, session: Document, taken: Counter) -> str:
		"""The status that this registration gets now in *session*, of which the others take *taken*, before money."""
		if self.override_reason:
			return CONFIRMED
		if self.has_no_place(session, taken):
			return WAITLISTED
		if self.needs_gender(session) or (self.needs_approval(session) and not self.approved_by):
			return PENDING
		return PENDING if self.waits_for_help else CONFIRMED

	@property
	def waits_for_help(self) -> bool:
		"""True while Camp Finance has not said with how much of the cost the camp helps."""
		is_asked = self.aid_requested and not self.aid_answered_on and self.status != CONFIRMED
		return bool(is_asked and flt(self.amount_due) and is_paid())

	@property
	def is_waiting_for_office(self) -> bool:
		return self.status == PENDING and not self.hold_expires_on

	def has_no_place(self, session: Document, taken: Counter) -> bool:
		claims = get_claims(session, self.selection, get_camper(self.attendee).gender)
		if taken[HELD, self.group_reservation]:
			# One of the places that the group holds, which *taken* counts already.
			claims[PLACES] = 0
		return is_full(session, claims, taken)

	def needs_approval(self, session: Document) -> bool:
		return bool(session.sign_up_requires_approval and not self.is_staff)

	def needs_gender(self, session: Document) -> bool:
		"""True while the office has to find out whether the camper takes a girls' or a boys' place."""
		if is_staff_selection(session, self.selection) or not counts_genders(session):
			return False
		return get_camper(self.attendee).gender not in GENDERS

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def approve(self) -> None:
		"""Say yes to a registration that waits for the office. Sends messages.

		It waits for a place instead when the camper turns out to need a girls' or a boys' place and there is none,
		and for Camp Finance while the family's request for help with the cost has no answer.
		"""
		session = lock_for_change(self)
		self.refuse_unless_waiting_for_office()
		if not self.override_reason and not is_staff_selection(session, self.selection):
			if self.needs_gender(session):
				refuse(_("First set the gender of {0} on their own page.").format(self.attendee_name))
			refuse(get_gender_misfit(get_camper(self.attendee), session))
		self.save_standing(session, self.get_taken(session), approved_by=frappe.session.user)
		if self.is_waiting_for_office:
			frappe.msgprint(
				_("{0} waits until Camp Finance answers the request for help with the cost.").format(
					escape_html(self.attendee_name)
				)
			)
		else:
			queue_change(self.name, "Approved")

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def decline(self, reason: str | None = None) -> None:
		"""Say no to a registration that waits for the office. Sends messages.

		*reason* goes into the notes of the office, which the family does not see.
		"""
		lock_for_change(self)
		self.refuse_unless_waiting_for_office()
		if reason:
			self.add_note(_("Declined: {0}").format(reason))
		self.release(DECLINED, "Declined")

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def cancel(self, reason: str = "") -> None:
		"""Cancel, and give the place to the waitlist. Sends messages. A second call changes nothing.

		The camp keeps the fee of the camp week, and the rest of what was paid goes back to the account.
		"""
		session = lock_for_change(self)
		if self.status == CANCELLED:
			return
		refuse_while_on_site(self.name)
		if not cstr(reason).strip():
			frappe.throw(_("Give a reason for the cancellation."))
		self.release(cstr(reason).strip(), "Cancelled", get_cancellation_fee(self, session))

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def reinstate(self) -> None:
		"""Take a cancelled registration back, with the status that a new one gets now. Sends messages."""
		session = lock_for_change(self)
		if self.status != CANCELLED:
			frappe.throw(_("This registration is not cancelled."))
		# A camp can have made a selection one for staff since then.
		self.check_selection(session)
		taken = self.get_taken(session)
		self.check_place(session, taken)
		refuse(get_item_refusal(session, self.item_claims, taken))
		self.save_standing(session, taken, cancel_reason=None, cancelled_on=None, cancellation_fee=0)
		queue_change(self.name, "Reinstated")

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def move(
		self, session: str, selection: str | None = None, override_reason: str | None = None
	) -> str | None:
		"""Move to the camp week *session*, and give the old place to the waitlist. Sends messages.

		Answers and extras that the new camp week does not ask or offer are left out, and the returned sentence
		names them, as the notes do. A reason passes its capacity, the dates of registration and the ages of campers.
		"""
		if not frappe.db.exists("Cmp Session", session):
			frappe.throw(_("Choose a camp week."))
		old = lock_for_change(self, session).name
		if self.status == CANCELLED:
			frappe.throw(_("Reinstate this registration before you move it."))
		if session == old:
			frappe.throw(_("This registration is in that camp week already."))
		refuse_while_on_site(self.name)
		new = lock_session(session)
		taken = self.get_taken(new)
		self.selection = selection or self.selection
		self.check_selection(new)
		self.check_place(new, taken)

		reason = cstr(override_reason).strip() or None
		if not (reason or self.is_staff):
			if not is_open_for_sign_up(new):
				refuse(
					_("Families cannot register for that camp week now. Give a reason to move them anyway.")
				)
			refuse(get_misfit(get_camper(self.attendee), new, self.selection))

		left_out = self.leave_out_what_is_not_asked(new)
		refuse(get_item_refusal(new, self.item_claims, taken))
		if not reason and self.has_no_place(new, taken):
			refuse(_("There is no free place in that camp week. Give a reason to move them anyway."))

		if self.needs_approval(new) and (reason or self.status != PENDING):
			self.approved_by = frappe.session.user
		old_title, new_title = (frappe.db.get_value("Cmp Session", name, "title") for name in (old, session))
		moved = _("Moved from {0} to {1}.").format(old_title, new_title)
		if left_out:
			self.add_note(f"{moved} {left_out}")
		self.save_standing(
			new,
			taken,
			event=session,
			group_reservation=None,
			override_reason=reason,
			overridden_by=frappe.session.user if reason else None,
		)
		self.add_comment("Comment", escape_html(moved))
		queue_change(self.name, "Moved")
		promote_waitlist(old)
		return left_out

	def add_note(self, note: str):
		"""Add *note* to the notes, which only the office reads. Camp Finance and the nurse read the comments too."""
		self.notes = f"{self.notes}\n{note}" if self.notes else note

	def leave_out_what_is_not_asked(self, session: Document) -> str | None:
		"""Drop the extras that *session* does not offer and the answers to what it does not ask."""
		offered = {row.item for row in session.items}
		asked = set()
		if session.question_set:
			form = frappe.get_cached_doc("Cmp Question Set", session.question_set)
			asked = {row.fieldname for row in form.questions}
		left_out = [row.item for row in self.items if row.item not in offered]
		left_out += [f"{row.label}: {row.answer}" for row in self.answers if row.question not in asked]
		self.set("items", [row for row in self.items if row.item in offered])
		self.set("answers", [row for row in self.answers if row.question in asked])
		return _("Left out: {0}.").format(", ".join(left_out)) if left_out else None

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def adjust(self, amount: float, reason: str) -> None:
		"""Add to the price or take off it, or set what the camp keeps of a cancelled one. Camp Finance."""
		frappe.only_for("Camp Finance")
		from campit.cmp_money import office_actions

		office_actions.adjust(self, amount, reason)

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def award_aid(self, amount: float) -> None:
		"""Say with how much of the cost of the order the camp helps. Camp Finance. Sends messages."""
		frappe.only_for("Camp Finance")
		from campit.cmp_money import office_actions

		office_actions.award_aid(self, amount)

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	@sealed_request
	def set_sponsor(self, sponsor: str | None = None, amount: float | None = None) -> None:
		"""Let an organization pay a part or all of it. Camp Finance."""
		frappe.only_for("Camp Finance")
		from campit.cmp_money import office_actions

		office_actions.set_sponsor(self, sponsor, amount)

	@frappe.whitelist(methods=["POST"])
	@sealed_request
	def send_confirmation(self) -> list[str]:
		"""Send the family once more what this registration and its order are now. Sends messages.

		Returns the addresses that it goes to.
		"""
		frappe.get_doc(self.doctype, self.name).check_permission("write")
		return send_again(self.name)

	def promote(self, session: Document, taken: Counter) -> bool:
		"""Give a waitlisted registration its place in *session*, of which the others take *taken*. False: it waits."""
		standing = self.find_place(session, taken)
		if not standing:
			return False
		self.take_place(standing)
		queue_change(self.name, "Promoted")
		return True

	def find_place(self, session: Document, taken: Counter) -> dict | None:
		"""What `get_standing` gives when *session* has a place for this registration now, or None."""
		standing = self.get_standing(session, taken)
		if (
			standing["status"] == WAITLISTED
			or get_item_refusal(session, self.item_claims, taken)
			# The office can have changed the days of a camp week.
			or get_double_booking(self.attendee, session, exclude=self.name, for_update=True)
		):
			return None
		return standing

	def release_expired_hold(self):
		"""Cancel when the time to pay is over, for `seats.refresh_waitlists`, which has locked the session."""
		hold = self.hold_expires_on
		if self.status == PENDING and hold and get_datetime(hold) < now_datetime():
			self.release(HOLD_OVER, "Cancelled")

	def refuse_unless_waiting_for_office(self):
		if not self.is_waiting_for_office:
			frappe.throw(_("This registration is not waiting for the office."))

	def release(self, reason: str, kind: str | None, fee: float = 0):
		"""Cancel under the lock of the session, and give the place to the waitlist. The camp keeps *fee*.

		*kind* is that of `queue_change`. Without it the family gets no email.
		"""
		self.save_by_code(
			status=CANCELLED,
			cancel_reason=reason,
			cancelled_on=now_datetime(),
			hold_expires_on=None,
			cancellation_fee=fee,
		)
		if kind:
			queue_change(self.name, kind)
		promote_waitlist(self.event)

	def follow_camper(self, household: str | None, person: str):
		"""Go to *household* with the camper. *person* is then the one who registered them.

		The household that they left owes what there is to pay until they are in another one. The camper is the one
		who registered until then, and so `move_registrations` knows that this waits for a household.
		"""
		if is_paid() and self.amount_due and not household:
			household, person = self.household, self.attendee
		values = {"household": household, "person": person}
		if is_paid() and household != self.household and is_held(self):
			# The page to pay belongs to the household that they left. Whom the office moves pays later.
			values.update(status=CONFIRMED, hold_expires_on=None)
			queue_change(self.name, "Approved")
		self.save_by_code(**values)

	def save_by_code(self, **values):
		"""Save *values*, protected fields too. The caller has checked the right to do this."""
		self.update(values)
		self.flags.set_by_code = True
		try:
			self.save(ignore_permissions=True)
		finally:
			self.flags.set_by_code = False


def lock_for_change(registration: CmpRegistration, *other_sessions: str) -> Document:
	"""Load *registration* as it is stored now, under the lock of its session, and return the session.

	*other_sessions* are locked with it, because all camp weeks are locked at once, in the order of their names.

	For someone who may change registrations. Code that has checked another right, such as that of a guardian,
	sets `flags.ignore_permissions` first, which a browser cannot.
	"""
	if not registration.flags.ignore_permissions:
		frappe.get_doc(registration.doctype, registration.name).check_permission("write")
	event = frappe.db.get_value(registration.doctype, registration.name, "event")
	session = lock_sessions([event, *other_sessions])[event]
	registration.flags.for_update = True
	registration.reload()
	if registration.event != event:
		frappe.throw(_("Someone else just moved this registration. Please open it again."))
	return session


def refuse(sentence: str | None) -> None:
	"""Stop with *sentence*, unless it is None."""
	if sentence:
		frappe.throw(escape_html(sentence))


def queue_change(registration: str, kind: str) -> None:
	frappe.enqueue(
		"campit.cmp_camp.sending.send_change", registration=registration, kind=kind, enqueue_after_commit=True
	)


def get_title(attendee_name: str, session_title: str) -> str:
	return f"{attendee_name}, {session_title}"


def get_names(registration: Document | frappe._dict) -> dict[str, str | None]:
	"""What *registration* shows of others as they are today: the camper, the title "Anna Smith, Junior Week", and
	who registered them with their contact details.
	"""
	attendee_name = frappe.db.get_value("Cmp Person", registration.attendee, "full_name")
	fields = ["full_name as registrant_name", "primary_email as email", "primary_phone as phone"]
	return {
		"attendee_name": attendee_name,
		"title": get_title(attendee_name, frappe.db.get_value("Cmp Session", registration.event, "title")),
		**frappe.db.get_value("Cmp Person", registration.person, fields, as_dict=True),
	}


def refresh_titles(**filters: str) -> None:
	"""After a change of a person or a camp week: what `get_names` gives for the registrations that *filters* find."""
	fields = ["name", "attendee", "person", "event"]
	for registration in frappe.get_all("Cmp Registration", filters=filters, fields=fields):
		values = get_names(registration)
		frappe.db.set_value("Cmp Registration", registration.name, values, update_modified=False)
