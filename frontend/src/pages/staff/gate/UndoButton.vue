<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- Take back the last tap on someone, with a reason. frappe-ui's own label would take the place of the longer
	     name for a screen reader. -->
	<Button
		size="lg"
		variant="ghost"
		class="min-h-11 shrink-0"
		icon-left="lucide-undo-2"
		:aria-label="title"
		@click="isAsking = true"
	>
		{{ __("Undo") }}
	</Button>
	<ReasonSheet v-model:open="isAsking" :title="title" :action="__('Undo')" :send="undo" />
</template>

<script setup lang="ts">
import { Button, toast } from "frappe-ui";
import { ref } from "vue";

import { post } from "@/api";
import { __ } from "@/translate";

import ReasonSheet from "./ReasonSheet.vue";

const props = defineProps<{
	title: string;
	checkIn: string;
	/** What the screen shows. When it is not so any more, the server changes nothing. */
	status: "On Site" | "Released";
}>();
const emit = defineEmits<{ undone: [] }>();
const isAsking = ref(false);

async function undo(reason: string) {
	await post("campit.arrive.undo", { check_in: props.checkIn, reason, status: props.status });
	toast.success(__("Undone"));
	emit("undone");
}
</script>
