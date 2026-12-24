// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The questions that set up a camp, answered in campit/setup/wizard.py. The setup wizard asks them on one
// slide, and the page camp-setup where the wizard already ran.

frappe.provide("campit.setup");

campit.setup.get_questions = function (payment_gateways = []) {
	const questions = [
		{
			fieldname: "camp_name",
			label: __("Camp Name"),
			fieldtype: "Data",
			placeholder: __("Pine Lake Camp"),
			reqd: 1,
		},
		{
			fieldname: "phone",
			label: __("Camp Phone Number"),
			fieldtype: "Data",
			options: "Phone",
			description: __("Optional. Families see it when they need help."),
		},
		{
			fieldname: "camp_type",
			label: __("What kind of camp is it?"),
			fieldtype: "Select",
			options: [
				{
					value: "Resident Camp",
					label: __("Resident camp: campers sleep over"),
				},
				{
					value: "Day Camp",
					label: __("Day camp: campers sleep at home"),
				},
				{
					value: "Family Camp",
					label: __("Family camp: families stay together"),
				},
				{
					value: "Weekend Retreats",
					label: __("Weekend retreats: groups stay"),
				},
				{ value: "Several Kinds", label: __("Several kinds") },
			],
			default: "Resident Camp",
			reqd: 1,
			description: __("CampIT starts with the words and tools that fit."),
		},
		{
			fieldname: "payment_mode",
			label: __("Do you charge for camp?"),
			fieldtype: "Select",
			options: [
				{ value: "Free", label: __("No, camp is free") },
				{ value: "Pay at Camp", label: __("Yes, families pay at camp") },
				{ value: "Online", label: __("Yes, families pay online") },
			],
			default: "Free",
			reqd: 1,
			description: __("“Freely you have received; freely give.” (Matthew 10:8)"),
		},
		// No payment gateway exists while the setup wizard runs, so its slide shows the hint.
		payment_gateways.length
			? {
					fieldname: "payment_gateway",
					label: __("Card Payments"),
					fieldtype: "Select",
					options: ["", ...payment_gateways],
					depends_on: "eval:doc.payment_mode === 'Online'",
					description: __("The account that takes the payments."),
			  }
			: {
					fieldname: "payment_gateway_hint",
					fieldtype: "HTML",
					options: `<p class="text-p-sm text-ink-gray-6">${__(
						"After setup, a system manager adds your Stripe or PayPal account. Then choose it in Camp Settings under Card Payments."
					)}</p>`,
					depends_on: "eval:doc.payment_mode === 'Online'",
			  },
	];
	if (frappe.user_roles.includes("System Manager")) {
		questions.push({
			fieldname: "add_sample_camp",
			label: __("Add a sample camp so I can try CampIT"),
			fieldtype: "Check",
			default: 0,
			description: __("Made-up families and staff. You can delete them all later."),
		});
	}
	return questions;
};

// Only the setup wizard defines frappe.setup.on. A language change there builds the slides again.
frappe.setup?.on?.("before_load", () => {
	// Another app's wizard on a site in use must not set up the camp again.
	if (frappe.boot.setup_wizard_completed_apps?.includes("frappe")) return;
	frappe.setup.add_slide({
		name: "camp",
		title: __("Your Camp"),
		help: __("You can change your answers later in Camp Settings."),
		fields: campit.setup.get_questions(),
	});
});
