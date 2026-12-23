import type { App } from "vue";

import { boot } from "./boot";

/** Translate *text* the way Frappe's __() does, with {0} placeholders. */
export function __(text: string, replace?: (string | number)[]): string {
	let translated = boot.translations[text] || text;
	if (replace) {
		translated = translated.replace(/{(\d+)}/g, (match, index) =>
			replace[index] === undefined ? match : String(replace[index]),
		);
	}
	return translated;
}

export const translation = {
	install(app: App) {
		app.config.globalProperties.__ = __;
	},
};

declare module "vue" {
	interface ComponentCustomProperties {
		__: typeof __;
	}
}
