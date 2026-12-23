// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The states of /camp/sign-in. Frappe's login and reset_password do the work, as on Frappe's own page.
(() => {
	const page = JSON.parse(document.getElementById("page").textContent);
	const get = (id) => document.getElementById(id);
	const sections = [...document.querySelectorAll("main > section")];

	// The states that have an address of their own, so that the back button works.
	const getState = () => location.hash.slice(1);
	addEventListener("hashchange", () => show(getState()));
	document.addEventListener("click", (event) => {
		const link = event.target.closest('a[href^="#"]');
		if (link) show(link.hash.slice(1));
	});
	if (getState()) show(getState());

	get("show-password")?.addEventListener("click", ({ target }) => {
		const isShown = target.getAttribute("aria-pressed") === "true";
		target.setAttribute("aria-pressed", String(!isShown));
		get("pwd").type = isShown ? "password" : "text";
	});

	// The sample logins of a demo site.
	get("demo")?.addEventListener("click", async ({ target }) => {
		const { login } = target.dataset;
		if (!login) return;
		const error = get("demo").querySelector("[role=alert]");
		error.hidden = true;
		try {
			const { message } = await call("campit.setup.demo.sign_in", { login });
			location.assign(message);
		} catch (problem) {
			if (!(problem instanceof Problem)) throw problem;
			error.textContent = problem.message;
			error.hidden = false;
		}
	});

	// Frappe's name for this sign-in while it waits for the code.
	let waitingSignIn = "";

	onSubmit("sign-in", async () => {
		const usr = getValue("usr", page.need_email);
		const pwd = getValue("pwd", page.need_password, (text) => text);
		await signIn({ usr, pwd }, page.wrong_password);
	});
	onSubmit("code", async () => {
		const otp = getValue("otp", page.need_code);
		await signIn({ otp, tmp_id: waitingSignIn }, page.wrong_code);
	});
	onSubmit("create-account", async () => {
		const full_name = getValue("full_name", page.need_name);
		const email = getEmail("email");
		await call("campit.accounts.create_account", { full_name, email });
		showSent(page.account_text.replace("{0}", email));
	});
	onSubmit("forgot-password", async () => {
		const user = getEmail("user");
		await call("frappe.core.doctype.user.user.reset_password", { user });
		showSent(page.password_text.replace("{0}", user));
	});

	/** What is wrong, and the id of its field, or "" for the whole form. */
	class Problem extends Error {
		constructor(message, field = "") {
			super(message);
			this.field = field;
		}
	}

	async function signIn(values, refused) {
		const answer = await call("login", values, refused);
		if (answer.verification) askForCode(answer);
		else if (answer.message === "Password Reset") showSent(page.old_password_text);
		else location.assign(page.next);
	}

	function askForCode({ verification, tmp_id }) {
		waitingSignIn = tmp_id;
		const fromApp = verification.method === "OTP App" ? page.code_from_app : "";
		get("code-prompt").textContent = verification.setup
			? verification.prompt || fromApp
			: page.no_code;
		get("otp").value = "";
		show("code");
		get("otp").focus();
	}

	function showSent(text) {
		get("email-sent-text").textContent = text;
		show("email-sent");
	}

	function show(id) {
		const shown = sections.find((section) => section.id === id) || get("sign-in");
		for (const section of sections) section.hidden = section !== shown;
		shown.querySelector("h1").focus();
	}

	function onSubmit(id, send) {
		const form = get(id)?.querySelector("form");
		form?.addEventListener("submit", async (event) => {
			event.preventDefault();
			const button = form.querySelector(".main-action");
			if (button.getAttribute("aria-disabled") === "true") return;
			clearProblems(form);
			button.setAttribute("aria-disabled", "true");
			try {
				await send();
			} catch (problem) {
				if (!(problem instanceof Problem)) throw problem;
				showProblem(form, problem);
			} finally {
				button.removeAttribute("aria-disabled");
			}
		});
	}

	function clearProblems(form) {
		for (const error of form.querySelectorAll(".error")) error.hidden = true;
		for (const input of form.querySelectorAll("input")) input.removeAttribute("aria-invalid");
	}

	function showProblem(form, { message, field }) {
		const error = field ? get(`${field}-error`) : form.querySelector("[role=alert]");
		error.textContent = message;
		error.hidden = false;
		if (!field) return;
		get(field).setAttribute("aria-invalid", "true");
		get(field).focus();
	}

	function getValue(id, problem, tidy = (text) => text.trim()) {
		const value = tidy(get(id).value);
		if (!value) throw new Problem(problem, id);
		return value;
	}

	function getEmail(id) {
		const email = getValue(id, page.need_email).toLowerCase();
		if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Problem(page.need_email, id);
		return email;
	}

	async function call(method, values, refused) {
		const response = await fetch(`/api/method/${method}`, {
			method: "POST",
			headers: { "Content-Type": "application/json", Accept: "application/json" },
			body: JSON.stringify(values),
		}).catch(() => {
			throw new Problem(page.no_connection);
		});
		const answer = await response.json().catch(() => ({}));
		if (response.ok) return answer;

		if (response.status === 429) throw new Problem(page.too_many);
		const isRefused = response.status === 401 || answer.exc_type === "ExpiredLoginException";
		const field = { InvalidEmailAddressError: "email", InvalidNameError: "full_name" }[
			answer.exc_type
		];
		throw new Problem(getMessage(answer) || (isRefused && refused) || page.failed, field);
	}

	/** The words of Frappe's own refusal, such as "Your account has been locked", as plain text. */
	function getMessage(answer) {
		if (!answer._server_messages) return "";
		const [message] = JSON.parse(answer._server_messages);
		return new DOMParser().parseFromString(JSON.parse(message).message, "text/html").body
			.textContent;
	}
})();
