# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Security card of camp-setup: the site's own settings that decide who gets to the data of campers.

They affect every app on the site, so CampIT shows them, in the order to set them, and changes none. An app
that someone connects acts with that person's roles, so the card warns before anyone connects an AI app.
"""

import frappe
from frappe import _
from frappe.utils import cint

from campit.roles import APP_ROLES, DESK_ROLES
from campit.setup.demo import is_held_back

OK, NOTE, WARNING, DANGER = "ok", "note", "warning", "danger"
SETTING = "/desk/system-settings?scroll_to="


@frappe.whitelist(methods=["GET"])
def get_security() -> list[dict]:
	"""A line for each setting: title, state, status, text, and its link for a System Manager.

	The line of an email account that works also has can_test, for a test email.
	"""
	frappe.only_for(("Camp Manager", "System Manager"))
	has_two_factor = bool(cint(frappe.get_system_settings("enable_two_factor_auth")))
	lines = [
		get_email_line(),
		get_two_factor_line(has_two_factor),
		get_email_link_line(has_two_factor),
		get_mcp_line(),
		get_registration_line(),
		get_api_key_line(),
	]
	can_change = "System Manager" in frappe.get_roles()
	return [{**line, "link": line["link"] if can_change else None} for line in lines]


@frappe.whitelist(methods=["POST"])
def send_test_email() -> str:
	"""Send the user an email now, so that a problem with the email account shows here. Returns the address."""
	frappe.only_for(("Camp Manager", "System Manager"))
	address = frappe.db.get_value("User", frappe.session.user, "email")
	# Frappe would mark it Sent, though nothing goes out.
	if is_held_back(address):
		frappe.throw(_("This site sends no email to a demo or sample login."))
	queued = frappe.sendmail(
		recipients=[address], subject=_("Test email from CampIT"), message=_("Your camp can send email.")
	)
	if queued:
		# Not sendmail's own `now`: that sends after this request, when an error no longer reaches the user.
		queued.send()
	# Frappe says nothing when the email of the site is paused, or when the user has unsubscribed.
	if not queued or frappe.db.get_value("Email Queue", queued.name, "status") != "Sent":
		frappe.throw(_("This site sends you no email right now. Ask your system manager."))
	return address


def get_line(title: str, link: str, state: str, status: str, text: str) -> dict:
	return {"title": title, "link": link, "state": state, "status": status, "text": text}


def get_email_line() -> dict:
	title, link = _("Email account"), "/desk/email-account"
	default_account = {"enable_outgoing": 1, "default_outgoing": 1}
	if frappe.db.exists("Email Account", default_account) or frappe.conf.get("mail_server"):
		text = _("Every app on this site sends its email from it. Send yourself a test email.")
		return {**get_line(title, link, OK, _("Ready"), text), "can_test": True}
	text = _(
		"Every app on this site needs one to send email. Add it first, because the first two-factor sign-in sends an email."
	)
	return get_line(title, link, WARNING, _("Missing"), text)


def get_two_factor_line(has_two_factor: bool) -> dict:
	title, link = _("Two-factor sign-in"), SETTING + "enable_two_factor_auth"
	if not has_two_factor:
		text = _(
			"In every app on this site, a stolen password is enough to sign in. Turn it on when the email account works."
		)
		return get_line(title, link, WARNING, _("Off"), text)
	# Frappe marks the role All when someone turns two-factor on.
	if frappe.db.get_value("Role", "All", "two_factor_auth"):
		text = _(
			"Each user needs a code in every app on this site, families too. Untick Two Factor Authentication on the role All."
		)
		return get_line(title, "/desk/role/All", WARNING, _("On for everyone"), text)
	text = _("Office users need a password and a code to open every app on this site.")
	return get_line(title, link, OK, _("On"), text)


def get_email_link_line(has_two_factor: bool) -> dict:
	title, link = _("Login with email link"), SETTING + "login_with_email_link"
	if not cint(frappe.get_system_settings("login_with_email_link")):
		text = _("In every app on this site, a link in an email signs nobody in.")
		return get_line(title, link, OK, _("Off"), text)
	if has_two_factor:
		text = _("The link opens every app on this site without the two-factor code. Turn it off.")
		return get_line(title, link, DANGER, _("On"), text)
	text = _(
		"The link opens every app on this site without a password. Turn it off when you turn on two-factor."
	)
	return get_line(title, link, NOTE, _("On"), text)


def get_mcp_line() -> dict:
	title, link = _("AI apps (Enable MCP)"), SETTING + "enable_mcp"
	if not cint(frappe.get_system_settings("enable_mcp")):
		text = _("This way into every app on this site is closed to AI apps.")
		return get_line(title, link, OK, _("Off"), text)
	text = _(
		"An AI app sees what the person who connects it sees, in every app on this site. A nurse's AI app sees children's health data. Turn it off unless your camp needs it."
	)
	return get_line(title, link, WARNING, _("On"), text)


def get_registration_line() -> dict:
	field = "enable_dynamic_client_registration"
	title, link = _("Apps that add themselves (OAuth)"), f"/desk/oauth-settings?scroll_to={field}"
	if not cint(frappe.db.get_single_value("OAuth Settings", field)):
		text = _("Only a system manager can add an app that asks users for access to every app on this site.")
		return get_line(title, link, OK, _("Off"), text)
	text = _(
		"Any app can add itself, then ask users for access to every app on this site. Turn it off unless an app must add itself."
	)
	return get_line(title, link, WARNING, _("On"), text)


def get_api_key_line() -> dict:
	title, link = _("API keys of camp users"), '/desk/user?api_key=["is","set"]'
	names = get_users_with_api_key()
	if not names:
		text = _("Nobody has one. A key opens every app on this site as its user, without a code.")
		return get_line(title, link, OK, _("None"), text)
	text = _("A key opens every app on this site as its user, without a code. These users have one: {0}.")
	return get_line(title, link, WARNING, str(len(names)), text.format(", ".join(names)))


def get_users_with_api_key() -> list[str]:
	"""The full names of the enabled users who have a Camp role and an API key."""
	has_role = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "role": ("in", (*DESK_ROLES, *APP_ROLES))},
		pluck="parent",
		distinct=True,
	)
	return frappe.get_all(
		"User",
		filters={"name": ("in", has_role), "enabled": 1, "api_key": ("is", "set")},
		pluck="full_name",
		order_by="full_name",
	)
