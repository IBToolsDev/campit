/** The camp does not know this user yet, whose account has these names. */
export interface AboutYou {
	state: "about_you";
	first_name: string;
	last_name: string | null;
	/** What a yes to texts means. */
	text_terms: string;
}

/** Another family put this user's address on a person in their household, with these adults. */
export interface Invitation {
	state: "invited";
	person: string;
	family_name: string;
	adults: string[];
}

/** The camp has to say who this user is. They can reach it here. */
export interface OfficeLinks {
	state: "office";
	email: string | null;
	phone: string | null;
}

/** What camp_app.py puts in the page as it loads (campit/web_app.py). */
export interface Boot {
	camp: { name: string; logo: string };
	/** Free shows no money at all. */
	payment_mode: "Free" | "Pay at Camp" | "Online";
	/** Such as "USD". Only when families pay for camp. */
	currency?: string | null;
	/** Each one that is off hides its part of the app. */
	switches: Record<
		"enable_health_center" | "enable_staff_hiring" | "enable_decisions" | "security_codes",
		boolean
	>;
	user: { first_name: string; full_name: string; image: string | null; has_desk_access: boolean };
	/** Whether the app opens, or what comes first (campit/accounts.py). */
	account: { state: "ready" } | AboutYou | Invitation | OfficeLinks;
	/** Whether the user sees the account of their household. Only when families pay for camp. */
	has_account?: boolean;
	/** Whether the camp named the user the leader of a church group. */
	leads_group: boolean;
	/** Whether the user applied to serve in this season, or serves in a camp week that is not over. */
	has_staff_page: boolean;
	/** Whether the camp takes applications to serve now. */
	takes_applications: boolean;
	/** Whether the user is in a household. */
	has_family: boolean;
	/** Whether the user has work in the staff app now, or reads there why not (campit/staff_app.py). */
	has_staff_app: boolean;
	/** Whether the app opens there: someone without a family came to work. */
	starts_in_staff_app: boolean;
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
