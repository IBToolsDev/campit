import { toast, type DropdownOption } from "frappe-ui";

import { boot } from "./boot";
import { emptyCart } from "./pages/register/cart";
import { __ } from "./translate";

/** The pages of the phone's tab bar and the side bar. */
export const pages = [
	{ label: __("Home"), icon: "lucide-house", route: "/" },
	{ label: __("Register"), icon: "lucide-calendar-plus", route: "/register" },
	{ label: __("Forms"), icon: "lucide-clipboard-list", route: "/forms" },
	...(boot.leads_group ? [{ label: __("Group"), icon: "lucide-users-round", route: "/group" }] : []),
];

/** The menu under the user's name. */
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
		label: __("Office tools"),
		icon: "lucide-layout-dashboard",
		condition: () => boot.user.has_desk_access,
		onClick: () => window.location.assign("/desk"),
	},
	{ label: __("Sign out"), icon: "lucide-log-out", onClick: signOut },
];

/** Longer than usual, in ms: on a shared computer the next person could go on as this user. */
const SIGN_OUT_FAILED = { duration: 10_000 };

async function signOut(): Promise<void> {
	const answer = await fetch("/api/method/logout", {
		method: "POST",
		headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
	}).catch(() => null);
	if (answer?.ok) {
		emptyCart();
		window.location.assign("/camp");
	} else if (answer)
		toast.error(__("You are still signed in. Load this page again, and then sign out."), SIGN_OUT_FAILED);
	else toast.error(__("There is no internet connection. You are still signed in."), SIGN_OUT_FAILED);
}
