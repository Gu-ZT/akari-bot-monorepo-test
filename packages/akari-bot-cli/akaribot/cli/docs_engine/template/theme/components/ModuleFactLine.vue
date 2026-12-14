<script setup lang="ts">
import { computed } from "vue";

import type { FactSegment } from "./facts";

const props = defineProps<{
  segments?: FactSegment[];
  paragraphs?: FactSegment[][];
  kind: string;
}>();

const lines = computed<FactSegment[][]>(() => {
  if (props.paragraphs?.length) {
    return props.paragraphs;
  }
  return props.segments?.length ? [props.segments] : [];
});
</script>

<template>
  <div v-if="lines.length" class="module-fact" :class="`module-fact--${kind}`">
    <p
      v-for="(line, lineIndex) in lines"
      :key="lineIndex"
      class="module-fact__text"
    >
      <component
        :is="'code' in segment ? 'code' : 'span'"
        v-for="(segment, index) in line"
        :key="index"
        >{{ "code" in segment ? segment.code : segment.text }}</component
      >
    </p>
  </div>
</template>
