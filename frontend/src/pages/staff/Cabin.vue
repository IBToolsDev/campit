<!-- This source code is freely given for the sake of the gospel (Matthew 10:8)
     and is licensed under MIT No Attribution (MIT-0). -->
<template>
	<NotReady :title="staff.data!.cabin_label" drawing="bunk" />
</template>

<script setup lang="ts">
import NotReady from "./NotReady.vue";
import { staff } from "./staff";
</script>
