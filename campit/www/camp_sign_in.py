# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/camp/sign-in: sign in, create an account and ask for a new password. Frappe does the sign-in itself."""

import frappe
from frappe import _

from campit.public_pages import can_send_email, get_camp_path, get_contact, open_page
from campit.setup.demo import get_logins

no_cache = 1
sitemap = 0


def get_context(context):
	context.next = get_camp_path(frappe.form_dict.get("redirect-to"))
	if frappe.session.user != "Guest":
		frappe.local.flags.redirect_location = context.next
		raise frappe.Redirect(302)

	open_page(context, _("Sign in"))
	context.demo_logins = get_logins()
	# A demo site makes no accounts and sends no email.
	allows_accounts = frappe.get_cached_doc("Cmp Settings").allow_family_accounts
	context.can_create_account = allows_accounts and not context.demo_logins
	context.can_send_email = can_send_email() and not context.demo_logins
	context.contact = get_contact()
	context.has_password_sign_in = not frappe.get_system_settings("disable_user_pass_login")
	context.has_other_sign_in = has_other_sign_in()


def has_other_sign_in() -> bool:
	"""Whether Frappe's own page has another way in: a link by email, or an account such as Google's."""
	return bool(
		frappe.get_system_settings("login_with_email_link")
		or frappe.db.exists("Social Login Key", {"enable_social_login": 1})
		or frappe.get_cached_doc("LDAP Settings").enabled
	)
