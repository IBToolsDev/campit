<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<!-- The one main button of a page, which stays in reach of the thumb. Last in a PageBody with !pb-0. -->
	<div
		class="bottom-action sticky bottom-0 z-10 -mx-5 mt-auto border-t border-outline-gray-1 bg-surface-base px-5 py-3 md:-mx-10 md:px-10"
	>
		<slot />
	</div>
</template>

<style>
/* The keyboard's place stays above it, with the error under a field. */
:has(> main .bottom-action) {
	scroll-padding-bottom: 10rem;
}
</style>
