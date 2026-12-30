# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The answers that set up a camp: its name, its type and whether families pay.

The setup wizard asks them on one slide, and the page camp-setup where the wizard already ran. Both show the
questions of campit/public/js/setup_wizard.js.
"""

import frappe
from frappe import _
from frappe.utils import cint

from campit.cmp_camp.seats import retry_when_busy
from campit.payment_mode import FREE, ONLINE
from campit.roles import grant_camp_access
from campit.setup.sample_data import start_job
from campit.setup.starter_forms import add_starter_forms

# Who may answer the questions. A System Manager sets up a site in use, and may have no Camp role yet.
SETUP_ROLES = ("Camp Manager", "System Manager")
PASS_TIMES = ("breakfast_time", "lunch_time", "dinner_time", "bedtime_time")


def get_presets() -> dict[str, dict]:
	"""The settings that each camp type starts with. A later phase adds its own records to apply_setup."""
	return {
		"Resident Camp": {"cabin_label": _("Cabin"), "enable_health_center": 1, "security_codes": 0},
		"Day Camp": {"cabin_label": _("Group"), "enable_health_center": 1, "security_codes": 1},
		"Family Camp": {"cabin_label": _("Lodge Room"), "enable_health_center": 0, "security_codes": 0},
		"Weekend Retreats": {"cabin_label": _("Room"), "enable_health_center": 0, "security_codes": 0},
		"Several Kinds": {"cabin_label": _("Cabin"), "enable_health_center": 1, "security_codes": 0},
	}


def apply_setup(answers: dict) -> None:
	"""Write the *answers* and the defaults of the camp type. A second run gives the same settings
	and adds no form again.

	The caller checks who may do this: the setup wizard runs as a System Manager, who has no row on Cmp Settings.
	"""
	camp_name = (answers.get("camp_name") or "").strip()
	if not camp_name:
		frappe.throw(_("Enter the name of your camp."))
	camp_type = answers.get("camp_type")
	presets = get_presets()
	if camp_type not in presets:
		frappe.throw(_("Choose the type of your camp."))

	settings = frappe.get_doc("Cmp Settings")
	settings.update(presets[camp_type])
	used_times = ("lunch_time",) if camp_type == "Day Camp" else PASS_TIMES
	for fieldname in PASS_TIMES:
		time = settings.get(fieldname) or settings.meta.get_field(fieldname).default
		settings.set(fieldname, time if fieldname in used_times else None)

	settings.camp_name = camp_name
	settings.phone = (answers.get("phone") or "").strip()
	settings.camp_type = camp_type
	settings.payment_mode = answers.get("payment_mode") or FREE
	settings.payment_gateway = answers.get("payment_gateway") if settings.payment_mode == ONLINE else None
	settings.is_set_up = 1
	settings.save(ignore_permissions=True)
	add_starter_forms()


def setup_wizard_complete(answers: dict | None) -> None:
	"""The end of the setup wizard. Another app's wizard, on a site in use, has no slide of Campit."""
	if not answers or not answers.get("camp_name"):
		return
	apply_setup(answers)
	if cint(answers.get("add_sample_camp")):
		start_job("campit.setup.sample_data.create_sample_data")


@frappe.whitelist(methods=["GET"])
def get_setup() -> dict:
	"""What the questions on camp-setup start from, and whether this user can open Camp Settings."""
	frappe.only_for(SETUP_ROLES)
	settings = frappe.get_doc("Cmp Settings")
	return {
		"is_set_up": bool(settings.is_set_up),
		# Not of the document, which puts a message on the page of a user who may not.
		"is_camp_manager": frappe.has_permission("Cmp Settings", "write"),
		"payment_gateways": frappe.get_all("Payment Gateway", pluck="name", order_by="name"),
		"answers": {
			fieldname: settings.get(fieldname)
			for fieldname in ("camp_name", "phone", "camp_type", "payment_mode", "payment_gateway")
			if settings.get(fieldname)
		},
	}


@frappe.whitelist(methods=["POST"])
def save_setup(answers: str | dict) -> None:
	"""Set up the camp from the page camp-setup, once: a second run would undo later changes."""
	frappe.only_for(SETUP_ROLES)
	answers = frappe.parse_json(answers)
	if frappe.db.get_single_value("Cmp Settings", "is_set_up"):
		frappe.throw(_("Your camp is set up. Change it in Camp Settings."))
	apply_setup(answers)
	if cint(answers.get("add_sample_camp")):
		frappe.only_for("System Manager")
		start_job("campit.setup.sample_data.create_sample_data")


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def become_camp_manager() -> None:
	"""Give a System Manager the role of the camp office, beside the roles that they have."""
	frappe.only_for("System Manager")
	grant_camp_access(frappe.session.user, "Camp Office")
