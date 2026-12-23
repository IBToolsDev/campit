# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The dock, the sidebars and the workspaces agree, because the desk drops a mismatch with no error.

One module has one sidebar, the dock names each sidebar, and a sidebar opens on a workspace of its module.
"""

from collections import Counter

from frappe.tests import UnitTestCase

from campit.tests.shipped import get_shipped


def get_problems(docks: list[dict], sidebars: list[dict], workspaces: list[dict]) -> list[str]:
	modules = Counter(sidebar["module"] for sidebar in sidebars)
	problems = [f"{module} has two sidebars" for module, count in modules.items() if count > 1]

	docked = {entry["link_to"] for dock in docks for entry in dock["items"]}
	names = {sidebar["name"] for sidebar in sidebars}
	problems += [f"the dock leaves out {name}" for name in sorted(names - docked)]
	problems += [f"the dock names no sidebar {name}" for name in sorted(docked - names)]

	workspace_modules = {workspace["name"]: workspace["module"] for workspace in workspaces}
	for sidebar in sidebars:
		links = [item for item in sidebar["items"] if item["type"] == "Link"]
		if not links or workspace_modules.get(links[0].get("link_to")) != sidebar["module"]:
			problems.append(f"{sidebar['name']} must open on a workspace of {sidebar['module']}")
		# The desk opens each URL item in a new tab.
		problems += [
			f"{sidebar['name']}: {item['label']} opens a desk page in a new tab"
			for item in links
			if item.get("link_type") == "URL"
			and (item.get("url") or "").lstrip("/").startswith(("app", "desk"))
		]
	return problems


class TestNavigation(UnitTestCase):
	def test_the_dock_the_sidebars_and_the_workspaces_agree(self):
		problems = get_problems(get_shipped("Dock"), get_shipped("Sidebar"), get_shipped("Workspace"))
		self.assertEqual(problems, [])

	def test_each_mismatch_is_found(self):
		desk_link = {"type": "Link", "label": "Week", "link_type": "URL", "url": "/desk/cmp-session"}
		sidebars = [
			{"name": "Camp", "module": "Cmp Camp", "items": [desk_link]},
			{"name": "Camp Sessions", "module": "Cmp Camp", "items": []},
		]
		docks = [{"items": [{"link_to": "Camp"}, {"link_to": "Camp Health"}]}]
		self.assertEqual(
			get_problems(docks, sidebars, []),
			[
				"Cmp Camp has two sidebars",
				"the dock leaves out Camp Sessions",
				"the dock names no sidebar Camp Health",
				"Camp must open on a workspace of Cmp Camp",
				"Camp: Week opens a desk page in a new tab",
				"Camp Sessions must open on a workspace of Cmp Camp",
			],
		)
