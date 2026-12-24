<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The text of a waiver, as the camp wrote it in Frappe's text editor. Frappe cleaned it when it was saved. -->
	<!-- eslint-disable-next-line vue/no-v-html -->
	<div class="signed-text break-words text-p-lg text-ink-gray-8" v-html="body" />
</template>

<script setup lang="ts">
defineProps<{ body: string }>();
</script>

<style>
/* Text that was pasted from a letter brings its black along, which nobody reads in the dark mode. */
.signed-text * {
	background-color: transparent !important;
	color: inherit !important;
}
.signed-text :is(p, ol, ul, blockquote, table):not(:last-child) {
	margin-bottom: 0.75rem;
}
.signed-text :is(h1, h2, h3, h4) {
	margin: 1.25rem 0 0.5rem;
}
.signed-text :is(h1, h2, h3, h4, strong) {
	font-weight: 600;
}
.signed-text a {
	text-decoration: underline;
}
.signed-text :is(ol, ul) {
	padding-inline-start: 1.375rem;
}
.signed-text li {
	margin-bottom: 0.375rem;
}
/* The editor puts both kinds of list into <ol>, and says on each point which one it is. */
.signed-text :is(ul li, li[data-list="bullet"]) {
	list-style: disc;
}
.signed-text :is(ol li, li[data-list="ordered"]):not([data-list="bullet"]) {
	list-style: decimal;
}
</style>
