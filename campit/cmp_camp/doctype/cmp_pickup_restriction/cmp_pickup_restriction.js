// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

frappe.ui.form.on("Cmp Pickup Restriction", {
	setup(frm) {
		frm.set_query("child", () => ({ filters: { life_stage: ["!=", "Adult"] } }));
	},
	refresh(frm) {
		const clashes = frm.doc.__onload?.clashes || [];
		if (frm.is_new() || !clashes.length) return;
		frm.set_intro(
			__("{0} is in one household with someone who must not collect them.", [
				frappe.utils.escape_html(clashes[0].child_name),
			]),
			"orange"
		);
		frm.add_custom_button(__("Choose Who Leaves"), () => open_dialog(frm, clashes)).addClass(
			"btn-primary"
		);
	},
	after_save(frm) {
		const clashes = frm.doc.__onload?.clashes || [];
		if (clashes.length) open_dialog(frm, clashes);
	},
});

// One question for each person who is in a household with the child.
function open_dialog(frm, clashes) {
	const dialog = new frappe.ui.Dialog({
		title: __("Who Leaves the Household?"),
		fields: clashes.map((clash, number) => ({
			fieldname: `choice_${number}`,
			fieldtype: "Select",
			label: __("{0} and {1} are both in the household {2}", [
				clash.person_name,
				clash.child_name,
				clash.family_name,
			]),
			options: get_choices(clash),
			description: get_warnings(clash).join("<br>"),
			reqd: 1,
		})),
		primary_action_label: __("Save"),
		primary_action(values) {
			const answers = clashes.map(({ household, person }, number) => ({
				household,
				person,
				choice: values[`choice_${number}`],
			}));
			frm.call({ method: "settle", doc: frm.doc, args: { answers }, freeze: true })
				.then(() => dialog.hide())
				.then(() => frm.reload_doc());
		},
		secondary_action_label: __("Decide Later"),
		secondary_action: () => dialog.hide(),
	});
	dialog.show();
}

function get_choices({ person_name, child_name, is_linked, has_other_home }) {
	const choices = [
		{ value: "", label: "" },
		{
			value: "person",
			label: __("{0} leaves. {1} stays.", [person_name, child_name]),
		},
	];
	if (has_other_home) {
		choices.push({
			value: "child",
			label: __("{0} leaves. {1} stays.", [child_name, person_name]),
		});
	}
	if (!is_linked) {
		choices.push({
			value: "namesake",
			label: __("This {0} is somebody else and may collect {1}.", [person_name, child_name]),
		});
	}
	return choices;
}

function get_warnings({ person_name, child_name, is_only_guardian, has_other_home }) {
	const names = [person_name, child_name].map(frappe.utils.escape_html);
	return [
		is_only_guardian &&
			__(
				"{0} is the only guardian here. After that, nobody in this household gets messages about {1} or registers them.",
				names
			),
		!has_other_home &&
			__(
				"If this is the home of {0}, first put {1} into the household of another guardian.",
				names
			),
	].filter(Boolean);
}
