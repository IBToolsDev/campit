import { shellScrollContainer, toast } from "frappe-ui";
import { h, ref, type Component } from "vue";
import {
	createRouter,
	createWebHistory,
	isNavigationFailure,
	NavigationFailureType,
	START_LOCATION,
} from "vue-router";

import { boot } from "./boot";
import LoadState from "./components/LoadState.vue";
import { isPaid } from "./money";
import { __ } from "./translate";

declare module "vue-router" {
	interface RouteMeta {
		title: string;
	}
}

/** Whether the page that the app opened with is still the one on screen. */
export let isFirstPage = true;

/** Takes the place of a page whose code did not come. An update of Campit removes the old files, so a tab from
 * before it loads the app again by itself. Not on the first page: the app is new there, and this would never
 * end. */
const didNotLoad: Component = {
	setup() {
		const isOpeningAgain = !isFirstPage && openAgain();
		return () => h(LoadState, { resource: { data: null, error: !isOpeningAgain, reload: openAgain } });
	},
};

/** A page whose code comes from the server when it opens the first time, or the way to try again. */
const page = (load: () => Promise<Component>) => () => load().catch(() => didNotLoad);

const router = createRouter({
	history: createWebHistory("/camp"),
	routes: [
		// frappe-ui knows the page that is open by its name, also at an address that ends with a slash.
		{
			path: "/",
			name: "home",
			component: page(() => import("./pages/Home.vue")),
			meta: { title: __("Home") },
		},
		{
			// One page for all steps, so that the tab stays the open one (pages/Register.vue).
			path: "/register/:step(sessions|questions|review|done)?/:person?",
			name: "register",
			component: page(() => import("./pages/Register.vue")),
			meta: { title: __("Register") },
		},
		{
			path: "/pass/:registration",
			name: "pass",
			component: page(() => import("./pages/Pass.vue")),
			meta: { title: __("Pass") },
		},
		{
			path: "/forms",
			name: "forms",
			component: page(() => import("./pages/Forms.vue")),
			meta: { title: __("Forms") },
		},
		{
			path: "/forms/:form/:registration",
			name: "form",
			component: page(() => import("./pages/Form.vue")),
			meta: { title: __("Form") },
		},
		{
			// One page for all steps, which keeps what is typed when the family goes back.
			path: "/health-form/:person/:step(food|health|doctor|contacts|sign)?",
			name: "health-form",
			component: page(() => import("./pages/HealthForm.vue")),
			meta: { title: __("Health form") },
		},
		{
			path: "/group/:group?",
			name: "group",
			component: page(() => import("./pages/Group.vue")),
			meta: { title: __("Group") },
		},
		{
			// One page for the whole application, so that the tab stays the open one (pages/Serve.vue).
			path: "/serve/:step(apply|referees)?",
			name: "serve",
			component: page(() => import("./pages/Serve.vue")),
			meta: { title: __("Staff") },
		},
		{
			path: "/family",
			name: "family",
			component: page(() => import("./pages/Family.vue")),
			meta: { title: __("Family") },
		},
		...(isPaid
			? [
					{
						path: "/account",
						name: "account",
						component: page(() => import("./pages/Account.vue")),
						meta: { title: __("Your account") },
					},
				]
			: []),
		{
			path: "/:path(.*)*",
			component: page(() => import("./pages/NotFound.vue")),
			meta: { title: __("Not found") },
		},
	],
});

/** Whether the app still waits for the code of a page. */
export const isWaiting = ref(false);

/** The page before stays on screen for this long, in ms, so that a fast answer shows no wait. */
const PATIENCE = 300;
let wait = 0;

router.beforeEach(() => {
	window.clearTimeout(wait);
	wait = window.setTimeout(() => (isWaiting.value = true), PATIENCE);
});

router.afterEach((to, from, failure) => {
	// A newer click took over, and the app waits for that page now.
	if (isNavigationFailure(failure, NavigationFailureType.cancelled)) return;
	window.clearTimeout(wait);
	isWaiting.value = false;
	if (failure) return;
	isFirstPage = from === START_LOCATION;
	document.title = `${to.meta.title} · ${boot.camp.name}`;
	shellScrollContainer.value?.scrollTo({ top: 0 });
});

/** Load the whole app again: the newest build and data, or the sign-in page after the session is over. False
 * without a connection, where the browser's own error page would take the place of the app. */
export function openAgain(): boolean {
	if (navigator.onLine) window.location.reload();
	else toast.error(__("There is no internet connection"));
	return navigator.onLine;
}

export default router;
