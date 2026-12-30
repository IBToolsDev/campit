# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A camp week: its rules, the selections and extras that a new one starts with, publishing and deleting."""

import frappe
from frappe import _
from frappe.model.delete_doc import get_linked_docs
from frappe.utils import cint, escape_html, flt, get_datetime, get_link_to_form, get_time, getdate, nowdate
from frappe.utils.data import get_url_to_list, quote

from campit.cmp_camp.audiences import SESSION, STAFF
from campit.cmp_camp.doctype.cmp_group_reservation import cmp_group_reservation
from campit.cmp_camp.doctype.cmp_registration import cmp_registration
from campit.cmp_camp.eligibility import get_double_booking, get_times
from campit.cmp_camp.readiness import DAY_CAMPS
from campit.cmp_camp.seats import CANCELLED, PLACES, SharedDocument, get_taken, retry_when_busy
from campit.cmp_money.amounts import CODE, EARLY_BIRD
from campit.payment_mode import get_card_problem, get_test_gateways, is_online, is_paid
from campit.public_pages import can_send_email

SESSION_TYPE_OF_CAMP_TYPE = {
	"Resident Camp": "Resident Week",
	"Day Camp": "Day Camp Week",
	"Family Camp": "Family Camp",
	"Weekend Retreats": "Weekend",
}


class CmpSession(SharedDocument):
	def onload(self):
		# Imported late, here and below, to keep the money and order code out of this module's imports.
		from campit.cmp_money import office_actions

		office_actions.add_session_onload(self)

	@frappe.whitelist(methods=["POST"])
	@retry_when_busy
	def offer_it_freely(self) -> int:
		"""Take the whole price off for everyone. Camp Manager. Returns how many registrations become free."""
		frappe.only_for("Camp Manager")
		from campit.cmp_money import office_actions

		return office_actions.offer_it_freely(self.name)

	def before_insert(self):
		self.session_type = self.session_type or get_default_session_type()
		# The form shows the preset rows before the first save. A file of camp weeks has no form.
		if frappe.flags.in_import:
			self.refuse_second_copy()
			self.add_preset_rows()

	def refuse_second_copy(self):
		"""A second import of one file must not add each camp week again."""
		if frappe.db.exists("Cmp Session", {"title": self.title, "start_date": self.start_date}):
			frappe.throw(
				_("{0} on this first day is in Campit already. Take this row out of the file.").format(
					frappe.bold(escape_html(self.title))
				)
			)

	def add_preset_rows(self):
		"""Give the session the selections and extras of its type, unless it names its own."""
		for table, rows in get_preset_rows(self.session_type).items():
			if not self.get(table):
				self.extend(table, rows)

	def validate(self):
		self.end_date = self.end_date or self.start_date
		self.refuse_backward_pairs()
		self.refuse_impossible_places()
		self.refuse_repeated_selections()
		self.refuse_removing_a_selection_in_use()
		self.check_schedule()
		self.refuse_idle_prices()
		self.refuse_idle_discounts()
		if self.publish and self.has_value_changed("publish"):
			self.check_before_opening()
		self.close_past_days_of_medicines()

	def on_update(self):
		if self.get_doc_before_save():
			self.tell_whom_the_change_touches()
		self.warn_without_leave_at()
		if self.get_doc_before_save() and self.has_value_changed("title"):
			cmp_registration.refresh_titles(event=self.name)
			cmp_group_reservation.refresh_titles(event=self.name)

	def on_trash(self):
		"""Only a camp week that somebody made by mistake goes: no family ever saw it, and nothing belongs to it."""
		# Delete All Data. No request of a browser can say this.
		if self.flags.ignore_permissions:
			return
		title = frappe.bold(escape_html(self.title))
		if self.has_been_published:
			refusal = _("{0} cannot be deleted, because families could see it.").format(title)
			if self.publish:
				refusal += " " + _("Take out the tick Publish, and nobody can choose it any more.")
			frappe.throw(refusal)

		# Only a locking read sees a registration that was made at this moment.
		is_booked = frappe.db.get_value("Cmp Registration", {"event": self.name}, for_update=True)
		# Frappe's own check would name what it finds, also what the user may not know of.
		if is_booked or get_linked_docs(self):
			frappe.throw(
				_(
					"{0} cannot be deleted, because something belongs to it already, such as a registration, also a cancelled one, a message or a copy. No family can choose it while it is not published."
				).format(title)
			)

	@property
	def has_been_published(self) -> bool:
		"""Whether it is published now or was before. Each change of the tick Publish is in the history."""
		if self.publish:
			return True
		history = frappe.get_all("Version", {"ref_doctype": self.doctype, "docname": self.name}, pluck="data")
		return any(
			fieldname == "publish"
			for data in history
			for fieldname, _before, _after in frappe.parse_json(data).get("changed") or []
		)

	def close_past_days_of_medicines(self):
		"""The hours of a day camp decide which medicines were due. New ones count from today."""
		if self.is_new() or not getdate(self.start_date) < getdate() <= getdate(self.end_date):
			return
		if self.has_value_changed("start_time") or self.has_value_changed("end_time"):
			from campit.cmp_health.med_pass import close_past_days

			close_past_days()

	def warn_without_leave_at(self):
		"""Without it a camper of a day camp whom nobody fetched is not late before midnight."""
		fields = ("end_time", "session_type", "start_date", "end_date")
		is_day = self.session_type in DAY_CAMPS or getdate(self.start_date) == getdate(self.end_date)
		if is_day and not self.end_time and any(self.has_value_changed(field) for field in fields):
			frappe.msgprint(
				_(
					"Fill in Leave At. Without it, the staff app does not show who is still here after the day."
				),
				indicator="orange",
			)

	def refuse_backward_pairs(self):
		"""Refuse an end before its start, and a minimum above its maximum."""
		if self.start_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("The Last Day cannot be before the First Day."))
		if (
			self.start_time
			and self.end_time
			and self.start_date
			and getdate(self.end_date) == getdate(self.start_date)
			and get_time(self.end_time) < get_time(self.start_time)
		):
			frappe.throw(_("A camp of one day cannot end before it starts. Check Arrive At and Leave At."))
		if (
			self.sign_ups_open_on
			and self.sign_ups_close_on
			and get_datetime(self.sign_ups_close_on) < get_datetime(self.sign_ups_open_on)
		):
			frappe.throw(_("Registration cannot close before it opens."))
		if 0 < cint(self.max_age) < cint(self.min_age):
			frappe.throw(_("The Youngest Age cannot be above the Oldest Age."))
		grades = self.meta.get_field("min_grade").options.split("\n")
		if self.min_grade and self.max_grade and grades.index(self.min_grade) > grades.index(self.max_grade):
			frappe.throw(_("The Lowest Grade cannot be above the Highest Grade."))

	def refuse_impossible_places(self):
		"""No part of the camp week can have more places than the whole. Staff selections are not campers."""
		if self.gender == "Female" and cint(self.male_capacity):
			frappe.throw(_("This camp week is for girls, so leave the places for boys and men at 0."))
		if self.gender == "Male" and cint(self.female_capacity):
			frappe.throw(_("This camp week is for boys, so leave the places for girls and women at 0."))

		capacity = cint(self.capacity)
		if not capacity:
			return
		parts = [
			(_("Places for Girls and Women"), self.female_capacity),
			(_("Places for Boys and Men"), self.male_capacity),
			*((row.selection, row.capacity) for row in self.selections if not row.is_staff),
		]
		for label, places in parts:
			if cint(places) > capacity:
				frappe.throw(
					_("{0} has {1} places, but the whole camp week has only {2}.").format(
						frappe.bold(escape_html(label)), cint(places), capacity
					)
				)

	def refuse_repeated_selections(self):
		"""A registration names its selection, so each name is there once."""
		seen = set()
		for row in self.selections:
			row.selection = (row.selection or "").strip()
			if row.selection.casefold() in seen:
				frappe.throw(
					_("The selection {0} is there twice.").format(frappe.bold(escape_html(row.selection)))
				)
			seen.add(row.selection.casefold())

	def refuse_removing_a_selection_in_use(self):
		"""A registration names its selection, so a selection in use stays, under its name. It stays one for campers or
		for staff too, because staff take no place of the camp week and their families read nothing.
		"""
		before = self.get_doc_before_save()
		kept = {row.selection: cint(row.is_staff) for row in self.selections}
		for row in before.selections if before else []:
			if kept.get(row.selection) == cint(row.is_staff):
				continue
			filters = {"event": self.name, "selection": row.selection, "status": ("!=", CANCELLED)}
			if count := frappe.db.count("Cmp Registration", filters):
				sentence = (
					_("Registered as {0}: {1}. Cancel these registrations before you change the tick Staff.")
					if row.selection in kept
					else _(
						"Registered as {0}: {1}. Move or cancel these registrations before you remove or rename it."
					)
				)
				frappe.throw(sentence.format(frappe.bold(escape_html(row.selection)), count))

	def check_schedule(self):
		"""A line without a start or a cabin that needs one would show to nobody."""
		for row in self.schedule:
			if row.audience != "Cabin":
				row.cabin = None
			elif not row.cabin:
				frappe.throw(_("Schedule, row {0}: choose the cabin.").format(row.idx))
			if not (row.start or row.is_header):
				frappe.throw(_("Schedule, row {0}: enter when it starts.").format(row.idx))
			if row.start and row.end and get_datetime(row.end) < get_datetime(row.start):
				frappe.throw(_("Schedule, row {0}: the end is before the start.").format(row.idx))
		first, last = getdate(self.start_date), getdate(self.end_date)
		others = [row for row in self.schedule if row.start and not first <= getdate(row.start) <= last]
		if others:
			frappe.msgprint(
				_(
					"Rows of the Schedule that are not on a day of this camp week: {0}. Nobody sees them."
				).format(len(others)),
				indicator="orange",
			)

	def refuse_idle_prices(self):
		"""Refuse a price that nobody ever pays. A camp week such as a retreat can start with rows for staff only, so
		the price of the campers would end up there.
		"""
		if not is_paid():
			return
		for row in self.selections:
			if row.is_staff and flt(row.price):
				frappe.throw(
					_(
						"{0} is for staff, and staff pay nothing for camp. Put the price into a row for campers, or take out the tick Staff."
					).format(frappe.bold(escape_html(row.selection)))
				)

	def refuse_idle_discounts(self):
		"""Refuse a discount that nobody can ever get. Free hides the table, so there it stops nobody."""
		if not is_paid():
			return
		for row in self.discounts:
			if row.kind == CODE and not (row.code or "").strip():
				frappe.throw(_("Row {0} of Discounts needs a Code for families to type.").format(row.idx))
			if row.kind == EARLY_BIRD and not row.valid_until:
				frappe.throw(_("Row {0} of Discounts needs its last day in Valid Until.").format(row.idx))
			if not (flt(row.amount) or flt(row.percent)):
				frappe.throw(
					_("Row {0} of Discounts takes nothing off. Give it an Amount or a Percent.").format(
						row.idx
					)
				)

	def tell_whom_the_change_touches(self):
		"""Nobody is told by themselves, so say whom new days, fewer places or unpublishing touch."""
		filters = {"event": self.name, "status": ("!=", CANCELLED)}
		fields = ["name", "attendee", "is_staff"]
		registrations = frappe.get_all("Cmp Registration", filters=filters, fields=fields)
		if not registrations:
			return
		sentences = [*self.get_day_effects(registrations), *self.get_place_effects()]
		if self.has_value_changed("publish") and not self.publish:
			sentences.append(
				_("Their registrations stay, but the public list no longer shows the camp week.")
			)
		if not sentences:
			return
		staff = sum(row.is_staff for row in registrations)
		campers = len(registrations) - staff
		counts, links = [], []
		for count, sentence, send_to, words in (
			(campers, _("Registered for this camp week: {0}."), SESSION, _("Write the campers a Message")),
			(staff, _("On the staff of this camp week: {0}."), STAFF, _("Write the staff a Message")),
		):
			if count:
				counts.append(sentence.format(count))
				link = f"/desk/cmp-message/new?send_to={quote(send_to)}&event={quote(self.name)}"
				links.append(f'<a href="{link}">{words}</a>')
		title = _("Families are registered") if campers else _("Staff are placed")
		frappe.msgprint("<br>".join([*counts, *sentences, *links]), title=title, indicator="orange")

	def get_day_effects(self, registrations: list[frappe._dict]) -> list[str]:
		if get_times(self) == get_times(self.get_doc_before_save()):
			return []
		sentences = [_("They are not told about the new days by themselves.")]
		twice = [
			frappe.db.get_value("Cmp Person", row.attendee, "full_name")
			for row in registrations
			if get_double_booking(row.attendee, self, exclude=row.name)
		]
		if twice:
			names = ", ".join(escape_html(name) for name in sorted(twice))
			sentences.append(_("Now also in another camp week on these days: {0}.").format(names))
		return sentences

	def get_place_effects(self) -> list[str]:
		capacity = cint(self.capacity)
		if not (capacity and self.has_value_changed("capacity")):
			return []
		taken = get_taken([self])[self.name][PLACES]
		if taken <= capacity:
			return []
		sentence = _("Places taken: {0}, more than the Capacity of {1}. Nobody loses their place.")
		return [sentence.format(taken, capacity)]

	def check_before_opening(self):
		"""Refuse to publish a camp week that families could not register for, and name each missing step."""
		steps = self.get_missing_steps()
		if steps:
			frappe.throw(steps, title=_("Before you publish"), as_list=True)
		if not frappe.flags.campit_sample:
			warn_about_samples()
		if is_online() and (gateways := get_test_gateways()):
			# Not refused, because a camp tries a payment before it opens.
			frappe.msgprint(
				_(
					"{0} takes test cards, so anyone can register without paying. Give it your live keys before families register."
				).format(frappe.bold(escape_html(", ".join(gateways)))),
				title=_("Test payments"),
				indicator="orange",
			)

	def get_missing_steps(self) -> list[str]:
		"""One sentence for each step that is still to do, with a link to where it is done."""
		# The week itself, which has no address before its first save.
		title = escape_html(self.title)
		week = frappe.bold(title) if self.is_new() else get_link_to_form(self.doctype, self.name, title)
		steps = []
		# The sample camp is a demonstration: nobody gets its email and nobody pays.
		if not frappe.flags.campit_sample:
			steps += get_missing_site_steps()
		if not cint(self.capacity):
			steps.append(_("{0} has no Capacity. Enter the most people who can register.").format(week))
		if self.end_date and getdate(self.end_date) < getdate(nowdate()):
			steps.append(_("{0} is over. Set dates that are still to come.").format(week))
		return steps


def get_missing_site_steps() -> list[str]:
	"""What the whole camp still needs before it can take registrations."""
	steps = []
	if not can_send_email():
		link = f'<a href="{get_url_to_list("Email Account")}">{_("Email Account")}</a>'
		steps.append(_("Families get their news by email. Add an outgoing {0}.").format(link))
	if is_online() and (problem := get_card_problem()):
		steps.append(problem)
	return steps


def warn_about_samples():
	"""Name the starter waivers that the camp does not use yet. A camp week opens without them."""
	filters = {"kind": "Waiver", "is_sample": 1, "is_active": 0}
	if forms := frappe.get_all(
		"Cmp Question Set", filters=filters, fields=["name", "title"], order_by="title"
	):
		links = [get_link_to_form("Cmp Question Set", form.name, escape_html(form.title)) for form in forms]
		frappe.msgprint(
			_(
				"These waivers are samples, so families do not get them: {0}. Let your camp's own lawyer or insurance company read them, and then tick Active on each. Choose Not Required for one that your camp does not need."
			).format(", ".join(links)),
			title=_("Waivers are not in use yet"),
			indicator="orange",
		)


def get_default_session_type() -> str | None:
	"""The type of session that the camp runs; None for a camp of several kinds."""
	return SESSION_TYPE_OF_CAMP_TYPE.get(frappe.get_cached_doc("Cmp Settings").camp_type)


def get_preset_rows(session_type: str | None) -> dict[str, list[dict]]:
	"""The selections and extras that a new session of *session_type* starts with."""
	volunteer = (_("Volunteer"), 1)
	campers = [(_("Camper"), 0), (_("Counselor"), 1), volunteer]
	selections = {
		"Resident Week": campers,
		"Day Camp Week": campers,
		"Day": campers,
		"Family Camp": [(_("Adult"), 0), (_("Child"), 0), (_("Infant"), 0), volunteer],
		"Weekend": [volunteer],
		"Retreat": [volunteer],
	}.get(session_type, [])
	items = [_("Before Care"), _("After Care")] if session_type == "Day Camp Week" else []
	return {
		"selections": [{"selection": name, "is_staff": is_staff} for name, is_staff in selections],
		"items": [{"item": name} for name in items],
	}


@frappe.whitelist(methods=["GET"])
def get_new_session_defaults(session_type: str | None = None) -> dict:
	"""The type, selections and extras that the form of a new session starts with."""
	frappe.has_permission("Cmp Session", "create", throw=True)
	session_type = session_type or get_default_session_type()
	return {"session_type": session_type, **get_preset_rows(session_type)}
