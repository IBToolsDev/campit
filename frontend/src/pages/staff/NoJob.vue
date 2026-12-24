<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- For someone who has nothing to do in the staff app now, or whose staff checks are not complete. -->
	<div class="page flex flex-1 flex-col px-5">
		<StillOpen
			v-if="staff.data!.still_open"
			class="mx-auto mt-6 w-full max-w-lg"
			:count="staff.data!.still_open"
		/>
		<EmptyState
			is-page
			drawing="whistle"
			:title="
				staff.data!.message
					? __('Please talk to the camp office')
					: __('You have no work here right now')
			"
			:body="
				staff.data!.message ||
				__(
					'This part of the app is for the staff of a camp week. It opens on the day before the first day, and closes after the last one.'
				)
			"
		>
			<div class="flex flex-wrap justify-center gap-2">
				<Button
					v-if="hasFamilyApp"
					size="lg"
					class="min-h-11 px-5"
					route="/"
					:label="__('My Family')"
				/>
				<Button
					v-if="boot.user.has_desk_access"
					size="lg"
					class="min-h-11 px-5"
					:label="__('Office Tools')"
					@click="openOffice"
				/>
			</div>
		</EmptyState>
	</div>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";

import { boot } from "@/boot";
import EmptyState from "@/components/EmptyState.vue";
import { hasFamilyApp, openOffice } from "@/navigation";

import StillOpen from "./nurse/StillOpen.vue";
import { staff } from "./staff";
</script>
