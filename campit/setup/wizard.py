# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The answers that set up a camp: its name, its type and whether families pay.

The setup wizard asks them on one slide, and the page camp-setup where the wizard already ran. Both show the
questions of campit/public/js/setup_wizard.js.
"""

from importlib.util import find_spec

import frappe
from frappe import _
from frappe.utils import cint

from campit.payment_mode import FREE, ONLINE

SAMPLE_DATA = "campit.setup.sample_data"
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
	"""Write the *answers* and the defaults of the camp type. A second run gives the same settings.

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
	settings.camp_type = camp_type
	settings.payment_mode = answers.get("payment_mode") or FREE
	settings.payment_gateway = answers.get("payment_gateway") if settings.payment_mode == ONLINE else None
	settings.is_set_up = 1
	settings.save(ignore_permissions=True)


def setup_wizard_complete(args: dict | None) -> None:
	"""The end of the setup wizard. Another app's wizard, on a site in use, has no slide of CampIT."""
	if not args or not args.get("camp_name"):
		return
	apply_setup(args)
	if cint(args.get("add_sample_camp")):
		add_sample_camp()


@frappe.whitelist(methods=["GET"])
def get_setup() -> dict:
	"""What the questions on camp-setup start from, and whether this user may answer them."""
	frappe.only_for(("Camp Manager", "System Manager"))
	settings = frappe.get_doc("Cmp Settings")
	return {
		"is_set_up": bool(settings.is_set_up),
		"can_change": settings.has_permission("write"),
		"payment_gateways": frappe.get_all("Payment Gateway", pluck="name", order_by="name"),
		"answers": {
			fieldname: settings.get(fieldname)
			for fieldname in ("camp_name", "camp_type", "payment_mode", "payment_gateway")
			if settings.get(fieldname)
		},
	}


@frappe.whitelist(methods=["POST"])
def save_setup(answers: str | dict) -> None:
	"""Set up the camp from the page camp-setup, once: a second run would undo later changes."""
	answers = frappe.parse_json(answers)
	settings = frappe.get_doc("Cmp Settings")
	settings.check_permission("write")
	if settings.is_set_up:
		frappe.throw(_("Your camp is set up. Change it in Camp Settings."))
	apply_setup(answers)
	if cint(answers.get("add_sample_camp")):
		frappe.only_for("System Manager")
		add_sample_camp()


def add_sample_camp() -> None:
	"""Fill the site with a made-up camp in the background, once CampIT ships one (C0.19)."""
	if find_spec(SAMPLE_DATA):
		frappe.enqueue(f"{SAMPLE_DATA}.create_sample_data", queue="long", enqueue_after_commit=True)
