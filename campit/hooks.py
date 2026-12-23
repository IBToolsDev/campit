# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

app_name = "campit"
app_title = "CampIT"
app_publisher = "IBTools"
app_description = "Camp management for Christian camps: registration, cabins, staff, health and check-in."
app_email = "church@meichthys.com"
app_license = "MIT-0"

# Payments is the one app that CampIT needs. Never add churchit or another IBTools app here.
required_apps = ["frappe/payments"]

app_include_css = ["/assets/campit/css/desk.css"]

# The web app (frontend/) at /camp and every path under it.
website_route_rules = [
	{"from_route": "/camp", "to_route": "camp_app"},
	{"from_route": "/camp/<path:app_path>", "to_route": "camp_app"},
]
