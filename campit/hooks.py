# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

app_name = "campit"
app_title = "Campit"
app_publisher = "IBTools"
app_description = "Camp management for Christian camps: registration, cabins, staff, health and check-in."
app_email = "church@meichthys.com"
app_license = "MIT-0"

# Payments is the one app that Campit needs. Never add churchit or another IBTools app here.
required_apps = ["frappe/payments"]

app_include_css = ["/assets/campit/css/desk.css"]
app_include_js = ["/assets/campit/js/reports.js"]

before_install = "campit.roles.add_missing_roles"
after_install = [
	"campit.cmp_camp.doctype.cmp_settings.cmp_settings.save_defaults",
	"campit.cmp_camp.doctype.cmp_relation_type.cmp_relation_type.insert_starter_list",
	"campit.cmp_camp.doctype.cmp_communication_purpose.cmp_communication_purpose.insert_starter_purposes",
	"campit.cmp_staff.doctype.cmp_background_check_type.cmp_background_check_type.insert_starter_types",
	"campit.cmp_camp.email_templates.insert_starter_templates",
	"campit.navigation.apply_payment_mode",
]
before_migrate = ["campit.roles.add_missing_roles"]
after_migrate = [
	"campit.cmp_camp.email_templates.insert_starter_templates",
	"campit.navigation.apply_payment_mode",
]

# The Campit tile on the Apps screen. It opens the first entry of the dock that the user can open.
add_to_apps_screen = [
	{
		"name": "campit",
		"logo": "/assets/campit/images/campit-logo.svg",
		"title": app_title,
		"route": "/desk",
		"setup_wizard_text": "Let's get your camp ready. It only takes a few minutes.",
		"has_permission": "campit.navigation.has_app_permission",
	}
]

# The dialogs, the money and the prints of the office, in the forms that open them.
doctype_js = {
	"Cmp Household": ["public/js/office_dialogs.js", "public/js/office_money.js"],
	"Cmp Registration": [
		"public/js/office_dialogs.js",
		"public/js/office_money.js",
		"public/js/cabin_dialogs.js",
	],
	"Cmp Session": [
		"public/js/office_dialogs.js",
		"public/js/office_money.js",
		"public/js/cabin_dialogs.js",
		"public/js/prints.js",
	],
	"Cmp Health Profile": "public/js/prints.js",
	"Cmp Medication": "public/js/prints.js",
	"Cmp Organization": "public/js/office_money.js",
	"Cmp Payment": "public/js/office_money.js",
}
# Copy Season.
doctype_list_js = {"Cmp Session": "public/js/office_dialogs.js"}

extend_bootinfo = ["campit.navigation.extend_bootinfo"]
extend_doctype_class = {
	"Auto Email Report": "campit.sealed.CheckedReportEmail",
	"Module Onboarding": "campit.navigation.ListedRolesOnly",
}

# What the print formats of Campit call. Each one checks the user by itself, because Frappe does not.
jinja = {
	"methods": [
		"campit.cmp_money.statements.get_camp_statement",
		"campit.cmp_camp.kitchen.get_kitchen",
		"campit.cmp_camp.prints.get_camp_packet",
		"campit.cmp_camp.prints.get_camp_pickup_sheet",
		"campit.cmp_camp.prints.get_camp_roster",
		"campit.cmp_camp.prints.get_camp_schedule",
		"campit.cmp_health.sheets.get_camp_health_sheets",
		"campit.cmp_health.sheets.get_camp_mar_sheets",
	]
}

setup_wizard_requires = "/assets/campit/js/setup_wizard.js"
setup_wizard_complete = "campit.setup.wizard.setup_wizard_complete"

website_route_rules = [
	# The pages that need no sign-in (campit/public_pages.py).
	{"from_route": "/camp/sign-in", "to_route": "camp_sign_in"},
	{"from_route": "/camp/sessions", "to_route": "camp_sessions"},
	{"from_route": "/camp/sessions/<name>", "to_route": "camp_session"},
	{"from_route": "/camp/join/<code>", "to_route": "camp_join"},
	{"from_route": "/camp/inquire", "to_route": "camp_inquire"},
	{"from_route": "/camp/apply", "to_route": "camp_apply"},
	{"from_route": "/camp/reference/<key>", "to_route": "camp_reference"},
	{"from_route": "/camp/unsubscribe", "to_route": "camp_unsubscribe"},
	# The web app (frontend/) at /camp and every other path under it.
	{"from_route": "/camp", "to_route": "camp_app"},
	{"from_route": "/camp/<path:app_path>", "to_route": "camp_app"},
]
get_website_user_home_page = "campit.roles.get_home_page"

# The roles whose logins belong to Campit, for another IBTools app that adds people when they sign in.
ibt_login_roles = ["Camp User", "Camp Staff", "Camp Gate"]

# Payments replaces Frappe's save of a Web Form with an older copy that inserts any doctype that the browser
# names. The last installed app wins, so this puts Frappe's own back, also at the address of the copy.
override_whitelisted_methods = {
	"frappe.website.doctype.web_form.web_form.accept": "frappe.website.doctype.web_form.web_form.accept",
	"payments.overrides.payment_webform.accept": "frappe.website.doctype.web_form.web_form.accept",
	# Frappe counts the Connections of a form without the reader's permissions.
	"frappe.desk.notifications.get_open_count": "campit.connections.get_open_count",
	"frappe.desk.doctype.dashboard_chart.dashboard_chart.get": "campit.charts.get_chart",
	# Without the tools whose switch in Cmp Settings is off.
	"frappe.desk.desktop.get_desktop_page": "campit.navigation.get_desktop_page",
}

scheduler_events = {
	"daily": [
		"campit.cmp_camp.derived.refresh_people",
		"campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation.close_due_groups",
		"campit.cmp_staff.expiry.expire_checks",
		"campit.cmp_staff.expiry.send_expiry_reminders",
		"campit.references.send_reference_reminders",
		"campit.cmp_camp.readiness.refresh_open",
		"campit.setup.demo.reload_demo",
		"campit.cmp_money.reminders.send_balance_reminders",
	],
	"hourly": [
		"campit.checkout.reconcile_payments",
		"campit.cmp_health.med_pass.write_missed_doses",
	],
	"cron": {
		"*/5 * * * *": [
			"campit.cmp_camp.seats.refresh_waitlists",
			"campit.cmp_camp.delivery.send_due_messages",
		],
		"0 9 * * 1": ["campit.cmp_camp.forms_reminder.send_forms_reminder"],
	},
}

doc_events = {
	"*": {"validate": "campit.plain_text.keep_plain"},
	# on_change, not on_update: Frappe drops the cached settings between the two.
	"Cmp Settings": {"on_change": "campit.navigation.apply_payment_mode"},
	"Email Template": {"validate": "campit.cmp_camp.email_templates.check_template"},
	# No email to a sample address, and none from a demo site.
	"Email Queue": {"before_insert": "campit.setup.demo.hold_back_email"},
	"Error Log": {"before_insert": "campit.sealed.empty_error_log"},
	"File": {
		"before_insert": "campit.photos.refuse_public_upload",
		"validate": "campit.cmp_camp.doctype.cmp_incident.cmp_incident.refuse_file",
		"on_update": "campit.photos.keep_file",
	},
	# Each doctype of photos.PRIVATE_DOCTYPES with a field for a file. on_change, because Frappe attaches the file
	# in on_update.
	(
		"Cmp Authorized Pickup",
		"Cmp Background Check",
		"Cmp Form Response",
		"Cmp Health Profile",
		"Cmp Household",
		"Cmp Person",
		"Cmp Pickup Restriction",
	): {"on_change": "campit.photos.keep_files"},
	"Notification Log": {"before_insert": "campit.sealed.empty_notice"},
	"User": {"on_update": "campit.cmp_camp.pickup.report_new_role"},
	# What a registration still needs. The registration itself looks before each save.
	"Cmp Form Response": {
		"on_update": "campit.cmp_camp.readiness.refresh_subject",
		"after_delete": "campit.cmp_camp.readiness.refresh_subject",
	},
	("Cmp Background Check", "Cmp Health Profile"): {
		"on_update": "campit.cmp_camp.readiness.refresh_person",
		"after_delete": "campit.cmp_camp.readiness.refresh_person",
	},
	"Cmp Household": {
		"on_update": "campit.cmp_camp.readiness.refresh_household",
		"after_delete": "campit.cmp_camp.readiness.refresh_household",
	},
	"Cmp Check In": {"after_insert": "campit.cmp_health.visits.take_along"},
	("Cmp Background Check Type", "Cmp Question Set", "Cmp Session"): {
		"on_update": "campit.cmp_camp.readiness.queue_refresh",
		"after_delete": "campit.cmp_camp.readiness.queue_refresh",
	},
	"Personal Data Deletion Request": {
		"on_change": [
			"campit.accounts.forget_address",
			"campit.inquiries.forget_phone",
			"campit.cmp_camp.required_forms.forget_names",
			"campit.cmp_camp.hiring.forget_answers",
		]
	},
	# Each doctype outside Camp Money that has money fields.
	("Cmp Group Reservation", "Cmp Household", "Cmp Registration", "Cmp Session"): {
		"before_print": "campit.navigation.hide_money_in_print"
	},
}

# Who reads a confidential incident, for every list and count, and for one record.
permission_query_conditions = {
	"Cmp Incident": "campit.cmp_camp.doctype.cmp_incident.cmp_incident.get_permission_query_conditions",
	"Number Card": "campit.today.get_card_query_conditions",
}
has_permission = {
	"Cmp Incident": "campit.cmp_camp.doctype.cmp_incident.cmp_incident.has_permission",
	"Number Card": "campit.today.has_card_permission",
}

# What Frappe gives a user who asks for their data, and blanks when they ask to be forgotten. Never by owner:
# that is the office user who typed the family in.
user_data_fields = [
	{
		"doctype": "Cmp Person",
		"filter_by": "user",
		"redact_fields": [
			"first_name",
			"middle_name",
			"last_name",
			"full_name",
			"nickname",
			"birth_date",
			"primary_email",
			"primary_phone",
			"school_name",
		],
	},
	{
		"doctype": "Cmp Household",
		"filter_by": "primary_contact.user",
		"redact_fields": [
			"family_name",
			"home_church_name",
			"address_line1",
			"address_line2",
			"city",
			"state",
			"pincode",
		],
	},
	{
		"doctype": "Cmp Communication Consent",
		"filter_by": "person.user",
		"redact_fields": ["person_name", "phone", "notes"],
	},
	{
		# A guest has no account. When one with this address gets one later, these are theirs.
		"doctype": "Cmp Form Response",
		"filter_by": "email",
		"redact_fields": ["first_name", "last_name", "full_name", "email"],
	},
	{
		"doctype": "Cmp Registration",
		"filter_by": "person.user",
		"redact_fields": [
			"registrant_name",
			"email",
			"phone",
			"attendee_name",
			"title",
			"roommate_request",
			"notes",
		],
	},
	{
		# A signature stays whole, because the camp may have to show it for years. The names on other forms go in
		# required_forms.forget_names. Without any field here Frappe would replace the name in every text.
		"doctype": "Cmp Form Response",
		"filter_by": "person.user",
		"redact_fields": ["correction_note"],
	},
	{
		"doctype": "Cmp Payment",
		"filter_by": "person.user",
		"redact_fields": ["payer_name", "email", "title", "notes"],
	},
]
