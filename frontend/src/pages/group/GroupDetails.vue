<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<PageBody :title="group.organization">
		<template v-if="!isOnlyOne" #top>
			<BackLink to="/group" />
		</template>
		<p class="mt-1 text-xl-medium text-ink-gray-8">{{ group.session_title }}</p>
		<p class="text-p-lg text-ink-gray-7">{{ formatDays(group.start_date, group.end_date) }}</p>
		<p
			v-if="group.status !== 'Open'"
			class="mt-4 rounded-5 bg-surface-gray-2 px-4 py-3 text-p-lg text-ink-gray-8"
		>
			{{
				group.status === "Requested"
					? __(
							"The camp looks at this group first. After that, families can join it here."
					  )
					: __("This group is closed. Families can still register, without its code.")
			}}
		</p>

		<div class="mt-6 space-y-10">
			<section v-if="group.status !== 'Requested'" :aria-label="__('Places')">
				<dl class="flex gap-3 text-center">
					<div
						v-for="[name, count] in counts"
						:key="name"
						class="flex flex-1 flex-col-reverse rounded-5 border border-outline-gray-3 px-2 py-3"
					>
						<dt class="text-base text-ink-gray-7">{{ name }}</dt>
						<dd class="text-2xl-semibold text-ink-gray-9">{{ count }}</dd>
					</div>
				</dl>
				<template v-if="group.spots_free">
					<p class="mt-3 text-p-lg text-ink-gray-7">
						{{
							__(
								"The camp keeps the free places for your group until {0}. Then other campers can have them.",
								[formatDay(group.release_on)]
							)
						}}
					</p>
					<Button
						size="lg"
						class="mt-3 min-h-11"
						:label="__('Give back places')"
						@click="openGiveBack"
					/>
				</template>
			</section>

			<GroupBill
				v-if="group.account"
				:group="group.name"
				:organization="group.organization"
				:account="group.account"
				@changed="emit('changed')"
			/>

			<InviteFamilies
				v-if="group.join_code"
				:group="group.name"
				:code="group.join_code"
				:organization="group.organization"
			/>

			<section v-if="group.status !== 'Requested'" :aria-label="__('Who comes')">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ __("Who comes") }}</h2>
				<p v-if="!group.campers.length" class="mt-1 text-p-lg text-ink-gray-7">
					{{ __("Nobody has registered with this group yet.") }}
				</p>
				<ul v-else class="mt-3 space-y-3">
					<li
						v-for="(camper, number) in group.campers"
						:key="number"
						class="rounded-5 border border-outline-gray-3 px-4 py-3 text-base text-ink-gray-7"
					>
						<h3 class="break-words text-lg-semibold text-ink-gray-9">
							{{ camper.attendee_name }}
						</h3>
						<p v-if="camper.selection">{{ camper.selection }}</p>
						<StatusText class="mt-1" v-bind="STATUSES[camper.status]" />
						<p v-if="camper.has_all_forms">{{ __("All forms are done") }}</p>
						<p v-else-if="camper.missing_items.length">
							{{ __("Still missing: {0}", [camper.missing_items.join(", ")]) }}
						</p>
					</li>
				</ul>
			</section>

			<section :aria-label="__('Notes for the camp')">
				<h2 class="text-xl-semibold text-ink-gray-9">{{ __("Notes for the camp") }}</h2>
				<p class="mt-1 whitespace-pre-line break-words text-p-lg text-ink-gray-7">
					{{ group.cabin_notes || __("Tell the camp who wants to stay together.") }}
				</p>
				<Button
					size="lg"
					class="mt-3 min-h-11"
					:label="group.cabin_notes ? __('Change the notes') : __('Write a note')"
					@click="openNotes"
				/>
			</section>
		</div>

		<ChangeSheet
			v-model:open="isGivingBack"
			:title="__('Give back places')"
			:action="__('Give back')"
			:check="checkCount"
			:send="() => hold({ group: group.name, spots_held: group.spots_held - Number(count) })"
			:thanks="__('Thank you. Other campers can have these places now.')"
			@changed="emit('changed')"
		>
			<template #default="{ problem }">
				<p class="text-p-lg text-ink-gray-7">
					{{
						__("You cannot take them back. If your group grows, please call the camp.")
					}}
				</p>
				<TextInput
					v-model="count"
					type="number"
					inputmode="numeric"
					min="1"
					:max="group.spots_free"
					required
					:label="__('How many places?')"
					:description="__('Free places of your group: {0}', [group.spots_free])"
					:error="problem"
				/>
			</template>
		</ChangeSheet>
		<ChangeSheet
			v-model:open="isWriting"
			:title="__('Notes for the camp')"
			:action="__('Save')"
			:send="() => write({ group: group.name, cabin_notes: notes })"
			:thanks="__('Saved')"
			@changed="emit('changed')"
		>
			<template #default="{ problem }">
				<Textarea
					v-model="notes"
					:rows="6"
					maxlength="2000"
					:label="__('Notes')"
					:description="
						__(
							'Such as who wants to stay together. Please write nothing about anyone\'s health.'
						)
					"
					:error="problem"
				/>
			</template>
		</ChangeSheet>
	</PageBody>
</template>

<script setup lang="ts">
import { Button, Textarea, TextInput } from "frappe-ui";
import { computed, ref } from "vue";

import { useChange } from "@/api";
import BackLink from "@/components/BackLink.vue";
import PageBody from "@/components/PageBody.vue";
import StatusText, { STATUSES } from "@/components/StatusText.vue";
import { formatDay, formatDays } from "@/dates";
import { __ } from "@/translate";

import ChangeSheet from "./ChangeSheet.vue";
import GroupBill from "./GroupBill.vue";
import InviteFamilies from "./InviteFamilies.vue";
import type { Group } from "./types";

const props = defineProps<{ group: Group; isOnlyOne: boolean }>();
const emit = defineEmits<{ changed: [] }>();

const counts = computed((): [string, number][] => {
	const { spots_held, spots_used, spots_free } = props.group;
	const taken: [string, number] = [__("Taken"), spots_used];
	if (props.group.status !== "Open" || !spots_held) return [taken];
	return [[__("Held for you"), spots_held], taken, [__("Free"), spots_free]];
});

const isGivingBack = ref(false);
const count = ref<string | number>("");
const { submit: hold } = useChange<null, { group: string; spots_held: number }>(
	"campit.groups.hold_fewer"
);

function openGiveBack() {
	count.value = "";
	isGivingBack.value = true;
}

function checkCount(): string {
	const places = Number(count.value);
	return Number.isInteger(places) && places >= 1 && places <= props.group.spots_free
		? ""
		: __("Enter a number from 1 to {0}.", [props.group.spots_free]);
}

const isWriting = ref(false);
const notes = ref("");
const { submit: write } = useChange<null, { group: string; cabin_notes: string }>(
	"campit.groups.save_cabin_notes"
);

function openNotes() {
	notes.value = props.group.cabin_notes || "";
	isWriting.value = true;
}
</script>
