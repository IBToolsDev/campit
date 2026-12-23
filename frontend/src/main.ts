import { createApp } from "vue";

import App from "./App.vue";
import router from "./router";
import { translation } from "./translate";
import "./style.css";

const app = createApp(App).use(router).use(translation);

// The opening screen stays until the first page is there.
router.isReady().then(() => app.mount("#app"));

// Keeps the app's files and a "No connection" page on the phone (campit/www/campit_sw.js). Only for /camp, because
// the site can have another worker. The app works without it, as in a private window.
navigator.serviceWorker?.register("/campit_sw.js", { scope: "/camp" }).catch(() => {});
