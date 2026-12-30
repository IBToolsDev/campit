# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright==1.63.0", "pillow"]
# ///
"""Take the pictures of the manual.

Each ManualShot is one picture in manual/, cropped to the part of the screen that the text talks about.
Every picture is taken in both themes, and the reader sees the one that matches theirs. The wiki makes
every picture public, so run this only on a site that holds just the sample data, never on a real camp.
The pictures of money/ need Payments on Online there, and a gateway, which can be one without keys.

    uvx --from playwright==1.63.0 playwright install chromium     # once
    uv run docs/screenshots.py --url http://<site>:8000 --password <password>
    uv run docs/screenshots.py camp --url ... --password ...      # the pictures of one manual
    uv run docs/screenshots.py camp/home --url ... --password ... # one picture
    python docs/screenshots.py --stale <changed files>            # the pictures to look at again

The users of MANUAL_SHOTS are sample logins, which have no password: set --password for each of them and for
Administrator first. Guest signs in as nobody.

In every picture the camp is Pine Lake Camp with the phone number +1 555 010 0100: set both in the camp settings.
Onboarding is on in the System Settings for camp/get-ready, and off for camp/office-pages. Staff Applications is on
in the camp settings for staff/apply.

The pictures go to campit/public/manual/<folder>/<picture>-<light|dark>.webp. A picture keeps its file
name when it is taken again: the wiki and the desk notice that its content changed. --stale names the
pictures whose screen a change touches: the pre-commit hook and the manual-pictures workflow run it.
"""

import argparse
import glob
import io
import os
from collections.abc import Callable
from dataclasses import dataclass

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PICTURES = os.path.join(APP_ROOT, "campit", "public", "manual")

# The files that change what a screen looks like.
SCREEN_FILES = (".json", ".js", ".ts", ".vue", ".html", ".css")
THEMES = ("light", "dark")
WIDE = 1280
PHONE = 390
# Page around the parts of a picture, in CSS pixels.
PADDING = 8

# The pages under /camp that are not the Vue app.
PUBLIC_PAGES = ("/camp/sign-in", "/camp/inquire", "/camp_offline")
# The sample logins (campit/setup/sample_data.py), and the records that a fresh sample camp numbers first.
DIRECTOR = "deborah.ephraim@campit.example.com"
NURSE = "luke.antioch@campit.example.com"
COUNSELOR = "timothy.lystra@campit.example.com"
PARENT = "jochebed.goshen@campit.example.com"
GATE = "nehemiah.susa@campit.example.com"  # needs the staff checks that all staff need
GOSHEN_HOUSEHOLD = "/desk/cmp-household/CHH-0001"
ISHMAEL = "/desk/cmp-person/CPER-0028"  # a child in two households
JUNIOR_WEEK = "/desk/cmp-session/CSES-0001"
ADVENTURE_WEEK = "/desk/cmp-session/CSES-0009"  # runs now, and comes after the two of last season
MIRIAMS_REGISTRATION = "/desk/cmp-registration/CREG-000001"  # must sign one waiver again
MARKS_HEALTH_FORM = "/desk/cmp-health-profile/CHPR-0004"  # waits for the nurse
MARTHAS_APPLICATION = "/desk/cmp-form-response/CFRM-00004"  # one of two referees has answered

# What the cabins take turns at, one for each cabin or more.
ACTIVITIES = (
	"Archery",
	"Canoeing",
	"Crafts",
	"Climbing Wall",
	"Nature Walk",
	"Soccer",
	"Fishing",
	"Pottery",
	"Zip Line",
	"Drama",
	"Woodworking",
	"Gaga Ball",
)

# The desk opens its Getting Started panel for a new login, and a form has a side panel that the text
# does not talk about.
STYLE = ".onb-panel, .layout-side-section, .sidebar-edge { display: none !important; }"
# What Frappe puts on a page of the printer.
PAPER = ".print-format"


@dataclass
class ManualShot:
	"""A picture for a manual page: the box around the parts of a screen that the text talks about."""

	name: str  # <folder>/<picture>, such as camp/home
	path: str
	parts: tuple[str, ...]  # Playwright selectors; every element that one matches is in the picture
	prepare: Callable | None = None
	user: str = "Administrator"  # signs in with --password; Guest is nobody
	width: int = WIDE  # PHONE for a phone
	height: int = 900  # the window, which also cuts a part that runs further down

	def get_image_path(self, theme: str) -> str:
		return os.path.join(PICTURES, f"{self.name}-{theme}.webp")

	@property
	def screen_folders(self) -> list[str]:
		"""The folders, from the app root, whose files draw the screen of the picture."""
		if self.path.startswith(PUBLIC_PAGES):
			return [os.path.join("campit", "www"), os.path.join("campit", "templates", "camp")]
		if self.path.startswith("/printview"):
			folder = self.path.rpartition("format=")[2].lower().replace("%20", "_")
			papers = glob.glob(os.path.join(APP_ROOT, "campit", "*", "print_format", folder))
			return [
				os.path.join("campit", "templates", "prints"),
				*(os.path.relpath(path, APP_ROOT) for path in papers),
			]
		route = self.path.split("?")[0].strip("/").split("/")
		if route[0] == "camp":
			return [os.path.join("frontend", "src")]
		if route[0] != "desk" or len(route) < 2:
			return []
		if route[1] == "user":
			# Frappe's form, which the picture takes for Campit's role profiles.
			return [os.path.join("campit", "roles.py")]
		kinds, name = (
			(("report",), route[2])
			if route[1] == "query-report"
			else (("doctype", "page", "workspace"), route[1])
		)
		folder = name.lower().replace("%20", "_").replace(" ", "_").replace("-", "_")
		return sorted(
			os.path.relpath(path, APP_ROOT)
			for kind in kinds
			for path in glob.glob(os.path.join(APP_ROOT, "campit", "*", kind, folder))
		)


def choose_nurse_profile(page) -> None:
	"""Show a role profile on the user, without saving it."""
	page.evaluate(
		"""() => {
			cur_frm.add_child("role_profiles", { role_profile: "Camp Nurse" });
			cur_frm.refresh_field("role_profiles");
		}"""
	)


def open_review(page) -> None:
	"""Open the review of a health form and type a note, without saving it."""
	page.get_by_role("button", name="Reviewed", exact=True).click()
	note = page.locator(".modal.show [data-fieldname='staff_note'] textarea")
	note.fill("Keep him away from the flower beds. After a sting, call the nurse at once.")
	note.blur()


def choose_staff(page) -> None:
	"""Choose a junior counselor and three camp weeks, without adding her."""
	page.get_by_role("button", name="Add Staff", exact=True).click()
	dialog = page.locator(".modal.show")
	dialog.locator("[data-fieldname='person'] input").press_sequentially("Rebekah Haran", delay=50)
	dialog.get_by_role("option", name="Rebekah Haran").click()
	for week in ("Middle School Week", "Day Camp 1"):
		dialog.get_by_role("checkbox", name=week).check()
	dialog.get_by_text("Take Rebekah anyway").wait_for()


def open_prints(page) -> None:
	page.get_by_role("button", name="Print", exact=True).first.click()
	page.locator("text=Kitchen Sheet >> visible=true").wait_for()


def choose_people(page) -> None:
	"""Choose a sister and a brother who have no cabin, without moving them."""
	for number in (0, 1):
		page.locator(".cabin-board-waiting li label").nth(number).click()


def open_copy_season(page) -> None:
	"""Show what the copies of the camp weeks would be, without making them."""
	page.get_by_role("button", name="Copy Season", exact=True).click()
	dialog = page.locator(".modal.show")
	dialog.get_by_text("Copied Already").wait_for()
	# The dialog opens with last season, which the sample camp has copied. The newest season is the first one.
	dialog.locator("[data-fieldname='season'] select").select_option(index=0)
	dialog.get_by_text("Look at the").wait_for()


def show_rotation(page) -> None:
	"""Let the cabins take turns at the activities, without saving it."""
	page.locator(".section-head:has-text('Schedule')").click()
	page.get_by_role("button", name="Fill Rotation", exact=True).click()
	activities = page.locator(".modal.show [data-fieldname='activities'] textarea")
	activities.fill("\n".join(ACTIVITIES))
	page.get_by_role("button", name="Show Result", exact=True).click()
	page.locator(".modal.show table.table-bordered").wait_for()


def give_as_needed(page) -> None:
	"""Choose a medicine of the camp for a camper whose family wants a call first."""
	page.get_by_label("Find a camper").fill("Dinah Israel")
	page.locator("main li button").first.tap()
	page.get_by_text("In the last 24 hours").wait_for()
	page.get_by_role("dialog").get_by_role("radio").last.check()


def write_visit(page) -> None:
	"""Type what is wrong with the first camper, without saving it."""
	page.get_by_role("button", name="New Visit").tap()
	page.get_by_label("Find a camper").fill("a")
	page.get_by_role("dialog").locator("li button").first.tap()
	wrong = page.get_by_label("What is wrong?")
	wrong.fill("Fell off the swing. The left knee hurts, and the skin is scraped.")
	wrong.blur()


def tap_faces(page, missing: int) -> None:
	"""Tap each camper of the headcount but the last *missing* ones."""
	page.get_by_text("Tap each camper you see.").wait_for()
	for box in page.get_by_role("checkbox").all()[:-missing]:
		box.tap()


def count_campers(page) -> None:
	tap_faces(page, 2)


def report_missing(page) -> None:
	"""Open Report Missing for the last camper, without telling anyone."""
	tap_faces(page, 1)
	page.get_by_role("button", name="Report Missing").tap()
	page.get_by_text("Who is missing?").wait_for()


def write_report(page) -> None:
	"""Report a scraped knee, without sending it."""
	page.get_by_role("radio", name="Injury").tap()
	page.get_by_role("radio", name="Minor").tap()
	page.get_by_role("button", name="Add Someone").tap()
	page.get_by_role("dialog").locator("li button").first.tap()
	happened = page.get_by_label("What happened?")
	happened.fill("He slipped on the wet steps of the dining hall and scraped his knee.")
	happened.blur()
	page.locator("main h1").scroll_into_view_if_needed()


def write_invitation(page) -> None:
	"""Save a message to the families of last season with the words that it starts with."""
	form = page.locator(".form-layout:visible")
	form.locator("[data-fieldname='send_to'] select").select_option("Returning Families")
	form.locator("[data-fieldname='message']").get_by_role("link", name="Register again").wait_for()
	page.get_by_role("button", name="Save", exact=True).click()
	audience = form.locator(".frappe-control[data-fieldname='who_gets_it']")
	audience.get_by_text("Left out").wait_for()
	audience.evaluate("part => part.scrollIntoView({block: 'center'})")


def choose_weeks(page) -> None:
	"""Go on with a child to the camp weeks that fit her, and pick one."""
	page.get_by_role("checkbox", name="Miriam Goshen").check()
	page.get_by_role("button", name="Continue").click()
	page.get_by_role("checkbox", name="Day Camp 1").check()


def go_to_review(page) -> None:
	"""Go on with two children to the last step, where the price of a day camp and a discount are added up."""
	children = ("Miriam", "Aaron")
	for child in children:
		page.get_by_role("checkbox", name=child).check()
	page.get_by_role("button", name="Continue").click()
	for child in children:
		page.get_by_role("group", name=child).get_by_role("checkbox", name="Day Camp 1").check()
	page.get_by_role("button", name="Continue").click()
	for child in children:
		page.get_by_role("heading", name=f"Questions for {child}").wait_for()
		page.get_by_role("combobox", name="Shirt size").click()
		page.get_by_role("option", name="Youth Medium").click()
		page.get_by_role("button", name="Continue").click()
	page.get_by_text("Total", exact=True).scroll_into_view_if_needed()


def show_pass(page) -> None:
	page.get_by_role("link", name="Show pass").first.click()
	page.get_by_role("img", name="The pass of").wait_for()


def open_health_form(page) -> None:
	page.get_by_role("link", name="Health form").first.click()
	page.get_by_role("group", name="Any allergies?").wait_for()


def show_example_address(page) -> None:
	"""Show the link of a group without the address of the site that the picture is taken on."""
	page.get_by_text("/camp/join/").evaluate(
		"link => { link.textContent = link.textContent.replace(location.origin, 'https://camp.example.com') }"
	)


def search_gate(name: str, adult: str | None = None) -> Callable:
	"""Search for a family at the gate, and tap the *adult* who takes the children home."""

	def search(page) -> None:
		page.get_by_role("search").get_by_role("textbox").fill(name)
		page.get_by_text("Found: 1").wait_for()
		if adult:
			page.get_by_role("radio", name=adult).check()

	return search


def open_result(page) -> None:
	"""Open the newest urgent message, and what became of it."""
	page.locator("section").get_by_role("link").first.tap()
	page.get_by_text("It reached").wait_for()


def open_decision(page) -> None:
	"""Choose what a camper decided and type a note, without saving it."""
	page.get_by_role("link", name="Matthew Capernaum").tap()
	page.get_by_role("button", name="Record a Decision").tap()
	page.get_by_role("radio", name="Salvation").check()
	notes = page.get_by_label("Notes")
	notes.fill("After the campfire. He would like to talk about it again.")
	notes.blur()


def show_section(label: str) -> Callable:
	"""Scroll a form so that the section called *label* is at the top of the window."""

	def scroll(page) -> None:
		page.locator(f".form-section:has(.section-head:text-is('{label}'))").evaluate(
			"section => section.scrollIntoView()"
		)

	return scroll


def get_print_path(print_format: str) -> str:
	"""The paper of *print_format* for the camp week that runs now."""
	name = ADVENTURE_WEEK.rpartition("/")[2]
	return f"/printview?doctype=Cmp%20Session&name={name}&format={print_format.replace(' ', '%20')}"


def section(label: str) -> str:
	return f".form-section:has(.section-head:text-is('{label}'))"


MANUAL_SHOTS = [
	ManualShot("camp/home", "/camp", ("body",), user=PARENT, width=PHONE, height=620),
	ManualShot(
		"camp/register",
		"/camp/register",
		("body",),
		prepare=choose_weeks,
		user=PARENT,
		width=PHONE,
		height=700,
	),
	ManualShot("camp/pass", "/camp", ("body",), prepare=show_pass, user=PARENT, width=PHONE, height=700),
	ManualShot("camp/pickup-list", "/camp/family", ("#pickup",), user=PARENT, width=PHONE, height=1600),
	# Miriam's card alone: the card of Aaron, who is at camp, comes first.
	ManualShot(
		"camp/forms",
		"/camp/forms",
		("section:has(h2:text-is('Miriam'))",),
		user=PARENT,
		width=PHONE,
		height=1400,
	),
	ManualShot(
		"camp/group",
		"/camp/group",
		("body",),
		prepare=show_example_address,
		user=PARENT,
		width=PHONE,
		height=760,
	),
	ManualShot(
		"money/review",
		"/camp/register",
		("body",),
		prepare=go_to_review,
		user=PARENT,
		width=PHONE,
		height=800,
	),
	ManualShot("money/account", "/camp/account", ("body",), user=PARENT, width=PHONE, height=700),
	ManualShot("camp/inquire", "/camp/inquire", ("body",), user="Guest", width=PHONE, height=700),
	ManualShot("camp/sign-in", "/camp/sign-in", ("body",), user="Guest", width=PHONE, height=640),
	ManualShot("camp/no-connection", "/camp_offline", ("body",), user="Guest", width=PHONE, height=560),
	ManualShot("camp/office-pages", "/desk/camp", ("body",), user=DIRECTOR, width=1024, height=620),
	ManualShot("camp/get-ready", "/desk/camp", (".onboarding-widget-box",), user=DIRECTOR),
	ManualShot("camp/security", "/desk/camp-setup", (".camp-setup-security",), height=1400),
	ManualShot("camp/sample-data", "/desk/camp-setup", (".camp-setup-sample",), height=2200),
	ManualShot(
		"camp/switches",
		"/desk/cmp-settings",
		(section("Switches"),),
		user=DIRECTOR,
		height=1400,
	),
	ManualShot(
		"camp/household",
		GOSHEN_HOUSEHOLD,
		(".frappe-control[data-fieldname='members']",),
		user=DIRECTOR,
	),
	ManualShot(
		"camp/cabin-board",
		"/desk/camp-cabin-board",
		("body",),
		prepare=choose_people,
		user=DIRECTOR,
		width=1180,
		height=820,
	),
	ManualShot(
		"camp/copy-season",
		"/desk/cmp-session",
		("body",),
		prepare=open_copy_season,
		user=DIRECTOR,
		width=1024,
		height=940,
	),
	ManualShot(
		"camp/rotation",
		JUNIOR_WEEK,
		("body",),
		prepare=show_rotation,
		user=DIRECTOR,
		height=760,
	),
	ManualShot(
		"camp/print-menu",
		ADVENTURE_WEEK,
		("body",),
		prepare=open_prints,
		user=DIRECTOR,
		width=1024,
		height=420,
	),
	ManualShot(
		"camp/kitchen-sheet",
		get_print_path("Camp Kitchen Sheet"),
		(PAPER,),
		user=DIRECTOR,
		width=860,
		height=680,
	),
	ManualShot(
		"camp/cabin-roster",
		get_print_path("Camp Cabin Roster"),
		(PAPER,),
		user=DIRECTOR,
		width=860,
		height=760,
	),
	ManualShot(
		"camp/decision",
		"/camp/staff/cabin",
		("body",),
		prepare=open_decision,
		user=COUNSELOR,
		width=PHONE,
		height=844,
	),
	ManualShot("camp/schedule", "/camp/staff/schedule", ("body",), user=COUNSELOR, width=PHONE, height=760),
	# Today with three red lines, on a camp with 60 campers, and then on the same camp when nothing is wrong.
	ManualShot("camp/today", "/camp/staff/today", ("body",), user=DIRECTOR, width=PHONE, height=1290),
	ManualShot("camp/today-quiet", "/camp/staff/today", ("body",), user=DIRECTOR, width=PHONE, height=700),
	# An urgent message has left, with an email account and a text service that take everything.
	ManualShot(
		"camp/urgent-result",
		"/camp/staff/message",
		("body",),
		prepare=open_result,
		user=DIRECTOR,
		width=PHONE,
		height=900,
	),
	ManualShot("camp/before-camp", MIRIAMS_REGISTRATION, (section("Before Camp"),), user=DIRECTOR),
	ManualShot("camp/households", "/desk/cmp-household", (".frappe-list",), user=DIRECTOR, height=600),
	ManualShot(
		"camp/season-close",
		"/desk/query-report/Camp%20Season%20Close",
		(".page-head:visible", ".datatable"),
		user=DIRECTOR,
	),
	ManualShot(
		"camp/returning-families",
		"/desk/cmp-message/new",
		(".frappe-control[data-fieldname='who_gets_it']",),
		prepare=write_invitation,
		user=DIRECTOR,
	),
	ManualShot(
		"camp/school-and-photos",
		ISHMAEL,
		(section("School"), section("Camp")),
		prepare=show_section("School"),
		user=DIRECTOR,
	),
	ManualShot(
		"camp/role-profile",
		f"/desk/user/{NURSE}#roles_permissions_tab",
		(".frappe-control[data-fieldname='role_profiles']",),
		prepare=choose_nurse_profile,
	),
	ManualShot(
		"health/family",
		"/camp/forms",
		("body",),
		prepare=open_health_form,
		user=PARENT,
		width=PHONE,
		height=700,
	),
	ManualShot(
		"health/review",
		MARKS_HEALTH_FORM,
		("body",),
		prepare=open_review,
		user=NURSE,
		height=760,
	),
	ManualShot("health/day", "/desk/camp-health", ("body",), user=NURSE, width=1024, height=620),
	ManualShot(
		"health/mar-sheet", get_print_path("Camp MAR Sheet"), (PAPER,), user=NURSE, width=860, height=700
	),
	ManualShot(
		"health/arrivals",
		"/camp/staff/arrivals",
		("body",),
		user=NURSE,
		width=PHONE,
		height=844,
	),
	ManualShot("health/med-pass", "/camp/staff/med-pass", ("body",), user=NURSE, width=PHONE, height=1180),
	ManualShot(
		"health/as-needed",
		"/camp/staff/as-needed",
		("body",),
		prepare=give_as_needed,
		user=NURSE,
		width=PHONE,
		height=1180,
	),
	ManualShot(
		"health/visit",
		"/camp/staff/visits",
		("body",),
		prepare=write_visit,
		user=NURSE,
		width=PHONE,
		height=844,
	),
	ManualShot(
		"staff/check-type",
		"/desk/cmp-background-check-type/First%20Aid%20and%20CPR",
		(".form-section:has([data-fieldname='positions'])",),
		user=DIRECTOR,
	),
	ManualShot("staff/screen", "/camp/serve", ("body",), user=COUNSELOR, width=PHONE, height=780),
	ManualShot(
		"staff/clearance",
		"/desk/query-report/Camp%20Staff%20Clearance",
		(".report-wrapper",),
		user=DIRECTOR,
		height=500,
	),
	ManualShot(
		"staff/referees",
		MARTHAS_APPLICATION,
		(".form-dashboard-section:has(.campit-referees)",),
		user=DIRECTOR,
	),
	ManualShot("staff/apply", "/camp/serve/apply", ("body",), user=PARENT, width=PHONE, height=700),
	ManualShot(
		"staff/add-staff",
		JUNIOR_WEEK,
		("body",),
		prepare=choose_staff,
		user=DIRECTOR,
		width=1024,
		height=820,
	),
	# A camp week that began today, with the children of three sample families. The Kadesh family and Mark are at camp.
	ManualShot(
		"staff/arrive",
		"/camp/staff/arrive",
		("body",),
		prepare=search_gate("Ramah"),
		user=GATE,
		width=PHONE,
		height=900,
	),
	ManualShot(
		"staff/depart",
		"/camp/staff/depart",
		("body",),
		prepare=search_gate("Kadesh", adult="Caleb Kadesh"),
		user=GATE,
		width=PHONE,
		height=900,
	),
	ManualShot(
		"staff/red-stop",
		"/camp/staff/depart",
		("body",),
		prepare=search_gate("Mark"),
		user=GATE,
		width=PHONE,
		height=900,
	),
	ManualShot("staff/cabin", "/camp/staff/cabin", ("body",), user=COUNSELOR, width=PHONE, height=1180),
	ManualShot(
		"staff/headcount",
		"/camp/staff/headcount",
		("body",),
		prepare=count_campers,
		user=COUNSELOR,
		width=PHONE,
		height=844,
	),
	ManualShot(
		"staff/report-missing",
		"/camp/staff/headcount",
		("body",),
		prepare=report_missing,
		user=COUNSELOR,
		width=PHONE,
		height=844,
	),
	ManualShot(
		"staff/report",
		"/camp/staff/report",
		("body",),
		prepare=write_report,
		user=COUNSELOR,
		width=PHONE,
		height=1180,
	),
]


def capture(base_url: str, password: str, shots: list[ManualShot]) -> None:
	from playwright.sync_api import sync_playwright

	with sync_playwright() as playwright:
		browser = playwright.chromium.launch()
		for shot in shots:
			for theme in THEMES:
				take(browser, base_url, password, shot, theme)
		browser.close()


def take(browser, base_url: str, password: str, shot: ManualShot, theme: str) -> None:
	context = browser.new_context(
		base_url=base_url,
		color_scheme=theme,
		viewport={"width": shot.width, "height": shot.height},
		# The office pages show a picture at its own width, so a phone at two pixels a point would fill the page.
		device_scale_factor=1 if shot.width == PHONE else 2,
		is_mobile=shot.width == PHONE,
		has_touch=shot.width == PHONE,
	)
	page = context.new_page()
	if shot.user != "Guest":
		log_in(page, shot.user, password)
	open_screen(page, shot, theme)
	png = page.screenshot(clip=get_clip(page, shot), animations="disabled", caret="hide")
	save(png, shot.get_image_path(theme))
	context.close()


def log_in(page, user: str, password: str) -> None:
	response = page.request.post("/api/method/login", form={"usr": user, "pwd": password})
	if not response.ok:
		raise SystemExit(f"Could not log in as {user} ({response.status})")


def open_screen(page, shot: ManualShot, theme: str) -> None:
	"""Open the page and wait for its parts. The desk never goes network idle."""
	page.goto(shot.path, wait_until="domcontentloaded")
	page.locator(shot.parts[0]).first.wait_for()
	page.wait_for_timeout(2000)
	page.add_style_tag(content=STYLE)
	if shot.prepare:
		shot.prepare(page)
	# The desk has its own theme switch; the web app follows the color scheme.
	page.evaluate(
		"""theme => {
			document.documentElement.setAttribute("data-theme-mode", theme);
			document.documentElement.setAttribute("data-theme", theme);
		}""",
		theme,
	)
	page.evaluate("document.fonts.ready")
	page.wait_for_timeout(500)


def get_clip(page, shot: ManualShot) -> dict:
	"""The box around every element that the parts of *shot* match, inside the window."""
	boxes = [element.bounding_box() for selector in shot.parts for element in page.locator(selector).all()]
	boxes = [box for box in boxes if box and box["width"] and box["height"]]
	if not boxes:
		raise SystemExit(f"{shot.name}: nothing on {shot.path} matches {shot.parts}")
	left = max(min(box["x"] for box in boxes) - PADDING, 0)
	top = max(min(box["y"] for box in boxes) - PADDING, 0)
	right = min(max(box["x"] + box["width"] for box in boxes) + PADDING, shot.width)
	bottom = min(max(box["y"] + box["height"] for box in boxes) + PADDING, shot.height)
	return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def save(png: bytes, path: str) -> None:
	from PIL import Image

	os.makedirs(os.path.dirname(path), exist_ok=True)
	Image.open(io.BytesIO(png)).save(path, quality=85, method=6)
	print(f"Saved {os.path.relpath(path, APP_ROOT)}")


def get_stale_shots(paths: list[str]) -> list[ManualShot]:
	"""The pictures whose screen a change to *paths* (from the app root) may have changed."""
	changed = [os.path.normpath(path) for path in paths if path.endswith(SCREEN_FILES)]
	return [
		shot
		for shot in MANUAL_SHOTS
		if any(path.startswith(folder + os.sep) for folder in shot.screen_folders for path in changed)
	]


def print_stale_shots(paths: list[str]) -> None:
	"""Name each picture to look at again. On GitHub, each one is a warning on the pull request."""
	shots = get_stale_shots(paths)
	if not shots:
		return
	names = " ".join(shot.name for shot in shots)
	if os.environ.get("GITHUB_ACTIONS"):
		for shot in shots:
			print(
				f"::warning title=Manual picture::{shot.name} may show an old screen. "
				"Look at it, and take it again if it changed."
			)
	print(f"These manual pictures show a screen that this change touches: {names}")
	print(f"Look at each one, and take it again if the screen changed: uv run docs/screenshots.py {names}")


def main() -> None:
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("names", nargs="*", help="manuals or pictures to take (default: all)")
	parser.add_argument("--url", help="site to photograph, one that holds only the sample data")
	parser.add_argument("--password", help="password of the users in MANUAL_SHOTS")
	parser.add_argument(
		"--stale", action="store_true", help="name the pictures that the changed files given may make old"
	)
	args = parser.parse_args()
	if args.stale:
		print_stale_shots(args.names)
		return
	if not (args.url and args.password):
		parser.error("give --url and --password")
	names = set(args.names)
	shots = [s for s in MANUAL_SHOTS if not names or {s.name, s.name.split("/")[0]} & names]
	if not shots:
		parser.error(f"unknown pictures: {', '.join(sorted(names))}")
	capture(args.url, args.password, shots)


if __name__ == "__main__":
	main()
