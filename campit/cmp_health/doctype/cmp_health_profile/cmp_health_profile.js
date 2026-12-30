// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

const REVIEW = "campit.cmp_health.review.review";
const RECORDS = "campit.cmp_health.records";
// What staff see at once, in the words of the family (campit/cmp_health/flags.py).
const SHOWN = ["allergies", "food_allergies", "allergy_severity", "needs_epinephrine", "diet"];

const escape = (text) => frappe.utils.escape_html(text || "").replace(/\n/g, "<br>");

frappe.ui.form.on("Cmp Health Profile", {
	refresh(frm) {
		if (frm.is_new()) return;
		const { email_problems = [] } = frm.doc.__onload || {};
		frm.set_intro(email_problems.map(escape).join("<br>"), "orange");
		show_medicines(frm);
		campit.add_print_buttons(frm);
		if (!frm.perm[0].write) return;

		const is_reviewed = frm.doc.review_status === "Reviewed";
		const review = is_reviewed ? __("Change What Staff See") : __("Reviewed");
		frm.add_custom_button(review, () =>
			open_review(frm, "Reviewed", is_reviewed ? __("Save") : __("Reviewed"))
		);
		if (!is_reviewed) frm.change_custom_button_type(review, null, "primary");
		frm.add_custom_button(__("Needs Follow-Up"), () =>
			open_review(frm, "Needs Follow-Up", __("Ask the Family"))
		);
		frm.add_custom_button(
			__("Join With Another Health Form"),
			() => open_join(frm),
			__("Actions")
		);
		frm.add_custom_button(__("Delete Health Records"), () => delete_all(frm), __("Actions"));
	},
});

function show_medicines(frm) {
	const { medications = [] } = frm.doc.__onload || {};
	// What the camp said about it for a camp week that is not over.
	const answer = (camp) =>
		camp ? __("{0} for {1}", [__(camp.status), camp.title]) : __("Pending");
	const rows = medications.map(
		({ name, medication_name, dose, camp }) => `<tr>
			<td><a href="/desk/cmp-medication/${encodeURIComponent(name)}">${escape(medication_name)}</a></td>
			<td>${escape(dose)}</td>
			<td>${escape(answer(camp))}</td>
		</tr>`
	);
	const $list = frm.fields_dict.medication_list.$wrapper.empty();
	if (rows.length) $list.append(`<table class="table table-sm">${rows.join("")}</table>`);
	$("<button type='button' class='btn btn-xs btn-default mb-4'>")
		.text(__("Add a Medicine"))
		.on("click", () => frappe.new_doc("Cmp Medication", { person: frm.doc.person }))
		.appendTo($list);
}

// The server refuses a review of a form that changed after it was opened here.
function open_review(frm, status, action) {
	if (is_unsaved(frm)) return;
	const { doc } = frm;
	const is_question = status === "Needs Follow-Up";
	const dialog = new frappe.ui.Dialog({
		title: doc.person_name,
		fields: [
			{ fieldname: "facts", fieldtype: "HTML", options: get_facts(frm) },
			{
				fieldname: "staff_note",
				fieldtype: "Small Text",
				label: __("Note for Staff"),
				max_height: "5rem",
				default: doc.staff_note,
				description: __("What a counselor must do. No diagnosis and no medicine."),
			},
			{
				fieldname: "staff_activity_limits",
				fieldtype: "Small Text",
				label: __("Activity Limits for Staff"),
				max_height: "5rem",
				default: doc.staff_activity_limits,
			},
			{
				fieldname: "question",
				fieldtype: "Small Text",
				label: __("Question for the Family"),
				max_height: "5rem",
				default: doc.review_question,
				description: __(
					"Only the nurse sees it. The email says only that the nurse has a question and asks the family to call."
				),
				reqd: is_question,
				hidden: !is_question,
			},
		],
		primary_action_label: action,
		// An empty field has no value, and without a value nothing would be sent.
		primary_action: ({ staff_note = "", staff_activity_limits = "", question = "" }) =>
			frappe
				.call({
					method: REVIEW,
					args: {
						profile: doc.name,
						status,
						staff_note,
						staff_activity_limits,
						modified: doc.modified,
						question,
					},
					freeze: true,
				})
				.then(() => {
					dialog.hide();
					frm.reload_doc();
				}),
	});
	dialog.show();
}

// What the nurse reads before she decides: what changed, what staff see already, and the family's words.
function get_facts(frm) {
	const { doc } = frm;
	const { changes = [] } = doc.__onload || {};
	const none = __("nothing");
	const parts = [];
	if (changes.length) {
		const lines = changes.map(({ label, before, now }) => {
			const values = [before, now].map((value) => escape(__(value)) || none);
			return [label, __("before: {0}, now: {1}", [values[0], values[1].bold()])];
		});
		parts.push(get_list(__("Changed since the last review"), lines));
	}
	const shown = SHOWN.filter((field) => doc[field]).map((field) => [
		__(frm.get_docfield(field).label),
		escape(__(doc[field])),
	]);
	parts.push(get_list(__("Staff see this already"), shown));
	if (doc.activity_limits)
		parts.push(
			get_list(__("Only you see this"), [
				[__("Activity Limits"), escape(doc.activity_limits)],
			])
		);
	return parts.join("");
}

// `lines` are [label, HTML].
function get_list(title, lines) {
	const items = lines.map(
		([label, html]) => `<li>${escape(label)}${label.endsWith("?") ? "" : ":"} ${html}</li>`
	);
	if (!items.length) items.push(`<li>${__("Nothing")}</li>`);
	return `<p class="bold mb-1">${title}</p><ul class="pl-4">${items.join("")}</ul>`;
}

// Someone is in Campit twice, and the office cannot merge the two people before their health forms are one.
function open_join(frm) {
	if (is_unsaved(frm)) return;
	let version;
	const dialog = new frappe.ui.Dialog({
		title: __("Join With Another Health Form"),
		size: "large",
		fields: [
			{
				fieldname: "other",
				fieldtype: "Link",
				options: "Cmp Health Profile",
				label: __("The Other Health Form of This Person"),
				reqd: 1,
				only_select: 1,
				get_query: () => ({ filters: { name: ["!=", frm.doc.name] } }),
				onchange: compare,
			},
			{ fieldname: "facts", fieldtype: "HTML" },
		],
		primary_action_label: __("Join"),
		primary_action: ({ other }) =>
			frappe.warn(
				__("Delete the other health form?"),
				__(
					"This health form stays as it is and gets the medicines, the doses and the visits of the other one. The other one and its files are deleted for good."
				),
				() =>
					frappe
						.call({
							method: `${RECORDS}.join_profiles`,
							args: { keep: frm.doc.name, remove: other, modified: version },
							freeze: true,
						})
						.then(() => {
							dialog.hide();
							frm.reload_doc();
						}),
				__("Join")
			),
	});
	dialog.disable_primary_action();
	dialog.show();

	function compare() {
		const other = dialog.get_value("other");
		dialog.disable_primary_action();
		dialog.set_df_property("facts", "options", "");
		if (!other) return;
		frappe
			.xcall(`${RECORDS}.compare_profiles`, { profile: frm.doc.name, other }, "GET")
			.then((answer) => {
				if (other !== dialog.get_value("other")) return;
				version = answer.version;
				dialog.set_df_property("facts", "options", get_comparison(answer.rows));
				dialog.enable_primary_action();
			});
	}
}

function get_comparison(rows) {
	const lines = rows.map(
		({ label, values: [here, there] }) => `<tr>
			<th>${escape(label)}</th>
			<td>${escape(here)}</td>
			<td class="${there && there !== here ? "bold" : ""}">${escape(there)}</td>
		</tr>`
	);
	return `<p>${__(
		"This health form stays. Close this and type into it first what only the other one says."
	)}</p>
		<table class="table table-sm">
			<tr><th></th><th>${__("This Health Form")}</th><th>${__("The Other One")}</th></tr>
			${lines.join("")}
		</table>`;
}

function delete_all(frm) {
	frappe.warn(
		__("Delete the health records of {0}?", [escape(frm.doc.person_name)]),
		__(
			"The health form, its files and all medicines, doses and visits of this person are deleted for good. The family fills in a new form before the next camp week."
		),
		() =>
			frappe
				.call({
					method: `${RECORDS}.delete_health_records`,
					args: { person: frm.doc.person },
					freeze: true,
				})
				.then(() => frappe.set_route("List", "Cmp Health Profile")),
		__("Delete")
	);
}

function is_unsaved(frm) {
	if (frm.is_dirty()) frappe.msgprint(__("Save your changes first."));
	return frm.is_dirty();
}
