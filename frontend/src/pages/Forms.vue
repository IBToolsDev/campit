<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- What the camp still needs before a camp week, for each person of the family. -->
	<PageBody :title="__('Forms')">
		<LoadState :resource="forms">
			<EmptyState
				v-if="!people.length"
				drawing="first-aid"
				:title="__('There is nothing to fill in yet')"
				:body="
					__(
						'After you sign up a camper, the forms that the camp needs show here, such as the health form.'
					)
				"
			/>
			<div v-else class="mt-5 space-y-5">
				<div v-if="isAllDone" class="flex items-center gap-4">
					<Drawing name="done" class="shrink-0" />
					<p class="text-p-lg text-ink-gray-7">
						<span class="block text-lg-semibold text-ink-gray-9">{{
							__("Everything is done")
						}}</span>
						{{ __("Thank you. If something changes, you can still open a form.") }}
					</p>
				</div>
				<PersonCard v-for="person in people" :key="person.person" :person="person" />
			</div>
		</LoadState>
	</PageBody>
</template>

<script setup lang="ts">
import { computed } from "vue";

import { useRead } from "@/api";
import Drawing from "@/components/Drawing.vue";
import EmptyState from "@/components/EmptyState.vue";
import LoadState from "@/components/LoadState.vue";
import PageBody from "@/components/PageBody.vue";

import PersonCard from "./forms/PersonCard.vue";
import type { PersonForms } from "./forms/types";

const forms = useRead<{ people: PersonForms[] }>("campit.forms_page.get_forms");
const people = computed(() => forms.data!.people);
const isAllDone = computed(() => people.value.every((person) => person.ready));
</script>
