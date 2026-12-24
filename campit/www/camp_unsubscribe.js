// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The button of /camp/unsubscribe. Only a person presses it: a mail scanner that opens the link changes nothing.
(() => {
	const ask = document.getElementById("ask");
	if (!ask) return;
	const page = JSON.parse(document.getElementById("page").textContent);
	const stopped = document.getElementById("stopped");
	const button = ask.querySelector("button");
	const error = ask.querySelector("[role=alert]");

	button.addEventListener("click", async () => {
		if (button.getAttribute("aria-disabled") === "true") return;
		button.setAttribute("aria-disabled", "true");
		error.hidden = true;
		const problem = await stop();
		button.removeAttribute("aria-disabled");
		if (problem) {
			error.textContent = problem;
			error.hidden = false;
			return;
		}
		ask.hidden = true;
		stopped.hidden = false;
		stopped.querySelector("h1").focus();
	});

	/** Ask the site to stop the emails. Returns what is wrong, or "". */
	async function stop() {
		try {
			const response = await fetch("/api/method/campit.unsubscribe.unsubscribe", {
				method: "POST",
				// The link says for whom, whoever is signed in on this device.
				credentials: "omit",
				headers: { "Content-Type": "application/json", Accept: "application/json" },
				body: JSON.stringify({ query: page.query }),
			});
			if (response.ok) return "";
			return response.status === 429 ? page.too_many : page.failed;
		} catch {
			return page.no_connection;
		}
	}
})();
