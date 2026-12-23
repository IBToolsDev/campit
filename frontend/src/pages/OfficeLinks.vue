<template>
	<!-- The camp has to say who this user is: more than one person has their address, or the camp adds the families
	     itself. -->
	<div class="page flex min-h-full flex-col px-5">
		<EmptyState
			drawing="postcard"
			:title="__('The office will link your account')"
			:body="
				__(
					'You can go on as soon as the camp has linked it to your family. Please call or write to the camp, and say which email address you sign in with.'
				)
			"
		>
			<p v-for="address in addresses" :key="address">
				<a
					class="inline-flex min-h-11 items-center text-lg-medium text-ink-gray-9 underline underline-offset-4"
					:href="address"
				>
					<bdi>{{ address.replace(/^\w+:/, "") }}</bdi>
				</a>
			</p>
		</EmptyState>
	</div>
</template>

<script setup lang="ts">
import { boot, type OfficeLinks } from "@/boot";
import EmptyState from "@/components/EmptyState.vue";
import { __ } from "@/translate";

document.title = `${__("The office will link your account")} · ${boot.camp.name}`;

const { email, phone } = boot.account as OfficeLinks;
const addresses = [phone && `tel:${phone}`, email && `mailto:${email}`].filter(
	Boolean
) as string[];
</script>
