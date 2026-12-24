# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Free means free: a camp without payments shows no money.

`open_phone` watches every page of the families in every test, and `season` looks for records of money and reads
the emails. Here is the walk over the office, and a price that each of them has to find.
"""

import pytest
from conftest import find_money, watch_money
from playwright.sync_api import Page

# What the user can open, as Frappe tells the desk, so a new doctype, report or workspace is in it. The manual is
# not: it says what payments are.
GET_ROUTES = """async () => {
	const { can_read, can_create, all_reports } = frappe.boot.user;
	const isOurs = (name) => name?.startsWith("Cmp ");
	const routes = [["camp-setup"]];
	for (const { module, name } of frappe.boot.workspaces.pages)
		if (isOurs(module) && !name.startsWith("Camp Manual")) routes.push(["Workspaces", name]);
	for (const name of Object.keys(all_reports))
		if (name.startsWith("Camp ")) routes.push(["query-report", name]);
	for (const doctype of can_read.filter(isOurs)) {
		await frappe.model.with_doctype(doctype);
		if (frappe.boot.single_types.includes(doctype)) {
			routes.push(["Form", doctype, doctype]);
			continue;
		}
		routes.push(["List", doctype, "List"]);
		if (can_create.includes(doctype))
			routes.push(["Form", doctype, frappe.model.make_new_doc_and_get_name(doctype)]);
		for (const { name } of await frappe.db.get_list(doctype, { limit: 1 }))
			routes.push(["Form", doctype, name]);
	}
	return routes;
}"""
IS_OPEN = """([kind, name, document]) =>
	frappe.get_route().includes(name || kind) && !frappe.request.ajax_count &&
	(kind !== "Form" || (cur_frm?.docname === document && cur_frm.layout.sections.length))"""
# All that a page shows, on a form also in its folded sections and in the first row of each table.
READ = """(isForm) => {
	// The switch itself, and the history of a form, which also names what someone changed on it before.
	document
		.querySelectorAll('[data-fieldname="payment_mode"], .new-timeline')
		.forEach((element) => element.remove());
	if (!isForm) return document.body.innerText;
	cur_frm.layout.sections.forEach((section) => section.collapse(false));
	const texts = [document.body.innerText];
	for (const { grid } of cur_frm.fields) {
		if (!grid?.grid_rows.length) continue;
		grid.grid_rows[0].toggle_view(true);
		texts.push(document.body.innerText);
		grid.grid_rows[0].toggle_view(false);
	}
	return texts.join("\\n");
}"""


def read_page(page: Page, route: list[str]) -> str:
	page.evaluate("(route) => frappe.set_route(route)", route)
	page.wait_for_function(IS_OPEN, arg=route)
	return page.evaluate(READ, route[0] == "Form")


@pytest.mark.parametrize("user", ["Camp Director", "Camp Office"])
def test_no_page_of_the_office_shows_money(open_phone, season, run_on_site, user):
	run_on_site("campit.tests.flow_season.register", first_name="Anna", week="Flow Camp 1")
	page = open_phone(user, width=1300)
	page.goto("/desk/camp")
	page.wait_for_function("window.frappe?.boot?.workspaces && frappe.get_route()?.length")
	routes = page.evaluate(GET_ROUTES)
	texts = {" ".join(route): read_page(page, route) for route in routes}

	assert {"Camp", "Cmp Session", "Cmp Registration", "Camp Enrollment"} <= {
		route[-1] for route in routes
	} | {route[1] for route in routes if len(route) > 1}
	assert {title: found for title, text in texts.items() if (found := find_money(text))} == {}


def test_a_price_is_found_on_a_page_of_a_family(browser):
	context, found = browser.new_context(), []
	watch_money(context, found)
	page = context.new_page()
	page.set_content("<p hidden>Price</p><p>Free camp</p>")
	page.evaluate("document.querySelector('p + p').textContent = 'It costs $50'")
	page.evaluate("document.querySelector('p + p').textContent = 'Free camp'")
	context.close()
	assert found == ["costs at about:blank", "$ at about:blank"]
