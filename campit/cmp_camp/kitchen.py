# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Camp Kitchen Sheet: for how many the cook cooks, by diet, and who must not eat what.

There is one kitchen, so the sheet counts everyone at camp, whatever their camp week. It says apart who is still to come
today, or the lunch of the first day would be cooked for those who came early.
"""

from collections import Counter

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime

from campit.cmp_camp.on_site import get_expected, get_on_site
from campit.cmp_health.flags import get_flags
from campit.photos import embed_photos
from campit.sealed import sealed_request


@sealed_request
def get_kitchen() -> frappe._dict:
	"""{at, here, to_come, diets, allergies} at this moment, for the print.

	`here` and `to_come` are {campers, staff}. Each of `diets` is {diet, here, to_come}. Each of `allergies` is someone
	with a food allergy, or someone at camp of whom the kitchen knows nothing: {name, photo, cabin, is_here, food_allergies,
	before_change, needs_epinephrine, ask_nurse}. No other health fact is in it. A print format calls this, and Frappe
	opens one for whoever reads a camp week, so it checks the role by itself.
	"""
	frappe.only_for(("Camp Manager", "Camp Health"))
	at = now_datetime()
	today = {"start_date": ("<=", getdate(at)), "end_date": (">=", getdate(at))}
	here = {row.person: row for row in get_on_site()}
	to_come = {row.person: row for row in get_expected(frappe.get_all("Cmp Session", today, pluck="name"))}
	flags = read_flags([*here.values(), *to_come.values()])
	return frappe._dict(
		at=at,
		here=count_people(here),
		to_come=count_people(to_come),
		diets=count_diets(here, to_come, flags),
		allergies=[
			*list_allergies(here, flags, is_here=True),
			*list_allergies(to_come, flags, is_here=False),
		],
	)


def read_flags(rows: list[frappe._dict]) -> dict[str, dict]:
	"""{person: flags}, each for the summer of the camp week that they are here with."""
	events = {row.event for row in rows}
	weeks = frappe.get_all("Cmp Session", {"name": ("in", list(events))}, ["name", "start_date"])
	flags = {}
	for week in weeks:
		people = [row.person for row in rows if row.event == week.name]
		flags.update(get_flags(people, week.start_date))
	return flags


def count_people(people: dict[str, frappe._dict]) -> dict[str, int]:
	staff = sum(bool(row.is_staff) for row in people.values())
	return {"campers": len(people) - staff, "staff": staff}


def count_diets(here: dict, to_come: dict, flags: dict[str, dict]) -> list[dict]:
	"""How many need each diet, in the words of the families, the most common first. Those without one stand last."""
	words, numbers = {}, {}
	for when, people in (("here", here), ("to_come", to_come)):
		for person in people:
			place, diet = get_diet(flags[person])
			# "Vegetarian" and "vegetarian." is one diet.
			key = (place, diet.casefold().rstrip(".! "))
			words.setdefault(key, diet)
			numbers.setdefault(key, Counter())[when] += 1
	return [
		{"diet": words[key], "here": numbers[key]["here"], "to_come": numbers[key]["to_come"]}
		for key in sorted(words, key=lambda key: (key[0], -numbers[key].total(), key[1]))
	]


def get_diet(flags: dict) -> tuple[int, str]:
	"""(where it stands in the list, the diet)."""
	if diet := " ".join((flags["diet"] or "").split()):
		return 0, diet
	return (1, _("No special diet")) if flags["is_confirmed"] else (2, _("Not known"))


def list_allergies(people: dict[str, frappe._dict], flags: dict[str, dict], is_here: bool) -> list[dict]:
	"""Those of *people* with a food allergy, who needs epinephrine first, and then those with an unknown one."""
	found = []
	for person in people:
		known, before = flags[person], flags[person]["before_change"]
		foods = known["food_allergies"], before.get("food_allergies")
		# Whoever said yes and did not say to what may mean a food.
		is_unclear = known["has_allergies"] and not (known["allergies"] or foods[0])
		ask_nurse = not known["is_confirmed"] or known["has_allergies"] is None or is_unclear
		if any(foods) or (is_here and ask_nurse):
			has_food = any(foods)
			found.append(
				{
					"person": person,
					"cabin": people[person].cabin,
					"is_here": is_here,
					"food_allergies": foods[0],
					"before_change": foods[1],
					# Without a food allergy it is about something else, which is not for the kitchen.
					"needs_epinephrine": has_food
					and bool(known["needs_epinephrine"] or before.get("needs_epinephrine")),
					"ask_nurse": ask_nurse,
				}
			)
	return add_names(found)


def add_names(rows: list[dict]) -> list[dict]:
	"""*rows* with the name in place of the person, and the photo of those with a food allergy, so that the cook knows
	them.
	"""
	people = frappe.get_all(
		"Cmp Person",
		filters={"name": ("in", [row["person"] for row in rows])},
		fields=["name", "full_name", "photo"],
	)
	people = {person.name: person for person in people}
	photos = embed_photos(people[row["person"]].photo for row in rows if is_food(row))
	for row in rows:
		person = people[row.pop("person")]
		row.update(name=person.full_name, photo=photos.get(person.photo) if is_food(row) else None)
	return sorted(rows, key=lambda row: (not is_food(row), not row["needs_epinephrine"], row["name"]))


def is_food(row: dict) -> bool:
	return bool(row["food_allergies"] or row["before_change"])
