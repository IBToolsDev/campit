// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Camp Setup: the questions of the setup wizard until the camp is set up.

frappe.pages["camp-setup"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Camp Setup"),
		single_column: true,
	});
	$(page.body).html(`
		<div class="camp-setup">
			<section class="camp-setup-questions"></section>
		</div>`);
	show_questions($(page.body).find(".camp-setup-questions"));
};

async function show_questions($section) {
	const setup = await frappe.xcall("campit.setup.wizard.get_setup", {}, "GET");
	const heading = setup.is_set_up ? __("Your camp is set up") : __("Your Camp");
	$section.html(`<h2 class="text-xl-semibold text-ink-gray-9">${heading}</h2>`);
	if (setup.is_set_up) {
		$section.append(
			`<p class="text-p-sm"><a href="/desk/cmp-settings">${__("Open Camp Settings")}</a></p>`
		);
		return;
	}
	if (!setup.can_change) {
		$section.append(
			`<p class="text-p-sm text-ink-gray-6">${__(
				"Someone with the role Camp Manager answers these questions."
			)}</p>`
		);
		return;
	}

	await frappe.require("/assets/campit/js/setup_wizard.js");
	const form = new frappe.ui.FieldGroup({
		fields: campit.setup.get_questions(setup.payment_gateways),
		body: $("<div>").appendTo($section)[0],
	});
	form.make();
	await form.set_values(setup.answers);
	frappe.ui
		.button({
			label: __("Set Up My Camp"),
			variant: "solid",
			size: "md",
			onclick: () => save(form),
		})
		.appendTo($section);
}

async function save(form) {
	const answers = form.get_values();
	if (!answers) return;
	await frappe.xcall("campit.setup.wizard.save_setup", { answers });
	// The menus change with the answers, and only a new load of the page brings them.
	window.location.reload();
}
