/** What camp_app.py puts in the page as it loads (campit/web_app.py). */
export interface Boot {
	camp: { name: string; logo: string };
	/** Free shows no money at all. */
	payment_mode: "Free" | "Pay at Camp" | "Online";
	/** Each one that is off hides its part of the app. */
	switches: Record<
		"enable_health_center" | "enable_staff_hiring" | "enable_decisions" | "security_codes",
		boolean
	>;
	user: { first_name: string; full_name: string; image: string | null; has_desk_access: boolean };
	/** The user's Camp roles, such as "Camp Staff". */
	roles: string[];
	translations: Record<string, string>;
}

declare global {
	interface Window {
		campit: Boot;
	}
}

export const boot: Boot = window.campit;
