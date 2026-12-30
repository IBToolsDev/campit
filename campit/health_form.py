# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The health form in the web app: what a family tells the nurse about someone, step by step.

The browser names the person, and the server checks that the signed-in user may change them. Two parents can fill
in the form at once. So each write says which state of the form its user has seen (`modified`), and returns the
new state. A form that someone else changed meanwhile is refused, and the web app shows it again.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, get_time, getdate, nowdate

from campit.cmp_camp.derived import get_renewal_day, get_season
from campit.cmp_camp.household import (
	check_can_edit,
	get_editable_children,
	get_own_person,
	get_person,
	speaks_for_themselves,
)
from campit.cmp_camp.questions import TIME
from campit.cmp_camp.required_forms import DONE, get_listed, get_needed_forms, get_required_forms
from campit.cmp_camp.seats import CANCELLED
from campit.cmp_health.doctype.cmp_health_profile.cmp_health_profile import (
	CONTACTS,
	DETAILS,
	DOCUMENTS,
	FAMILY_FIELDS,
	INSURANCE,
	NO,
	REVIEWED,
	SHARED_GROUPS,
	YES,
	CmpHealthProfile,
)
from campit.cmp_health.doctype.cmp_medication.cmp_medication import (
	ACCEPTED,
	CmpMedication,
	get_camp_answers,
	get_medications,
)
from campit.form_page import get_form, send_form
from campit.home import get_own_registrations
from campit.orders import retry_when_busy
from campit.photos import get_photo_address
from campit.sealed import sealed_request
from campit.uploads import save_upload

PROFILE, MEDICATION = "Cmp Health Profile", "Cmp Medication"
MEDICATION_FIELDS = (
	"medication_name",
	"dose",
	"route",
	"reason",
	"at_breakfast",
	"at_lunch",
	"at_dinner",
	"at_bedtime",
	"other_time",
	"is_prn",
	"prn_instructions",
	"instructions",
	"self_carry",
)
INSURANCE_CARD = "insurance_card"
# The length of a Data field in the database.
MOST_LETTERS = 140


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_health_form(person: str) -> dict:
	"""Everything on the health form of *person*, in one request. A document shows only the day it was added.

	`is_due_again` says that the family finished it for an earlier season.
	"""
	check_can_fill_in(person)
	name = frappe.db.get_value(PROFILE, {"person": person}, "name")
	profile = frappe.get_doc(PROFILE, name) if name else frappe.new_doc(PROFILE, person=person)
	about = frappe.db.get_value("Cmp Person", person, ["name as person", "first_name", "photo"], as_dict=True)
	documents = {field: get_document(profile, field) for field in DOCUMENTS}
	finished = profile.confirmed_by_family_on
	return {
		"person": {**about, "photo": get_photo_address(person, about.photo)},
		"modified": profile.version,
		"values": {field: profile.get(field) or None for field in FAMILY_FIELDS},
		"medications": get_family_medications(person),
		"medication_names": get_medication_names(),
		"documents": {field: file and getdate(file.creation) for field, file in documents.items()},
		"standing_orders": frappe.get_all(
			"Cmp Standing Order",
			filters={"is_active": 1},
			pluck="medication_name",
			order_by="medication_name",
		),
		"confirmed_on": finished,
		"is_due_again": is_due_again(profile),
		"waiting_for_nurse": bool(finished) and profile.review_status != REVIEWED,
		"same_as": get_children_with_contacts(person),
		"consents": [
			{**get_form(form.name, registration.name), "registration": registration.name}
			for form, registration in get_waiting_consents(person)
		],
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def save_health_form(person: str, values: dict, modified: str | None = None) -> str:
	"""Keep the answers of one step, *values*. Returns the new state of the form."""
	profile = open_profile(person)
	return change(profile, get_tidy_values(PROFILE, FAMILY_FIELDS, values), modified)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def copy_from(person: str, source: str, modified: str | None = None) -> str:
	"""Take each contact, the insurance with its card, and the physician that the health form of *source* has, another
	child of the same user. Each comes whole, so that no phone number stands behind the name of somebody else.
	"""
	profile = open_profile(person)
	check_can_fill_in(source)
	name = frappe.db.get_value(PROFILE, {"person": source}, "name")
	if not name or source == person:
		frappe.throw(_("There is nothing to copy."))
	other = frappe.get_doc(PROFILE, name)
	card, own_card = (get_document(form, INSURANCE_CARD) for form in (other, profile))
	insurance = get_insurance(profile)
	values = {
		field: other.get(field)
		for group in SHARED_GROUPS
		if any(other.get(field) for field in group) or (group == INSURANCE and card)
		for field in group
	}
	version = change(profile, values, modified)

	# An old card does not stay behind another insurance.
	is_kept = own_card and get_insurance(profile) == insurance
	if is_kept or not (own_card or card):
		return version
	content = card and card.get_content(encodings=[])
	profile.insurance_card = (
		content and save_upload(content, INSURANCE_CARD, profile, INSURANCE_CARD).file_url
	)
	version = save(profile)
	delete_file(own_card)
	return version


def get_insurance(profile: CmpHealthProfile) -> list[str | None]:
	return [profile.get(field) or None for field in INSURANCE]


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def save_medication(person: str, medication: str | None, values: dict, modified: str | None = None) -> dict:
	"""Add a medicine that *person* brings to camp, or change *medication*. Returns {medication, modified}."""
	profile = open_profile(person)
	rows = {row["medication"]: row for row in get_family_medications(person)}
	if medication:
		check_is_with_family(rows.get(medication))
		doc = frappe.get_doc(MEDICATION, medication, for_update=True)
	else:
		doc = frappe.new_doc(MEDICATION, person=person)
	doc.update(get_tidy_values(MEDICATION, MEDICATION_FIELDS, values))

	wanted = describe(doc).items()
	found = next(
		(name for name, row in rows.items() if name == (medication or name) and wanted <= row.items()), None
	)
	profile.check_is_seen(modified, is_stored=bool(found))
	if found:
		return {"medication": found, "modified": profile.version}
	doc.flags.with_health_form = True
	doc.save(ignore_permissions=True)
	profile.takes_medications = YES
	return {"medication": doc.name, "modified": save(profile)}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def remove_medication(person: str, medication: str, modified: str | None = None) -> str:
	"""Take *medication* out of the health form of *person*, for good. Without the last one, a form that is due again
	says that they take none.
	"""
	profile = open_profile(person)
	row = next((row for row in get_family_medications(person) if row["medication"] == medication), None)
	profile.check_is_seen(modified, is_stored=not row)
	if not row:
		return profile.version
	check_is_with_family(row)
	# What the camp decided in an earlier camp week stays, with its doses.
	frappe.db.set_value(
		MEDICATION, {"family_medication": medication}, "family_medication", None, update_modified=False
	)
	frappe.delete_doc(MEDICATION, medication, ignore_permissions=True, delete_permanently=True)
	if is_due_again(profile) and not get_medications(person):
		profile.takes_medications = NO
	return save(profile)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def upload_document(person: str, field: str, modified: str | None = None) -> str:
	"""Keep the uploaded photo or PDF as the *field* of the health form, instead of the one before."""
	check_is_document(field)
	upload = frappe.request.files.get("file")
	if not upload:
		frappe.throw(_("Choose a file."))
	profile = open_profile(person)
	is_new = profile.is_new()
	if is_new:
		# A file belongs to a stored record.
		profile.check_is_seen(modified, is_stored=False)
		profile.insert(ignore_permissions=True)

	# From the start, also when `retry_when_busy` runs this again.
	upload.stream.seek(0)
	before = get_document(profile, field)
	file = save_upload(upload.stream.read(), field, profile, field)
	is_stored = bool(before) and before.content_hash == file.content_hash
	if not is_new:
		profile.check_is_seen(modified, is_stored)
	if is_stored:
		delete_file(file)
		return profile.version
	profile.set(field, file.file_url)
	version = save(profile)
	delete_file(before)
	return version


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def remove_document(person: str, field: str, modified: str | None = None) -> str:
	check_is_document(field)
	profile = open_profile(person)
	file = get_document(profile, field)
	is_stored = not profile.get(field)
	profile.check_is_seen(modified, is_stored)
	if is_stored:
		return profile.version
	profile.set(field, None)
	version = save(profile)
	delete_file(file)
	return version


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def confirm_health_form(
	person: str,
	send_key: str,
	consents: list[dict],
	modified: str | None = None,
	still_taken: list[str] | None = None,
) -> str:
	"""Finish the health form of *person*, with the signature on each of *consents* that is still to be signed.

	A form that lacks something is refused, and `health_errors` in the response says what: {field, or the name of a
	consent or a medicine: what to do}. The camp needs an answer, so an empty one is never taken for a No. A form that
	is due again needs one about each medicine too: *still_taken* are those that the person still takes.
	"""
	# Before the person, in the order of a form that is sent alone.
	get_own_person(for_update=True)
	profile = open_profile(person)
	waiting = get_waiting_consents(person)
	is_stored = not waiting and cstr(profile.confirmed_by_family_on) == nowdate()
	profile.check_is_seen(modified, is_stored)

	signed = {(consent.get("form"), consent.get("registration")): consent for consent in consents}
	missing = get_missing(profile)
	if is_due_again(profile):
		for medication in get_medications(person):
			if medication.name not in (still_taken or []):
				missing[medication.name] = _("Please say whether this is still taken.")
	for form, registration in waiting:
		if (form.name, registration.name) not in signed:
			missing[form.name] = _("Please read this and sign it.")
	if missing:
		frappe.local.response["health_errors"] = missing
		frappe.throw(_("The health form is not finished yet. Please look at what is marked."))
	if is_stored:
		return profile.version

	for form, registration in waiting:
		consent = signed[form.name, registration.name]
		send_form(
			form.name,
			[registration.name],
			consent.get("answers") or {},
			send_key,
			consent.get("version"),
			consent.get("signer_name"),
			consent.get("agreed"),
		)
	# Nothing that the nurse has read changes, so a review stays.
	profile.confirmed_by_family_on = nowdate()
	profile.save(ignore_permissions=True)
	return profile.version


def get_waiting_consents(person: str) -> list[tuple[frappe._dict, frappe._dict]]:
	"""(form, registration) of each waiver at the end of the health form that *person* still needs signed. One for a
	camp week of a later season waits for the health form of that season.
	"""
	registrations = get_registrations(person)
	return [
		(form, registration)
		for form in get_required_forms()
		if form.with_health_form
		for registration, state in get_listed(
			form, [row for row in registrations if get_needed_forms(row, [form])]
		)
		if state.state != DONE
	]


def get_registrations(person: str) -> list[frappe._dict]:
	"""Those of *person* that are not over and for which the family can finish the health form now."""
	return [
		row
		for row in get_own_registrations({"event.end_date": (">=", nowdate())})
		if row.attendee == person and get_renewal_day(row.start_date) <= getdate()
	]


def is_due_again(profile: CmpHealthProfile) -> bool:
	"""True for a form that was finished for an earlier season than the one of the next camp week, or of today.

	There is one form for the child, so each guardian gets the same answer, also one who does not see the registration
	that the other home made.
	"""
	finished = profile.confirmed_by_family_on
	if not finished:
		return False
	filters = {
		"attendee": profile.person,
		"status": ("!=", CANCELLED),
		"event.end_date": (">=", nowdate()),
	}
	rows = frappe.get_all("Cmp Registration", filters=filters, fields=["event.start_date as start_date"])
	days = [day for row in rows if (day := get_renewal_day(row.start_date)) <= getdate()]
	return getdate(finished) < max(days, default=get_season(nowdate())[0])


def check_can_fill_in(person: str, for_update: bool = False) -> None:
	"""Refuse someone whom the signed-in user may not change, and a child with a login, whose guardian does it."""
	check_can_edit(person, for_update)
	if person == get_person(frappe.session.user) and not speaks_for_themselves(person):
		frappe.throw(_("Please ask a parent or guardian to fill in this form."), frappe.PermissionError)


def open_profile(person: str) -> CmpHealthProfile:
	"""The health form of *person* under a lock, or a new one, for a user who may fill it in."""
	check_can_fill_in(person, for_update=True)
	# The lock on the person makes two first saves one form.
	name = frappe.db.get_value(PROFILE, {"person": person}, "name", for_update=True)
	if name:
		return frappe.get_doc(PROFILE, name, for_update=True)
	return frappe.new_doc(PROFILE, person=person)


def change(profile: CmpHealthProfile, values: dict, modified: str | None) -> str:
	"""Put *values* into *profile*, unless they are in it already. Returns its new state."""
	before = {field: profile.get(field) or None for field in FAMILY_FIELDS}
	profile.update(values)
	profile.tidy_answers()
	is_stored = not profile.is_new() and before == {field: profile.get(field) for field in FAMILY_FIELDS}
	profile.check_is_seen(modified, is_stored)
	return profile.version if is_stored else save(profile)


def save(profile: CmpHealthProfile) -> str:
	"""Store a change by the family. A form that lacks an answer now is not finished any more. One that is due again
	keeps the day, or nobody would know that it was finished before.
	"""
	if profile.confirmed_by_family_on and get_missing(profile) and not is_due_again(profile):
		profile.confirmed_by_family_on = None
	profile.flags.from_family = True
	profile.save(ignore_permissions=True)
	return profile.version


def get_missing(profile: CmpHealthProfile) -> dict[str, str]:
	"""{field: what to do}, for each answer without which the camp cannot care for this person."""
	required = [*DETAILS, "otc_permission"]
	if profile.has_allergies == YES:
		required += ["allergy_severity", "needs_epinephrine"]
	missing = {field: _("Please answer this question.") for field in required if not profile.get(field)}
	for question, details in (
		("has_allergies", ("allergies", "food_allergies")),
		("has_special_diet", ("diet",)),
		("has_conditions", ("conditions",)),
		("has_activity_limits", ("activity_limits",)),
	):
		if profile.get(question) == YES and not any(profile.get(field) for field in details):
			missing[details[0]] = _("Please say what the camp needs to know.")
	if profile.takes_medications == YES and not get_medications(profile.person):
		missing["takes_medications"] = _("Add each medicine, or answer No.")
	if not any(profile.get(name) and profile.get(phone) for name, phone in CONTACTS):
		missing["emergency_contact_name"] = _(
			"Give the name and the phone number of someone whom the camp can call."
		)
	return missing


def get_tidy_values(doctype: str, allowed: tuple[str, ...], values: dict) -> dict:
	"""*values* as Campit keeps them, for fields of *doctype* that are among *allowed*. Others are refused."""
	tidy = {}
	for name, value in values.items():
		field = frappe.get_meta(doctype).get_field(name) if name in allowed else None
		if not field or isinstance(value, dict | list):
			frappe.throw(_("The camp does not ask this. Please open the health form again."))
		if field.fieldtype == "Check":
			tidy[name] = cint(value)
			continue
		text = cstr(value).strip() or None
		if text and field.fieldtype in ("Data", "Autocomplete") and len(text) > MOST_LETTERS:
			frappe.throw(_("{0}: this is too long.").format(_(field.label)))
		if text and field.fieldtype == "Time" and not TIME.fullmatch(text):
			frappe.throw(_("Please enter a time."))
		tidy[name] = text
	return tidy


def get_family_medications(person: str) -> list[dict]:
	"""The medicines on the health form. The family changes one until the camp has it for a camp week.

	`camp_status` and `camp_week` say what the camp decided for a camp week that is not over, and never why.
	"""
	answers = get_camp_answers(person)
	return [
		{
			"medication": row.name,
			**describe(row),
			"can_edit": answers.get(row.name, {}).get("status") != ACCEPTED,
			"camp_status": answers.get(row.name, {}).get("status"),
			"camp_week": answers.get(row.name, {}).get("title"),
		}
		for row in get_medications(person, ["name", *MEDICATION_FIELDS])
	]


def describe(medication: CmpMedication | frappe._dict) -> dict:
	"""What a family types about a medicine, as the web app gets it."""
	values = {field: medication.get(field) or None for field in MEDICATION_FIELDS}
	time = medication.other_time
	values["other_time"] = None if time in (None, "") else get_time(time).strftime("%H:%M")
	if not medication.is_prn:
		values["prn_instructions"] = None
	return values


def check_is_with_family(row: dict | None) -> None:
	if not row or not row["can_edit"]:
		frappe.throw(_("The camp has this medicine already. Please call the camp."))


def get_medication_names() -> list[str]:
	"""What the user has typed before, for themselves and their children, to choose from."""
	return frappe.get_all(
		MEDICATION,
		filters={"person": ("in", [get_own_person(), *get_editable_children(frappe.session.user)])},
		pluck="medication_name",
		distinct=True,
		order_by="medication_name",
	)


def get_children_with_contacts(person: str) -> list[dict]:
	"""The other children of the user from whom `copy_from` can take the contacts."""
	children = [child for child in get_editable_children(frappe.session.user) if child != person]
	return frappe.get_all(
		PROFILE,
		filters={"person": ("in", children), "emergency_contact_phone": ("is", "set")},
		fields=["person", "person.first_name as first_name"],
		order_by="creation",
	)


def check_is_document(field: str) -> None:
	if field not in DOCUMENTS:
		frappe.throw(_("The camp does not ask this. Please open the health form again."))


def get_document(profile: CmpHealthProfile, field: str) -> Document | None:
	"""The File of the document *field*."""
	filters = {
		"file_url": profile.get(field),
		"attached_to_doctype": PROFILE,
		"attached_to_name": profile.name,
	}
	name = filters["file_url"] and frappe.db.get_value("File", filters, "name")
	return frappe.get_doc("File", name) if name else None


def delete_file(file: Document | None) -> None:
	if file:
		frappe.delete_doc("File", file.name, ignore_permissions=True, delete_permanently=True)
