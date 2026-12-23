/** What camp_app.py puts in the page as it loads (campit/web_app.py). */
export interface Boot {
	camp: { name: string; logo: string };
	user: { first_name: string; full_name: string; image: string | null; has_desk_access: boolean };
	translations: Record<string, string>;
}

declare global {
	interface Window {
		campit: Boot;
	}
}

export const boot: Boot = window.campit;
