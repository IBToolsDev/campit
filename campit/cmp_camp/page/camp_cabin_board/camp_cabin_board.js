// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/*
 * The cabin board: who of a camp week has no cabin yet, and who sleeps where. People move by dragging, or by choosing
 * them and a cabin, which works with a keyboard and on a tablet too. campit/cmp_camp/cabins.py says who fits, and each
 * move is saved at once.
 */

frappe.pages["camp-cabin-board"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Cabin Board"),
		single_column: true,
	});
	frappe.require("/assets/campit/js/cabin_dialogs.js", () => {
		wrapper.board = new CabinBoard(page);
		wrapper.board.open(frappe.get_route()[1]);
	});
};

// Again on each visit, because a registration or a cabin can have changed since.
frappe.pages["camp-cabin-board"].on_page_show = function (wrapper) {
	wrapper.board?.open(frappe.get_route()[1]);
};

// What puts people into one group: [the key, the name of the group].
const GROUPINGS = {
	Household: (person) => [person.household, person.household_name],
	Age: (person) => [person.age, person.age !== null && get_age(person)],
	Grade: (person) => [person.grade, person.grade && __(person.grade)],
	Church: (person) => [person.church, person.church],
};

const { escape_html } = frappe.utils;
const get_age = (person) => __("Age {0}", [person.age]);
// Neither accents nor capital letters matter in a search.
const to_search = (text) =>
	(text || "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();

class CabinBoard {
	constructor(page) {
		this.page = page;
		this.chosen = new Set();
		this.$body = $(`
			<div class="cabin-board">
				<p class="text-p-sm text-ink-gray-6">
					${__("Choose people, then a cabin, or drag them there.")}
					<span class="cabin-board-keys">${__(
						"On a keyboard, the space bar chooses and Enter opens the list of cabins."
					)}</span>
				</p>
				<div class="cabin-board-content"></div>
				<div class="cabin-board-bar" hidden>
					<strong role="status"></strong>
				</div>
			</div>`).appendTo(page.body);
		this.$content = this.$body.find(".cabin-board-content");
		this.$bar = this.$body.find(".cabin-board-bar");
		this.make_filters();
		this.make_bar();
		this.listen();
	}

	make_filters() {
		this.session = this.page.add_field({
			fieldname: "session",
			fieldtype: "Link",
			options: "Cmp Session",
			label: __("Camp Week"),
			change: () => {
				const name = this.session.get_value();
				if (name && name !== this.name) frappe.set_route("camp-cabin-board", name);
			},
		});
		const add_filter = (field) =>
			this.page.add_field({ ...field, change: () => this.filter() });
		this.search = add_filter({ fieldname: "search", fieldtype: "Data", label: __("Search") });
		this.search.$input.on("input", () => this.filter());
		this.church = add_filter({
			fieldname: "church",
			fieldtype: "Select",
			label: __("Church or Group"),
		});
		this.gender = add_filter({
			fieldname: "gender",
			fieldtype: "Select",
			label: __("Girls or Boys"),
			options: [
				{ value: "", label: __("Girls and Boys") },
				{ value: "Female", label: __("Girls") },
				{ value: "Male", label: __("Boys") },
			],
		});
		this.grouping = add_filter({
			fieldname: "grouping",
			fieldtype: "Select",
			label: __("Group By"),
			options: [
				{ value: "Household", label: __("By Household") },
				{ value: "Age", label: __("By Age") },
				{ value: "Grade", label: __("By Grade") },
				{ value: "Church", label: __("By Church or Group") },
			],
			default: "Household",
		});
	}

	make_bar() {
		const add = (label, onclick, variant) =>
			frappe.ui.button({ label, onclick, variant }).appendTo(this.$bar);
		add(__("Move"), () => this.open_dialog(), "solid");
		this.$take_out = add(__("Take Out"), () => this.place([...this.chosen], ""));
		this.$open = add(__("Open Registration"), () =>
			frappe.set_route("Form", "Cmp Registration", [...this.chosen][0])
		);
		add(__("Clear"), () => this.choose([...this.chosen], false), "ghost");
	}

	listen() {
		const get_names = (element) => element.dataset.people.split(" ");
		this.$body
			.on("change", "input[data-people]", ({ target }) =>
				this.choose(get_names(target), target.checked)
			)
			.on("keydown", "input[data-people]", (event) => {
				if (event.key === "Escape") this.choose([...this.chosen], false);
				if (event.key !== "Enter") return;
				event.preventDefault();
				if (!this.chosen.size) this.choose(get_names(event.target), true);
				this.open_dialog();
			})
			.on("click", ".cabin-put", ({ currentTarget }) =>
				this.place([...this.chosen], currentTarget.closest("[data-cabin]").dataset.cabin)
			)
			.on("dragstart", "[draggable]", (event) => {
				const names = get_names(event.currentTarget.querySelector("input"));
				// Whoever is chosen comes along with one of them.
				const is_chosen = names.every((name) => this.chosen.has(name));
				this.dragged = is_chosen ? [...this.chosen] : names;
				const { dataTransfer } = event.originalEvent;
				dataTransfer.effectAllowed = "move";
				// Firefox drags nothing without data. No name leaves the page.
				dataTransfer.setData("text/plain", " ");
				if (this.dragged.length > 1) this.show_number_at_pointer(dataTransfer);
			})
			.on("dragend", () => {
				this.dragged = null;
				this.$body.find(".is-over").removeClass("is-over");
			})
			.on("dragover", "[data-cabin]", (event) => {
				if (!this.dragged) return;
				event.preventDefault();
				event.originalEvent.dataTransfer.dropEffect = "move";
				this.$body.find(".is-over").not(event.currentTarget).removeClass("is-over");
				event.currentTarget.classList.add("is-over");
			})
			.on("drop", "[data-cabin]", (event) => {
				if (!this.dragged) return;
				event.preventDefault();
				this.place(this.dragged, event.currentTarget.dataset.cabin);
			});
	}

	show_number_at_pointer(dataTransfer) {
		const label = $(`<div class="cabin-board-drag">${this.dragged.length}</div>`).appendTo(
			this.$body
		);
		dataTransfer.setDragImage(label[0], 0, 0);
		// The browser has its picture of it as soon as the drag begins.
		setTimeout(() => label.remove());
	}

	async open(name) {
		if (!name) {
			name = await this.get_next_session();
			if (!name) return this.show_empty();
			frappe.route_flags.replace_route = true;
			return frappe.set_route("camp-cabin-board", name);
		}
		if (name !== this.name) {
			this.name = name;
			this.board = null;
			this.chosen.clear();
			this.$content.empty();
			this.session.set_value(name);
		}
		return this.load();
	}

	// The camp week that is running or comes next, or else the last one.
	async get_next_session() {
		const get_first = async (values) => {
			const [week] = await frappe.db.get_list("Cmp Session", { limit: 1, ...values });
			return week?.name;
		};
		const coming = await get_first({
			filters: { end_date: [">=", frappe.datetime.get_today()] },
			order_by: "start_date asc, name asc",
		});
		return coming || get_first({ order_by: "start_date desc, name asc" });
	}

	show_empty() {
		this.$content.empty().append(
			frappe.ui.empty_state({
				icon: "calendar-days",
				title: __("No camp week yet"),
				description: __("Add a camp week, and its people show here."),
				actions: [
					{ label: __("New Camp Week"), onclick: () => frappe.new_doc("Cmp Session") },
				],
			})
		);
	}

	async load() {
		const { name } = this;
		const board = await campit.get_board(name);
		// The user can have opened another camp week by now.
		if (name !== this.name) return;
		this.board = board;
		this.people = new Map(board.people.map((person) => [person.registration, person]));
		this.offer_churches();
		this.filter();
	}

	offer_churches() {
		const chosen = this.church.get_input_value();
		const names = this.board.people.map((person) => person.church).filter(Boolean);
		const churches = [...new Set(names)].sort((one, other) => one.localeCompare(other));
		this.church.df.options = [
			{ value: "", label: __("Every Church or Group") },
			...churches.map((church) => ({ value: church, label: church })),
		];
		this.church.refresh();
		this.church.set_input(churches.includes(chosen) ? chosen : "");
	}

	filter() {
		if (!this.board) return;
		const search = to_search(this.search.get_input_value());
		const church = this.church.get_input_value();
		const gender = this.gender.get_input_value();
		const is_shown = (person) =>
			to_search(`${person.name} ${person.household_name || ""}`).includes(search) &&
			(!church || person.church === church) &&
			(!gender || [gender, "Unverified"].includes(person.gender));
		const shown = this.board.people.filter(is_shown).map((person) => person.registration);
		this.shown = new Set(shown);
		// Nobody moves whom the office does not see.
		this.chosen = new Set([...this.chosen].filter((name) => this.shown.has(name)));
		this.render(gender);
	}

	render(gender) {
		const focused = document.activeElement?.dataset?.people;
		const scrolled = this.$content.find(".cabin-board-waiting").scrollTop();
		const cabins = this.board.cabins.filter(
			(cabin) => !gender || ["Mixed", gender].includes(cabin.gender)
		);
		const none = frappe.ui.empty_state.html({
			icon: "bed-double",
			title: __("No cabin yet"),
			description: __("Add your cabins in the list Cabins."),
		});
		this.$content.html(`
			${this.get_waiting()}
			<div class="cabin-board-cabins">
				${cabins.map((cabin) => this.get_card(cabin)).join("") || none}
			</div>`);
		this.$content.find(".cabin-board-waiting").scrollTop(scrolled);
		this.show_chosen();
		if (focused) this.$content.find(`input[data-people="${focused}"]`).trigger("focus");
	}

	// Those in `cabin`, or without one, whom the filters show.
	get_people(cabin, is_staff) {
		return this.board.people.filter(
			(person) =>
				(person.cabin || "") === cabin &&
				Boolean(person.is_staff) === is_staff &&
				this.shown.has(person.registration)
		);
	}

	get_waiting() {
		const [staff, campers] = [true, false].map((is_staff) => this.get_people("", is_staff));
		const has_any = this.board.people.some((person) => !person.cabin);
		const lists = [
			staff.length ? this.get_list(__("Staff"), staff) : "",
			campers.length ? `<h3>${__("Campers")}</h3>${this.get_groups(campers)}` : "",
		].join("");
		const none = has_any ? __("Nobody here fits the filter.") : __("Everyone has a cabin.");
		return `
			<section class="cabin-board-waiting" data-cabin="">
				<header>
					<h2 class="text-base-semibold text-ink-gray-9">
						${__("Without a {0}", [escape_html(__(this.board.cabin_label))])}
					</h2>
					<span class="text-sm text-ink-gray-6">${staff.length + campers.length}</span>
				</header>
				${lists || `<p class="text-p-sm text-ink-gray-6">${none}</p>`}
			</section>`;
	}

	// Each group with a box that chooses all of it. A household of one needs none.
	get_groups(people) {
		const grouping = this.grouping.get_input_value() || "Household";
		const groups = new Map();
		for (const person of people) {
			const [key, name] = GROUPINGS[grouping](person);
			if (!groups.has(key)) groups.set(key, { name, people: [] });
			groups.get(key).people.push(person);
		}
		let entries = [...groups.entries()];
		if (grouping !== "Household") entries = entries.sort(compare_groups);
		return entries
			.map(([_key, { name, people }]) => {
				const rows = `<ul>${people.map((person) => this.get_row(person)).join("")}</ul>`;
				if (grouping === "Household" && people.length === 1) return rows;
				const names = people.map((person) => person.registration).join(" ");
				return `
					<div class="cabin-group">
						<label class="cabin-group-head" draggable="true">
							<input type="checkbox" data-people="${names}">
							<span class="text-sm-medium text-ink-gray-8">${escape_html(name || __("Not known"))}</span>
							<span class="text-sm text-ink-gray-6">${people.length}</span>
						</label>
						${rows}
					</div>`;
			})
			.join("");
	}

	get_card(cabin) {
		const [staff, campers] = [true, false].map((is_staff) =>
			this.get_people(cabin.name, is_staff)
		);
		const inside = this.board.people.filter((person) => person.cabin === cabin.name).length;
		const hidden = inside - staff.length - campers.length;
		const notes = [
			cabin.elsewhere && __("From another camp week: {0}", [cabin.elsewhere]),
			hidden && __("Hidden by the filter: {0}", [hidden]),
		].filter(Boolean);
		const about = [cabin.area, cabin.who].filter(Boolean).map(escape_html).join(" · ");
		const name = escape_html(cabin.name);
		const link = frappe.utils.get_form_link("Cmp Cabin", cabin.name);
		const label = escape_html(__("Put the chosen people into {0}", [cabin.name]));
		return `
			<section class="cabin-card" data-cabin="${name}">
				<header>
					<h2 class="text-base-semibold text-ink-gray-9"><a href="${link}">${name}</a></h2>
					${get_count(cabin)}
				</header>
				<div class="cabin-about text-sm text-ink-gray-6">
					<span>${about}</span>
					${frappe.ui.button.html({
						label: __("Put Here"),
						css_class: "cabin-put",
						attrs: { "aria-label": label },
					})}
				</div>
				${staff.length ? this.get_list(__("Staff"), staff) : ""}
				${campers.length ? this.get_list(__("Campers"), campers) : ""}
				${notes.map((note) => `<p class="text-p-sm text-ink-gray-6">${note}</p>`).join("")}
			</section>`;
	}

	choose(names, is_on) {
		names.forEach((name) => (is_on ? this.chosen.add(name) : this.chosen.delete(name)));
		this.show_chosen();
	}

	show_chosen() {
		for (const input of this.$content.find("input[data-people]")) {
			const names = input.dataset.people.split(" ");
			const count = names.filter((name) => this.chosen.has(name)).length;
			input.checked = count === names.length;
			input.indeterminate = count > 0 && count < names.length;
			input.closest("li")?.classList.toggle("is-chosen", input.checked);
		}
		const people = [...this.chosen].map((name) => this.people.get(name));
		this.$body.toggleClass("has-chosen", people.length > 0);
		this.$bar.prop("hidden", !people.length);
		this.$bar.find("[role=status]").text(__("Chosen: {0}", [people.length]));
		this.$take_out.toggle(people.some((person) => person.cabin));
		this.$open.toggle(people.length === 1);
	}

	open_dialog() {
		campit.open_cabin_dialog({
			session: this.name,
			registrations: [...this.chosen],
			board: this.board,
			on_done: (result) => this.show_result(result),
		});
	}

	async place(names, cabin) {
		if (this.is_moving) return;
		const people = names.map((name) => this.people.get(name));
		this.is_moving = true;
		this.$content.attr("aria-busy", "true");
		try {
			const result = await campit.place_people({ session: this.name, people, cabin });
			await this.show_result(result);
		} catch {
			// Frappe has said what went wrong. Somebody may have moved all the same.
			await this.load();
		} finally {
			this.is_moving = false;
			this.$content.removeAttr("aria-busy");
		}
	}

	// Whoever did not fit stays chosen, for another cabin.
	show_result({ refused }) {
		this.chosen = new Set(refused.map((row) => row.registration));
		return this.load();
	}

	get_list(title, people) {
		return `<h3>${title}</h3><ul>${people
			.map((person) => this.get_row(person))
			.join("")}</ul>`;
	}

	get_row(person) {
		const badges = [
			person.status === "Pending" && get_badge(__("Pending"), "blue"),
			person.gender === "Unverified" && get_badge(__("Girl or boy not known"), "amber"),
			!person.is_cleared && get_badge(__("Staff checks not complete"), "amber"),
			person.is_outside && get_badge(__("Other age or grade"), "amber"),
		].filter(Boolean);
		const warning = `<span class="text-ink-red-8">${escape_html(person.warning)}</span>`;
		return `
			<li draggable="true">
				<label>
					<input type="checkbox" data-people="${person.registration}">
					<span class="cabin-person text-sm text-ink-gray-6">
						<span class="text-base-medium text-ink-gray-9">${escape_html(person.name)}</span>
						<span>${escape_html(this.get_about(person))}</span>
						${badges.length ? `<span>${badges.join(" ")}</span>` : ""}
						${person.roommate_request ? this.get_request(person) : ""}
						${person.warning ? warning : ""}
					</span>
				</label>
			</li>`;
	}

	// Such as "Girl, Age 9, Grade 4, Hill Chapel". A cabin for girls says the first word for all of them.
	get_about(person) {
		const [girl, boy] = person.is_staff ? [__("Woman"), __("Man")] : [__("Girl"), __("Boy")];
		const cabin = this.board.cabins.find(({ name }) => name === person.cabin);
		return [
			person.is_staff && __(person.selection),
			cabin?.gender !== person.gender && { Female: girl, Male: boy }[person.gender],
			!person.is_staff && person.age !== null && get_age(person),
			person.grade && !person.is_staff && __(person.grade),
			person.church,
			person.bed_label && __("Bed: {0}", [person.bed_label]),
		]
			.filter(Boolean)
			.join(", ");
	}

	// What the family wrote, and what became of it where the text names somebody for certain.
	get_request({ roommate_request, is_met, friends, cabin }) {
		const wish = `<span>${escape_html(__("Asked for: {0}", [roommate_request]))}</span>`;
		if (!friends.length) return wish;

		const badge = is_met ? get_badge(__("Met"), "green") : get_badge(__("Not Met"), "amber");
		const apart = friends
			.map((name) => this.people.get(name))
			.filter((friend) => !cabin || friend.cabin !== cabin)
			.map((friend) =>
				friend.cabin
					? __("{0} is in {1}.", [friend.name, friend.cabin])
					: __("{0} has no cabin yet.", [friend.name])
			);
		return `${wish}<span>${badge} ${escape_html(apart.join(" "))}</span>`;
	}
}

const get_badge = (label, theme) => frappe.ui.badge.html({ label, theme, size: "sm" });

// How full a cabin is, with a word that does not need the color.
function get_count(cabin) {
	const over = cabin.capacity ? cabin.taken - cabin.capacity : -1;
	const word =
		over > 0 ? get_badge(__("Too many: {0}", [over]), "red") : get_badge(__("Full"), "gray");
	return `
		<span class="cabin-count text-sm-medium text-ink-gray-8">
			${over < 0 ? "" : word} ${campit.get_bed_count(cabin)}
		</span>`;
}

// Ages and grades in their order, churches by name, and those without one last.
function compare_groups([one], [other]) {
	if (!one !== !other) return one ? -1 : 1;
	const to_text = (key) => String(key).replace("Kindergarten", "Grade 0");
	return to_text(one).localeCompare(to_text(other), undefined, { numeric: true });
}
