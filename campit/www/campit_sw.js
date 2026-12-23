// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The service worker of the web app at /camp (frontend/src/main.ts registers it). It keeps the app's own files
// and the page that says "No connection", and nothing else: no answer from /api/ and no page of a user.
// campit_sw.py fills in what to keep. A cache has the name of its content, so an update makes a new one.
const CACHE = "{{ cache }}";
const KEPT = "{{ kept }}".split(" ");
const OFFLINE_PAGE = "/camp_offline";
// How long to wait for a page, in ms: on a weak signal a request can hang, and Firefox stops a worker that waits
// for 60 seconds.
const PATIENCE = 30000;

// The files skip the browser's own cache. A second copy there would hide that an update removed a file, and that is
// how an app that stays open finds out that it is old (frontend/src/router.ts).
self.addEventListener("install", (event) => {
	const requests = KEPT.map((address) => new Request(address, { cache: "no-store" }));
	event.waitUntil(
		caches
			.open(CACHE)
			.then((cache) => cache.addAll(requests))
			.then(() => self.skipWaiting())
	);
});

// The caches of older versions go. Other apps on the site keep caches of their own.
self.addEventListener("activate", (event) => {
	const isOld = (key) => key.startsWith("campit-") && key !== CACHE;
	event.waitUntil(
		caches
			.keys()
			.then((keys) => Promise.all(keys.filter(isOld).map((key) => caches.delete(key))))
			.then(() => self.clients.claim())
	);
});

self.addEventListener("fetch", (event) => {
	const { request } = event;
	if (request.mode === "navigate") event.respondWith(openPage(request));
	else if (KEPT.includes(new URL(request.url).pathname)) event.respondWith(getFile(request));
});

function openPage(request) {
	const tooLong = new Promise((resolve, reject) => setTimeout(reject, PATIENCE));
	return Promise.race([fetch(request), tooLong]).catch(() => caches.match(OFFLINE_PAGE));
}

// The name of a built file has a hash of its content, so a kept copy is never out of date.
function getFile(request) {
	return caches.match(request).then((kept) => kept || fetch(request));
}
