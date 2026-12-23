<template>
	<!-- The camp has to say who this user is: more than one person has their address, or the camp adds the families
	     itself. -->
	<div class="page flex min-h-full flex-col px-5">
		<EmptyState
			is-page
			drawing="postcard"
			:title="__('The office will link your account')"
			:body="
				__(
					'You can go on as soon as the camp has linked it to your family. Please call or write to the camp, and say which email address you sign in with.'
				)
			"
		>
			<ContactLinks :phone="phone" :email="email" />
		</EmptyState>
	</div>
</template>

<script setup lang="ts">
import { boot, type OfficeLinks } from "@/boot";
import ContactLinks from "@/components/ContactLinks.vue";
import EmptyState from "@/components/EmptyState.vue";
import { __ } from "@/translate";

document.title = `${__("The office will link your account")} · ${boot.camp.name}`;

const { email, phone } = boot.account as OfficeLinks;
</script>
