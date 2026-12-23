import { createApp } from "vue";

import App from "./App.vue";
import router from "./router";
import { translation } from "./translate";
import "./style.css";

const app = createApp(App).use(router).use(translation);

// The opening screen stays until the first page is there.
router.isReady().then(() => app.mount("#app"));
