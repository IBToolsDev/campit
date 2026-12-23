import vue from "@vitejs/plugin-vue";
import frappeui from "frappe-ui/vite";
import { readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";

/** Safari shows nothing of a page with up to 200 characters of text until all its files are there. The opening
 * screen has only a drawing, so these characters without a width make up for it. */
const TEXT_FOR_SAFARI = `<span aria-hidden="true">${"&#8203;".repeat(201)}</span>`;

/** The tent of the opening screen is part of the page itself, and the stylesheet comes after it, because a
 * browser shows nothing that is below a stylesheet until that has loaded. */
const openingScreen = {
	name: "opening-screen",
	transformIndexHtml(html) {
		const tent = readFileSync(new URL("./src/drawings/tent.svg", import.meta.url), "utf8");
		const [stylesheet] = html.match(/<link rel="stylesheet"[^>]*>/);
		return html
			.replace(stylesheet, "")
			.replace("<!-- stylesheet -->", stylesheet)
			.replace("<!-- tent.svg -->", tent + TEXT_FOR_SAFARI);
	},
};

export default defineConfig({
	plugins: [
		frappeui({
			frontendRoute: "/camp",
			buildConfig: {
				outDir: "../campit/public/frontend",
				baseUrl: "/assets/campit/frontend/",
				indexHtmlPath: "../campit/www/camp_app.html",
			},
		}),
		vue(),
		openingScreen,
	],
	resolve: {
		alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
	},
});
