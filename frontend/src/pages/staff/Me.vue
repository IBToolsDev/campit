<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The user themselves: where they serve, their other jobs, and the ways out of the staff app. -->
	<PageBody :title="boot.user.full_name">
		<p
			v-if="staff.data!.message"
			class="mt-4 rounded-5 bg-surface-amber-2 px-4 py-3 text-p-lg text-ink-amber-8"
		>
			{{ staff.data!.message }}
		</p>

		<StillOpen v-if="staff.data!.still_open" class="mt-4" :count="staff.data!.still_open" />

		<ul class="mt-4 space-y-3">
			<li v-for="week in weeks" :key="week.name" class="text-p-lg text-ink-gray-7">
				<p class="text-lg-medium text-ink-gray-9">{{ week.title }}</p>
				<p>{{ formatDays(week.start_date, week.end_date) }}</p>
				<p v-if="week.selection">{{ __("You serve as {0}", [week.selection]) }}</p>
				<p v-if="week.cabin">{{ staff.data!.cabin_label }}: {{ week.cabin }}</p>
			</li>
		</ul>

		<section v-if="staff.data!.jobs.length > 1" class="mt-8" :aria-labelledby="switchId">
			<h2 :id="switchId" class="mb-3 text-xl-semibold text-ink-gray-9">
				{{ __("Switch Job") }}
			</h2>
			<ul class="space-y-2">
				<li v-for="one in staff.data!.jobs" :key="one">
					<button
						type="button"
						class="flex min-h-14 w-full items-center gap-3 rounded-5 border px-4 py-3 text-start"
						:class="one === job ? 'border-accent' : 'border-outline-gray-3'"
						:aria-current="one === job ? 'true' : undefined"
						@click="open(one)"
					>
						<span class="min-w-0 flex-1">
							<span class="block text-lg-medium text-ink-gray-9">
								{{ JOBS[one].label }}
							</span>
							<span class="block text-base text-ink-gray-7">
								{{ JOBS[one].about }}
							</span>
						</span>
						<span
							v-if="one === job"
							class="lucide-check size-5 shrink-0 text-accent"
							aria-hidden="true"
						/>
					</button>
				</li>
			</ul>
		</section>

		<div class="mt-8 flex flex-col items-start gap-2">
			<Button
				size="lg"
				class="min-h-11"
				route="/staff/report"
				icon-left="lucide-triangle-alert"
				:label="__('Report an Incident')"
			/>
			<Button
				v-if="hasFamilyApp"
				size="lg"
				class="min-h-11"
				route="/"
				icon-left="lucide-users"
				:label="__('My Family')"
			/>
			<Button
				v-if="boot.user.has_desk_access"
				size="lg"
				class="min-h-11"
				icon-left="lucide-layout-dashboard"
				:label="__('Office Tools')"
				@click="openOffice"
			/>
			<Button
				size="lg"
				class="min-h-11"
				icon-left="lucide-log-out"
				:label="__('Sign Out')"
				@click="signOut"
			/>
		</div>
	</PageBody>
</template>

<script setup lang="ts">
import { Button } from "frappe-ui";
import { useId } from "vue";
import { useRouter } from "vue-router";

import { boot } from "@/boot";
import PageBody from "@/components/PageBody.vue";
import { formatDays } from "@/dates";
import { hasFamilyApp, openOffice, signOut } from "@/navigation";

import StillOpen from "./nurse/StillOpen.vue";
import { chooseJob, getFirstScreen, job, JOBS, staff, weeks, type Job } from "./staff";

const router = useRouter();
const switchId = useId();

function open(next: Job) {
	if (next === job.value) return;
	chooseJob(next);
	router.push(getFirstScreen(next));
}
</script>
