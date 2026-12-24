<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The card of one of the own campers. -->
	<LoadState :resource="cabin">
		<PageBody v-if="camper" :title="getName(camper)">
			<template #top>
				<BackLink to="/staff/cabin" />
				<Avatar
					class="mb-3 size-24 text-3xl-medium"
					:label="camper.first_name"
					:image="getPhoto(camper)"
					aria-hidden="true"
				/>
			</template>
			<p v-if="camper.age !== null" class="mt-1 text-p-lg text-ink-gray-7">
				{{ __("{0} years old", [camper.age]) }}
			</p>
			<p v-if="camper.birthday" class="text-p-lg text-ink-gray-7">
				{{
					camper.birthday === getToday()
						? __("Birthday today")
						: __("Birthday on {0}", [formatDay(camper.birthday)])
				}}
			</p>
			<StatusText
				v-if="camper.place !== 'here'"
				class="mt-1"
				v-bind="PLACES[camper.place]"
			/>

			<div class="mt-6 space-y-8">
				<CamperFlags :flags="camper.flags" />
				<SwimLevelField
					:registration="camper.registration"
					:level="camper.swim_level"
					:description="
						camper.swim_tested_on
							? __('Tested on {0}', [formatDay(camper.swim_tested_on)])
							: __('Nobody has tested them in this camp week.')
					"
					:save="save"
				/>
				<section :aria-label="__('Photos')">
					<h2 class="text-xl-semibold text-ink-gray-9">{{ __("Photos") }}</h2>
					<p class="mt-1 text-p-lg text-ink-gray-7">
						{{ PHOTOS[camper.photo_permission ?? ""] }}
					</p>
				</section>
				<CamperDecisions v-if="boot.switches.enable_decisions" :camper="camper" />
			</div>
		</PageBody>
		<PageBody v-else :title="__('Camper')">
			<template #top><BackLink to="/staff/cabin" /></template>
			<EmptyState
				drawing="search"
				:title="__('This camper is not in your cabin')"
				:body="__('The office may have given them another place.')"
			/>
		</PageBody>
	</LoadState>
</template>

<script setup lang="ts">
import { Avatar } from "frappe-ui";
import { computed } from "vue";
import { useRoute } from "vue-router";

import { boot } from "@/boot";
import BackLink from "@/components/BackLink.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";
import StatusText from "@/components/StatusText.vue";
import { formatDay, getToday } from "@/dates";
import { __ } from "@/translate";

import { getName, getPhoto, PLACES, saveSwimLevel, useCabin } from "./cabin/camper";
import CamperDecisions from "./cabin/CamperDecisions.vue";
import CamperFlags from "./cabin/CamperFlags.vue";
import SwimLevelField from "./cabin/SwimLevelField.vue";

const PHOTOS: Record<string, string> = {
	Allowed: __("The family allows photos of this camper."),
	"Not Allowed": __("The family does not want photos of this camper."),
	"": __("The family has not said yes to photos. Please take none."),
};

const route = useRoute();
const cabin = useCabin();
const camper = computed(() =>
	cabin.data?.weeks
		.flatMap((week) => week.campers)
		.find(({ registration }) => registration === route.params.registration)
);

async function save(registration: string, level: string) {
	await saveSwimLevel(registration, level);
	await cabin.reload();
}
</script>
