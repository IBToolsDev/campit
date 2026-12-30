<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The camera, which reads the code on a family pass. No picture leaves the phone. -->
	<AppSheet v-model:open="isOpen" :title="__('Scan a pass')">
		<p v-if="problem" role="alert" class="text-p-lg text-ink-gray-8">{{ problem }}</p>
		<!-- Black before the picture comes, or the sheet would jump. -->
		<div
			v-show="!problem"
			:id="cameraId"
			class="min-h-64 overflow-hidden rounded-5 bg-[#000000]"
		/>
		<Button
			size="lg"
			variant="ghost"
			class="mt-3 min-h-11 w-full"
			:label="__('Search by Name')"
			@click="isOpen = false"
		/>
	</AppSheet>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { nextTick, onBeforeUnmount, ref, useId, watch } from "vue";

import AppSheet from "@/components/AppSheet.vue";
import { __ } from "@/translate";

import { loadScanner, type Scanner } from "./scanner";

const isOpen = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ found: [passKey: string] }>();

const cameraId = useId();
const problem = ref("");
let scanner: Scanner | null = null;

watch(isOpen, () => (isOpen.value ? start() : stop()));
onBeforeUnmount(stop);

async function start() {
	problem.value = "";
	try {
		const Html5Qrcode = await loadScanner();
		await nextTick();
		if (!isOpen.value) return;
		scanner = new Html5Qrcode(cameraId);
		await scanner.start(
			{ facingMode: "environment" },
			{ fps: 10, qrbox: 220 },
			read,
			() => {}
		);
		// Someone closed it while the phone asked for the camera.
		if (!isOpen.value) stop();
	} catch {
		scanner = null;
		problem.value = __(
			"The camera did not open. Allow the camera for this page in your browser, or search by name."
		);
	}
}

function read(text: string) {
	// The camera reads the same pass several times in a second.
	if (!isOpen.value) return;
	isOpen.value = false;
	emit("found", text);
}

async function stop() {
	const running = scanner;
	if (!running?.isScanning) return;
	scanner = null;
	await running.stop();
}
</script>
