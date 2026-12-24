import { toast, type DropdownOption } from "frappe-ui";

import { boot } from "./boot";
import { emptyCart } from "./pages/register/cart";
import { emptyDraft } from "./pages/serve/draft";
import { __ } from "./translate";

const everyone = [
	{ label: __("Home"), icon: "lucide-house", route: "/" },
	{ label: __("Register"), icon: "lucide-calendar-plus", route: "/register" },
	{ label: __("Forms"), icon: "lucide-clipboard-list", route: "/forms" },
];
/** Only for those who have such a page. */
export const extras = [
	...(boot.has_staff_page ? [{ label: __("Staff"), icon: "lucide-id-card", route: "/serve" }] : []),
	...(boot.leads_group ? [{ label: __("Group"), icon: "lucide-users-round", route: "/group" }] : []),
];

/** The side bar. */
export const pages = [...everyone, ...extras];

/** The phone's tab bar. Two extras share one tab, so that there are never more than five. */
export const sharesTab = extras.length > 1;
export const tabs = [
	...everyone,
	...(sharesTab ? [{ ...extras[0], label: __("Serving"), icon: "lucide-hand-heart" }] : extras),
];

export const openOffice = (): void => window.location.assign("/desk");

/** The last lines of the menu under the user's name, in both parts of the app. */
const forEveryone: DropdownOption[] = [
	{
		label: __("Office tools"),
		icon: "lucide-layout-dashboard",
		condition: () => boot.user.has_desk_access,
		onClick: openOffice,
	},
	{ label: __("Sign out"), icon: "lucide-log-out", onClick: signOut },
];

/** The menu of a family. */
export const userMenu: DropdownOption[] = [
	{
		label: __("Family"),
		icon: "lucide-users",
		// Not before the camp knows this user.
		condition: () => boot.account.state === "ready",
		route: "/family",
	},
	{
		label: __("Your account"),
		icon: "lucide-wallet",
		condition: () => boot.account.state === "ready" && !!boot.has_account,
		route: "/account",
	},
	{
		label: __("Staff tools"),
		icon: "lucide-tent-tree",
		condition: () => boot.account.state === "ready" && boot.has_staff_app,
		route: "/staff",
	},
	...forEveryone,
];

/** Whether the family's part of the app has something for this user. A nurse without a family has only work here. */
export const hasFamilyApp = boot.has_family || boot.roles.includes("Camp User");

/** The menu of the staff app (pages/staff/). */
export const staffMenu: DropdownOption[] = [
	{ label: __("My Family"), icon: "lucide-users", condition: () => hasFamilyApp, route: "/" },
	...forEveryone,
];

/** Longer than usual, in ms: on a shared computer the next person could go on as this user. */
const SIGN_OUT_FAILED = { duration: 10_000 };

export async function signOut(): Promise<void> {
	const answer = await fetch("/api/method/logout", {
		method: "POST",
		headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
	}).catch(() => null);
	if (answer?.ok) {
		emptyCart();
		emptyDraft();
		window.location.assign("/camp");
	} else if (answer)
		toast.error(__("You are still signed in. Load this page again, and then sign out."), SIGN_OUT_FAILED);
	else toast.error(__("There is no internet connection. You are still signed in."), SIGN_OUT_FAILED);
}
