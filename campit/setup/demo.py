# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The public demo site: its two switches, its sign-in without a password, its nightly reload and its mail.

A demo site has campit_demo in its site config, which only the server owner can set, and a mark in its
database, which the first reload sets on a site without records of its own. Without both, nobody signs in
without a password and nothing is deleted.
"""

from email.utils import parseaddr

import frappe
from frappe import _
from frappe.permissions import is_system_user
from frappe.rate_limiter import rate_limit
from frappe.utils import cint

from campit.cmp_camp.doctype.cmp_settings.cmp_settings import save_defaults
from campit.public_pages import APP, CALLS_FROM_ONE_PLACE, HOUR
from campit.setup import sample_data
from campit.setup.wizard import apply_setup

MARK = "campit_demo"
CAMP = {"camp_name": "Pine Lake Camp", "camp_type": "Resident Camp", "payment_mode": "Free"}


def is_demo_config() -> bool:
	return cint(frappe.conf.get("campit_demo")) == 1


def is_demo_site() -> bool:
	"""True on a demo site. The payment phase takes no real payment there."""
	return is_demo_config() and bool(cint(frappe.db.get_global(MARK)))


def get_logins() -> list[dict]:
	"""The sample logins that the sign-in page offers: none unless this is a demo site."""
	if not is_demo_site():
		return []
	users = sample_data.get_login_users()
	enabled = set(
		frappe.get_all("User", filters={"name": ("in", list(users.values())), "enabled": 1}, pluck="name")
	)
	return [
		{"login": login, "label": _(sample_data.LOGINS[login][0])}
		for login, user in users.items()
		if user in enabled
	]


# nosemgrep: guest-whitelisted-method (only a demo site offers a login)
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=CALLS_FROM_ONE_PLACE, seconds=HOUR)
def sign_in(login: str) -> str:
	"""Sign a visitor of the demo site in as one of the sample logins, and return the page to open.

	The only sign-in of CampIT without a password. It takes a key of the fixed list, never a user.
	"""
	if login not in {offered["login"] for offered in get_logins()}:
		frappe.throw(_("This sign-in works only on a demo site."), frappe.PermissionError)

	user = sample_data.get_login_users()[login]
	frappe.local.login_manager.login_as(user)
	return "/desk" if is_system_user(user) else APP


def reload_demo() -> None:
	"""Daily job: make the demo camp new again."""
	if is_demo_config():
		sample_data.start_job("campit.setup.demo.reload_now")


def reload_now() -> None:
	"""Delete the demo camp with what visitors changed, and make it again with today's dates.

	The first run takes only a site without records of its own, and then marks the database.
	"""
	if not is_demo_config():
		return
	if not is_demo_site() and sample_data.get_own_counts():
		frappe.log_error(title="CampIT demo: this site has records of its own, so nothing was deleted")
		return

	delete_uploads()
	sample_data.delete_all_data()
	# A visitor who is the director may have changed the settings.
	frappe.db.delete("Singles", {"doctype": "Cmp Settings"})
	frappe.clear_document_cache("Cmp Settings", "Cmp Settings")
	save_defaults()
	apply_setup(CAMP)
	sample_data.create_sample_data()
	frappe.db.set_global(MARK, 1)


def delete_uploads() -> None:
	"""Delete what visitors left under the shared sample logins, for the next visitor would see it."""
	# Never an empty list, which would match the records with no owner.
	owners = [*sample_data.get_login_emails().values(), *sample_data.get_login_users().values()]
	owned = {"owner": ("in", owners)}
	sample_data.delete_documents("File", {**owned, "is_folder": 0})
	for doctype in ("Data Import", "Note"):
		sample_data.delete_documents(doctype, owned)


def is_held_back(recipient: str) -> bool:
	"""Whether no email goes to *recipient*: a sample address, or anyone on a demo site."""
	return is_demo_site() or parseaddr(recipient)[1].lower().endswith(f"@{sample_data.SAMPLE_DOMAIN}")


def hold_back_email(doc, method=None) -> None:
	"""Email Queue before_insert: send nothing to a sample address, and nothing at all from a demo site.

	Frappe sends to each recipient who is not marked Sent. Mail of other apps to other addresses goes out.
	"""
	for row in doc.recipients:
		if is_held_back(row.recipient):
			row.status = "Sent"
	if doc.recipients and all(row.status == "Sent" for row in doc.recipients):
		doc.status = "Sent"
