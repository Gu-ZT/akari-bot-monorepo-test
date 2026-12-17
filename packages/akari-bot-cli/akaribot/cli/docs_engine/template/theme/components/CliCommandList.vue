<script setup lang="ts">
import { computed } from "vue";

import {
  useGeneratedData,
  useGeneratedLabels,
  type BundledCliGroupEntry,
} from "./generated";

const props = withDefaults(
  defineProps<{
    group?: string;
    format?: "table" | "list" | "inline";
    anchor?: boolean;
  }>(),
  {
    group: "",
    format: "table",
    anchor: false,
  },
);

const generated = useGeneratedData();
const { label } = useGeneratedLabels();

const entries = computed<BundledCliGroupEntry[]>(() => {
  const key = props.group || "*";
  return generated.value.cliGroups?.[key] ?? [];
});

const hasGroupColumn = computed(
  () => !props.group && entries.value.some((entry) => Boolean(entry.group)),
);

function commandLabel(entry: BundledCliGroupEntry): string {
  if (props.group) {
    return `akaribot ${entry.command}`;
  }
  return entry.command;
}

function anchorHref(entry: BundledCliGroupEntry): string {
  return `#${entry.command.split(" ")[0]}`;
}

function inlineSeparator(index: number, total: number): string {
  if (index === total - 2) {
    return label("gen_and_separator") || " 与 ";
  }
  return label("gen_argument_separator") || "、";
}
</script>

<template>
  <span
    v-if="props.format === 'inline'"
    class="cli-command-list-inline"
    :aria-label="label('gen_aria_cli_commands')"
  >
    <template v-if="!entries.length">{{ label("gen_placeholder") || "—" }}</template>
    <template v-for="(entry, index) in entries" v-else :key="entry.command">
      <a v-if="props.anchor" :href="anchorHref(entry)"><code>{{ commandLabel(entry) }}</code></a>
      <code v-else>{{ commandLabel(entry) }}</code>
      <template v-if="index < entries.length - 1">{{ inlineSeparator(index, entries.length) }}</template>
    </template>
  </span>
  <section
    v-else
    class="cli-command-list"
    :aria-label="label('gen_aria_cli_commands')"
  >
    <p v-if="!entries.length" class="generated-hint">
      {{ label("gen_missing_cli_list") }}
    </p>
    <ul v-else-if="props.format === 'list'" class="cli-command-list__items">
      <li v-for="entry in entries" :key="entry.command">
        <a v-if="props.anchor" :href="anchorHref(entry)"><code>{{ commandLabel(entry) }}</code></a>
        <code v-else>{{ commandLabel(entry) }}</code>
        <template v-if="entry.summary">：{{ entry.summary }}</template>
      </li>
    </ul>
    <div v-else class="generated-table">
      <table>
        <thead>
          <tr>
            <th v-if="hasGroupColumn">{{ label("gen_col_group") }}</th>
            <th>{{ label("gen_col_command") }}</th>
            <th>{{ label("gen_col_summary") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(entry, index) in entries" :key="entry.command">
            <td v-if="hasGroupColumn">
              {{
                index === 0 || entries[index - 1].group !== entry.group
                  ? entry.group || ""
                  : ""
              }}
            </td>
            <td>
              <a v-if="props.anchor" :href="anchorHref(entry)"><code>{{ commandLabel(entry) }}</code></a>
              <code v-else>{{ commandLabel(entry) }}</code>
            </td>
            <td>{{ entry.summary || label("gen_placeholder") }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
