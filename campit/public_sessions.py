# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp weeks that a guest sees, at /camp/sessions and /camp/sessions/<name>: published and not over.

Nothing here tells of a camper, and the number of places left shows only when it is small. A price shows only
when families pay for camp.
"""

from datetime import date, datetime
from urllib.parse import quote

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, format_date, format_time, get_datetime, getdate, now_datetime, nowdate
from frappe.utils.response import send_private_file

from campit.cmp_camp.eligibility import is_open_for_sign_up
from campit.cmp_camp.seats import FEW_LEFT, get_spots
from campit.cmp_money.amounts import format_money, get_paying_organization, get_price
from campit.payment_mode import is_paid
from campit.public_pages import HOUR, get_sign_in_address

LIST = "/camp/sessions"
FIELDS = (
	"name",
	"title",
	"start_date",
	"end_date",
	"start_time",
	"end_time",
	"description",
	"image",
	"gender",
	"min_age",
	"max_age",
	"min_grade",
	"max_grade",
	"publish",
	"allow_sign_ups",
	"sign_ups_open_on",
	"sign_ups_close_on",
)
# A longer list gets a title for each month.
MONTHS_FROM = 7
# A browser shows these and runs nothing in them, which an SVG can.
PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
# A list asks for many pictures, and many families can share one address.
PICTURES_FROM_ONE_PLACE = 600


def get_public_sessions(**filters) -> list[frappe._dict]:
	"""The published camp weeks that are not over, the next one first."""
	return frappe.get_all(
		"Cmp Session",
		filters={**filters, "publish": 1, "end_date": (">=", nowdate())},
		fields=FIELDS,
		order_by="start_date, title",
	)


def get_list() -> list[tuple[str | None, list[dict]]]:
	"""The camp weeks for the list, as (month title, camp weeks). A short list has one group and no title."""
	sessions = get_public_sessions()
	spots = get_spots([session.name for session in sessions]) if sessions else {}
	groups: dict[str | None, list[dict]] = {}
	for session in sessions:
		month = format_date(session.start_date, "MMMM yyyy") if len(sessions) >= MONTHS_FROM else None
		groups.setdefault(month, []).append(describe(session, spots[session.name]))
	return list(groups.items())


def get_page(name: str, group: frappe._dict | None = None) -> dict | None:
	"""One camp week with what families can choose; None when guests may not see it.

	With *group* from `find_open_group`, the page is for the families of that group.
	"""
	found = get_public_sessions(name=name) if name else []
	if not found:
		return None
	session = found[0]
	spot = get_spots([session.name], group.name if group else None)[session.name]
	page = describe(session, spot)
	if page["can_register"]:
		page["state"] = get_places_left(spot)
	register = f"/camp/register?session={quote(session.name)}"
	if group:
		register += f"&join={quote(group.join_code)}"
	is_guest = frappe.session.user == "Guest"
	return {
		**page,
		"register": get_sign_in_address(register) if is_guest else register,
		"group_pays": bool(group and is_paid() and get_paying_organization(group.name)),
		"times": get_times(session),
		"genders": get_gender_places(spot),
		"selections": get_selections(session.name, spot),
		"extras": get_extras(session.name, spot),
	}


def describe(session: frappe._dict, spot: frappe._dict) -> dict:
	"""What the list and the page both show of a camp week."""
	can_register = is_open_for_sign_up(session.name)
	return {
		"title": session.title,
		"address": f"{LIST}/{quote(session.name)}",
		"dates": get_dates(session.start_date, session.end_date),
		"who": get_who(session),
		"description": (session.description or "").strip(),
		"picture": get_picture_address(session),
		"can_register": can_register,
		"state": get_state(session, spot, can_register),
		"price": describe_price(session.name),
	}


def describe_price(session: str) -> str | None:
	"""Such as "$300.00", or "From $250.00" when it depends on who comes. None when no family pays for camp."""
	if not is_paid():
		return None
	doc = frappe.get_cached_doc("Cmp Session", session)
	prices = {get_price(row, doc) for row in doc.selections if not row.is_staff}
	if not any(prices):
		return _("Free")
	lowest = format_money(min(prices))
	return lowest if len(prices) == 1 else _("From {0}").format(lowest)


def describe_row_price(row: frappe._dict, session: str) -> str | None:
	"""The price beside a selection or an extra, or None for one that costs nothing."""
	price = get_price(row, frappe.get_cached_doc("Cmp Session", session)) if is_paid() else 0
	return format_money(price) if price else None


def get_dates(start: date, end: date) -> str:
	first, last = format_date(start, "medium"), format_date(end, "medium")
	return first if first == last else _("{0} to {1}").format(first, last)


def get_times(session: frappe._dict) -> list[str]:
	return [
		text.format(format_time(time, "short"))
		for text, time in ((_("Arrive at {0}"), session.start_time), (_("Leave at {0}"), session.end_time))
		if time
	]


def get_who(session: frappe._dict) -> str:
	"""Who may come, such as "Grade 3 to Grade 5" or "Girls, ages 8 and up"."""
	parts = []
	if session.gender != "Mixed":
		parts.append(_("Girls") if session.gender == "Female" else _("Boys"))
	low, high = session.min_grade, session.max_grade
	parts.append(get_range(_(low) if low else None, _(high) if high else None))
	if ages := get_range(cint(session.min_age), cint(session.max_age)):
		parts.append(_("Ages {0}").format(ages))
	return " · ".join(part for part in parts if part)


def get_range(low, high) -> str:
	if low and high:
		return str(low) if low == high else _("{0} to {1}").format(low, high)
	if low:
		return _("{0} and up").format(low)
	return _("up to {0}").format(high) if high else ""


def get_state(session: frappe._dict, spot: frappe._dict, can_register: bool) -> str | None:
	"""What a family should know before it opens the camp week."""
	if can_register:
		return get_places(spot)
	now = now_datetime()
	if not session.allow_sign_ups:
		return _("Call the camp to register")
	if session.sign_ups_open_on and get_datetime(session.sign_ups_open_on) > now:
		return _("Opens on {0}").format(get_day_and_hour(session.sign_ups_open_on))
	return _("Registration is closed")


def get_day_and_hour(value: str | datetime) -> str:
	"""When registration opens: the day alone would send a family to try again all day."""
	moment = get_datetime(value)
	return _("{0} at {1}").format(format_date(moment.date(), "medium"), format_time(moment.time(), "short"))


def get_places(spot: frappe._dict) -> str | None:
	if spot.is_full:
		return _("Full: join the waitlist")
	return _("Few left") if spot.is_few else None


def get_places_left(spot: frappe._dict) -> str | None:
	"""As get_places, with the number when few are left."""
	if spot.is_few and not spot.is_full:
		return _("Places left: {0}").format(spot.left)
	return get_places(spot)


def get_tighter_places(limit: dict | None, spot: frappe._dict) -> str | None:
	"""For a selection, for girls or for boys: full, or the number when few are left and the week has more."""
	if not limit or limit["left"] is None:
		return None
	if limit["is_full"]:
		return _("Full: join the waitlist")
	if limit["left"] <= FEW_LEFT and limit["left"] != spot.left:
		return _("Places left: {0}").format(limit["left"])
	return None


def get_gender_places(spot: frappe._dict) -> list[str]:
	"""A line for girls and for boys, only where one of them has little room."""
	labels = {"Female": _("Girls and women"), "Male": _("Boys and men")}
	return [
		f"{labels[gender]}: {places}"
		for gender, limit in spot.genders.items()
		if (places := get_tighter_places(limit, spot))
	]


def get_selections(session: str, spot: frappe._dict) -> list[dict]:
	"""Who can register. Staff are not asked on these pages."""
	rows = frappe.get_all(
		"Cmp Session Selection",
		filters={"parent": session, "parenttype": "Cmp Session", "is_staff": 0},
		fields=["selection", "description", "price"],
		order_by="idx",
	)
	return [
		{
			"name": row.selection,
			"description": row.description,
			"price": describe_row_price(row, session),
			"places": get_tighter_places(spot.selections.get(row.selection), spot),
		}
		for row in rows
	]


def get_extras(session: str, spot: frappe._dict) -> list[dict]:
	rows = frappe.get_all(
		"Cmp Session Item",
		filters={"parent": session, "parenttype": "Cmp Session"},
		fields=["item", "description", "price"],
		order_by="idx",
	)
	return [
		{
			"name": row.item,
			"description": row.description,
			"price": describe_row_price(row, session),
			"places": _("None left") if spot["items"].get(row.item, {}).get("is_full") else None,
		}
		for row in rows
	]


def get_picture_address(session: frappe._dict) -> str | None:
	"""Where a guest gets the picture: a public file itself, a private one through get_picture."""
	image = session.image or ""
	if not image.lower().endswith(PICTURE_TYPES):
		return None
	if image.startswith("/files/"):
		return quote(image)
	if image.startswith("/private/files/"):
		return f"/api/method/campit.public_sessions.get_picture?session={quote(session.name)}"
	return None


# nosemgrep: guest-whitelisted-method (the picture of a page that guests may open)
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=PICTURES_FROM_ONE_PLACE, seconds=HOUR)
def get_picture(session: str):
	"""The private picture of a camp week that guests may see."""
	found = get_public_sessions(name=session) if session else []
	image = found[0].image if found else None
	# The File must hang on this camp week: a typed address could name another record's private file.
	if not (
		image
		and image.startswith("/private/files/")
		and image.lower().endswith(PICTURE_TYPES)
		and frappe.db.exists(
			"File", {"file_url": image, "attached_to_doctype": "Cmp Session", "attached_to_name": session}
		)
	):
		raise frappe.DoesNotExistError
	return send_private_file(image.removeprefix("/private"))
