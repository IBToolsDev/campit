<template>
	<!-- Pull a phone page down by its top and the campfire catches: the app loads again. The fire lies over the
	     page, so nothing moves under a thumb. -->
	<div ref="root" class="sticky top-0 z-10 h-0" role="status">
		<div
			class="pull absolute -top-12 start-1/2 -ms-[22px] flex size-11 items-center justify-center overflow-hidden rounded-full border border-outline-gray-1 bg-surface-elevation-2 shadow-md"
			:class="{
				'is-loading': isLoading,
				'motion-safe:transition-[transform,opacity]': !isPulling,
			}"
			:style="{
				'--flame': pull / READY,
				transform: `translateY(${pull}px)`,
				opacity: Math.min(1, pull / 24),
			}"
		>
			<Drawing name="campfire" />
		</div>
		<span class="sr-only">{{ isLoading ? __("Loading") : "" }}</span>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref, useTemplateRef } from "vue";

import Drawing from "@/components/Drawing.vue";
import { openAgain } from "@/router";

/** The app loads again when the finger lets go this far down, in px. The fire follows at half its speed. */
const READY = 64;
/** A finger that moved less than this, in px, can still turn into a scroll or a swipe. */
const UNDECIDED = 6;
/** The fire goes out after this long, in ms, when no answer comes. */
const LONGEST = 10_000;
/** A finger in one of these moves its text. */
const TEXT = "input, textarea, select, [contenteditable]";

const root = useTemplateRef<HTMLElement>("root");
const pull = ref(0);
const isPulling = ref(false);
const isLoading = ref(false);
/** Where the finger came down. Copied, because Safari on an iPhone can move the Touch itself. */
let start: { x: number; y: number } | null = null;

onMounted(() => {
	const page = root.value!.parentElement!;
	page.addEventListener("touchstart", begin, { passive: true });
	// Not passive: a pull keeps the browser from scrolling or bouncing the page.
	page.addEventListener("touchmove", move, { passive: false });
});

function begin(event: TouchEvent) {
	const page = event.currentTarget as HTMLElement;
	const touched = event.target as Element;
	const canPull =
		page.scrollTop <= 0 &&
		event.touches.length === 1 &&
		!isLoading.value &&
		!touched.closest(TEXT);
	start = canPull ? { x: event.touches[0].clientX, y: event.touches[0].clientY } : null;
	// Not on the page: a touched element that leaves it during a pull, such as the campfire of a slow page, is
	// the only one that still hears the finger lift.
	touched.addEventListener("touchend", letGo);
	touched.addEventListener("touchcancel", letGo);
}

function move(event: TouchEvent) {
	if (!start) return;
	const down = event.touches[0].clientY - start.y;
	const across = Math.abs(event.touches[0].clientX - start.x);
	if (!isPulling.value) {
		if (Math.max(Math.abs(down), across) < UNDECIDED) return;
		// Only a finger that goes down pulls.
		if (down <= across) {
			start = null;
			return;
		}
		isPulling.value = true;
	}
	if (event.cancelable) event.preventDefault();
	pull.value = Math.min(Math.max(down / 2, 0), READY * 1.25);
}

function letGo() {
	start = null;
	if (!isPulling.value) return;
	isPulling.value = false;
	if (pull.value >= READY && openAgain()) {
		isLoading.value = true;
		pull.value = READY;
		window.setTimeout(goOut, LONGEST);
	} else goOut();
}

function goOut() {
	isLoading.value = false;
	pull.value = 0;
}
</script>

<style scoped>
/* The same campfire, larger than its circle, so that the fire itself fills it. */
.pull :deep(.drawing) {
	width: 3.25rem;
	max-width: none;
	stroke-width: 3.2;
}
/* The flame grows with the pull. */
.pull :deep(.flame) {
	transform-box: fill-box;
	transform-origin: 50% 100%;
	transform: scale(var(--flame));
}
</style>
