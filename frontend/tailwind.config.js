import preset, { content } from "frappe-ui/tailwind";

export default {
	presets: [preset],
	content: [...content, "./index.html", "./src/**/*.{vue,js,ts}"],
	theme: {
		extend: {
			// The camp's color, made easy to read (src/style.css).
			colors: { accent: "var(--accent)" },
		},
	},
};
