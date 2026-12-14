<script setup lang="ts">
import { computed } from "vue";

import { aliasNames } from "./facts";
import { useGeneratedLabels } from "./generated";

const props = defineProps<{ names?: string | string[] }>();
const { label } = useGeneratedLabels();

const items = computed(() => aliasNames(props.names));
</script>

<template>
  <p v-if="items.length" class="module-alias">
    <span class="module-alias__label">{{ label("gen_alias_label") }}</span>
    <code v-for="name in items" :key="name">{{ name }}</code>
  </p>
</template>
