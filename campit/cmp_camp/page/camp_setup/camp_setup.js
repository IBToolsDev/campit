// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// Camp Setup: the questions of the setup wizard until the camp is set up, the Security card and, for a
// System Manager, the Sample Data card.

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
				<a href="/desk/camp-manual">${__("See Security and AI apps in the manual")}</a></p>
				<ul></ul>
			</section>
			<section class="camp-setup-sample"></section>
		</div>`);
	show_questions($(page.body).find(".camp-setup-questions"));
};

// Again on each visit, because the user comes back from a setting that they changed.
frappe.pages["camp-setup"].on_page_show = function (wrapper) {
	show_security($(wrapper).find(".camp-setup-security ul"));
	if (frappe.user_roles.includes("System Manager")) {
		show_sample_data($(wrapper).find(".camp-setup-sample"));
	}
};

async function show_questions($section) {
	const setup = await frappe.xcall("campit.setup.wizard.get_setup", {}, "GET");
	const heading = setup.is_set_up ? __("Your camp is set up") : __("Your Camp");
	$section.html(`<h2 class="text-xl-semibold text-ink-gray-9">${heading}</h2>`);
	if (!setup.is_camp_manager) {
		offer_camp_manager($section);
	}
	if (setup.is_set_up) {
		if (setup.is_camp_manager) {
			$section.append(
				`<p class="text-p-sm"><a href="/desk/cmp-settings">${__(
					"Open Camp Settings"
				)}</a></p>`
			);
		}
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

// For a System Manager: Camp Settings, households and the checklist are for the camp office.
function offer_camp_manager($section) {
	$section.append(
		`<p class="text-p-sm text-ink-gray-6">${__(
			"To open Camp Settings and add households, you need the role Camp Manager."
		)}</p>`
	);
	frappe.ui
		.button({
			label: __("Work as Camp Manager"),
			onclick: async () => {
				await frappe.xcall("campit.setup.wizard.become_camp_manager");
				window.location.reload();
			},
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

// The card asks again while a job runs, because a job can end before the page hears of it.
async function show_sample_data($section, asked) {
	const data = await frappe.xcall("campit.setup.sample_data.get_sample_data", {}, "GET");
	const text = data.is_added
		? __(
				"The sample camp is here. To try a role, set a password on the User of a sample login and sign in with it in a private window."
		  )
		: __("A made-up camp with families, staff and five sample logins, to try CampIT with.");
	$section.html(`
		<h2 class="text-xl-semibold text-ink-gray-9">${__("Sample Data")}</h2>
		<p class="text-p-sm text-ink-gray-6"></p>`);
	$section.find("p").text(data.is_running ? __("CampIT is working on it.") : text);
	if (data.is_running) {
		setTimeout(() => show_sample_data($section, asked), 2000);
		return;
	}
	if (asked && !asked(data)) {
		frappe.msgprint(__("It did not finish. The Error Log says why."));
	}

	if (data.is_added) {
		const $list = $("<ul class='text-sm'>").appendTo($section);
		for (const login of data.logins) {
			$("<a>")
				.attr("href", `/desk/user/${encodeURIComponent(login.email)}`)
				.text(login.email)
				.appendTo($("<li>").text(`${login.profile}: `).appendTo($list));
		}
	} else {
		frappe.ui
			.button({
				label: __("Add a Sample Camp"),
				onclick: async () => {
					await frappe.xcall("campit.setup.sample_data.add_sample_data");
					show_sample_data($section, (after) => after.is_added);
				},
			})
			.appendTo($section);
	}
	if (data.is_added || data.has_records) {
		frappe.ui
			.button({
				label: __("Delete All Data"),
				theme: "red",
				onclick: () => confirm_delete($section, data),
			})
			.appendTo($section);
	}
}

function confirm_delete($section, data) {
	const rows = data.own_counts
		// The server gives the internal name where the language has none for it.
		.map(({ label, count }) => `<li>${frappe.utils.escape_html(__(label))}: ${count}</li>`)
		.join("");
	const heading = data.is_added
		? __("Added after the sample data, and deleted too:")
		: __("Your own, all deleted:");
	const own = rows
		? `<p>${heading}</p><ul>${rows}</ul>`
		: `<p>${__("Nothing was added after the sample data.")}</p>`;
	const dialog = new frappe.ui.Dialog({
		title: __("Delete All Data"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__(
					"This deletes every household and person, your own too, and the sample logins. Camp Settings stay. You cannot undo it."
				)}</p>${own}`,
			},
			{
				fieldname: "camp_name",
				fieldtype: "Data",
				label: __("Type {0} to confirm", [frappe.utils.escape_html(data.camp_name)]),
				reqd: 1,
			},
		],
		primary_action_label: __("Delete All Data"),
		primary_action: async ({ camp_name }) => {
			await frappe.xcall("campit.setup.sample_data.delete_data", { camp_name });
			dialog.hide();
			show_sample_data($section, (after) => !after.is_added && !after.has_records);
		},
	});
	dialog.show();
}
