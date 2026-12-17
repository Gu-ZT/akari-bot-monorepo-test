<script setup lang="ts">
import { computed } from "vue";

import { useGeneratedData, useGeneratedLabels } from "./generated";

const props = defineProps<{ name: string }>();
const generated = useGeneratedData();
const { label } = useGeneratedLabels();

const displayValue = computed<string>(() => {
  const value = generated.value.metrics?.[props.name];
  if (typeof value === "number" || typeof value === "string") {
    return String(value);
  }
  return label("gen_placeholder") || "—";
});
</script>

<template>
  <span class="doc-metric" :data-metric="props.name">{{ displayValue }}</span>
</template>
