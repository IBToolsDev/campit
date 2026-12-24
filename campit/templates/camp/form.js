// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/* The form of a page for guests, with the questions that the camp made (questions.html). The server checks every
   answer and says what is wrong.

   Its button sends the answers to *method*, with what *getValues* gives. A refusal of a kind in *fields* shows at
   that field. *credentials* is "omit" for a page that does not care who is signed in on this device. */
function sendForm(
	method,
	{ getValues = () => ({}), fields = {}, credentials = "same-origin" } = {}
) {
	const form = document.querySelector("form");
	if (!form) return;
	const get = (id) => document.getElementById(id);
	const page = JSON.parse(get("page").textContent);
	const questions = [...form.querySelectorAll("[data-question]")];
	const button = form.querySelector(".main-action");
	const problem = form.querySelector("[role=alert]");

	form.addEventListener("change", showQuestions);
	showQuestions();

	form.addEventListener("submit", async (event) => {
		event.preventDefault();
		if (button.getAttribute("aria-disabled") === "true") return;
		clearProblems();
		button.setAttribute("aria-disabled", "true");
		try {
			await send();
		} finally {
			button.removeAttribute("aria-disabled");
		}
	});

	/** A question with a condition shows only after its answer, by the rule in campit/cmp_camp/questions.py. */
	function showQuestions() {
		for (const question of questions) {
			const { after, answer } = question.dataset;
			const source = questions.find((one) => one.dataset.question === after);
			question.hidden = Boolean(after) && !(source && getAnswers(source).includes(answer));
		}
	}

	function getAnswers(question) {
		const ticked = [...question.querySelectorAll("input:checked")].map((box) => box.value);
		if (question.dataset.type === "Check") return [ticked.length ? "Yes" : "No"];
		if (question.dataset.type === "Multi Select") return ticked;
		return [question.querySelector("input, select, textarea").value.trim()];
	}

	async function send() {
		const shown = questions.filter((question) => !question.hidden);
		const answers = shown.map((question) => {
			const values = getAnswers(question);
			const isList = question.dataset.type === "Multi Select";
			return [question.dataset.question, isList ? values : values[0]];
		});
		const response = await fetch(`/api/method/${method}`, {
			method: "POST",
			credentials,
			headers: {
				"Content-Type": "application/json",
				Accept: "application/json",
				...(page.csrf_token && { "X-Frappe-CSRF-Token": page.csrf_token }),
			},
			body: JSON.stringify({ ...getValues(), answers: Object.fromEntries(answers) }),
		}).catch(() => null);
		if (!response) return showProblem(page.no_connection);
		if (response.ok) return showThanks();
		if (response.status === 429) return showProblem(page.too_many);

		const answer = await response.json().catch(() => ({}));
		const errors = Object.entries(answer.answer_errors?.errors || {});
		if (!errors.length) return showProblem(getMessage(answer), fields[answer.exc_type]);
		// From the last to the first, where the keyboard then goes.
		for (const [name, error] of errors.reverse()) showProblem(error, `question-${name}`);
		problem.textContent = page.check;
		problem.hidden = false;
	}

	function showThanks() {
		get("ask").hidden = true;
		get("sent").hidden = false;
		get("sent").querySelector("h1").focus();
	}

	function showProblem(message, id) {
		const error = (id && get(`${id}-error`)) || problem;
		error.textContent = message;
		error.hidden = false;
		if (error === problem) return;
		get(id).setAttribute("aria-invalid", "true");
		get(id).focus();
	}

	function clearProblems() {
		for (const error of form.querySelectorAll(".error")) error.hidden = true;
		for (const field of form.querySelectorAll("[aria-invalid]"))
			field.removeAttribute("aria-invalid");
	}

	/** The words of the refusal as plain text. */
	function getMessage(answer) {
		if (!answer._server_messages) return page.failed;
		const [message] = JSON.parse(answer._server_messages);
		return new DOMParser().parseFromString(JSON.parse(message).message, "text/html").body
			.textContent;
	}
}
