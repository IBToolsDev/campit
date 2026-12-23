// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Camp Setup: the questions of the setup wizard until the camp is set up, and the Security card.

const BADGES = { ok: "green", note: "gray", warning: "amber", danger: "red" };

frappe.pages["camp-setup"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Camp Setup"),
		single_column: true,
	});
	$(page.body).html(`
		<div class="camp-setup">
			<section class="camp-setup-questions"></section>
			<section class="camp-setup-security">
				<h2 class="text-xl-semibold text-ink-gray-9">${__("Security")}</h2>
				<p class="text-p-sm text-ink-gray-6">${__(
					"Work from the top down. CampIT changes none of these settings for you."
				)}
				<a href="/desk/camp-manual">${__("Read more in the manual")}</a></p>
				<ul></ul>
			</section>
		</div>`);
	show_questions($(page.body).find(".camp-setup-questions"));
};

// Again on each visit, because the user comes back from a setting that they changed.
frappe.pages["camp-setup"].on_page_show = function (wrapper) {
	show_security($(wrapper).find(".camp-setup-security ul"));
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

async function show_security($list) {
	const lines = await frappe.xcall("campit.setup.security.get_security", {}, "GET");
	$list.html(lines.map(get_security_line));
}

function get_security_line(line) {
	const $line = $(`
		<li>
			<div class="camp-setup-status">
				<h3 class="text-base-semibold text-ink-gray-9"></h3>
				${frappe.ui.badge.html({ label: line.status, theme: BADGES[line.state] })}
			</div>
			<p class="text-p-sm text-ink-gray-7"></p>
		</li>`);
	$line.find("h3").text(line.title);
	$line.find("p").text(line.text);
	if (line.can_test) {
		frappe.ui
			.button({ label: __("Send a Test Email"), onclick: send_test_email })
			.appendTo($line);
	}
	if (line.link) {
		$("<a class='text-sm'>")
			.attr("href", line.link)
			.text(__("Open the setting"))
			.appendTo($line);
	} else if (["warning", "danger"].includes(line.state)) {
		$("<span class='text-sm text-ink-gray-6'>")
			.text(__("Ask your system manager"))
			.appendTo($line);
	}
	return $line;
}

async function send_test_email() {
	const address = await frappe.xcall("campit.setup.security.send_test_email");
	frappe.show_alert({
		message: __("Sent. Look for it in the inbox of {0}.", [address]),
		indicator: "green",
	});
}
