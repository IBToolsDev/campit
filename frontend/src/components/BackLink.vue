<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The way back to the page before, above the title. It goes back in the browser too when that is where the
	     family came from, so that the phone's own Back does not lead forward again. Without a page it only tells
	     the open one. -->
	<component
		:is="to ? RouterLink : 'button'"
		v-bind="to ? { to } : { type: 'button' }"
		class="-ms-1 mb-1 inline-flex min-h-11 items-center gap-1 self-start pe-3 text-base-medium text-ink-gray-7"
		@click.capture="goBack"
	>
		<span class="lucide-chevron-left size-5 rtl:-scale-x-100" aria-hidden="true" />
		{{ __("Back") }}
	</component>
</template>

<script setup lang="ts">
import { RouterLink, useRouter } from "vue-router";

const props = defineProps<{ to?: string }>();
const emit = defineEmits<{ back: [] }>();
const router = useRouter();

function goBack(event: MouseEvent) {
	if (!props.to) return emit("back");
	if (window.history.state?.back !== props.to) return;
	event.preventDefault();
	router.back();
}
</script>
