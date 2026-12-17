<script setup lang="ts">
import { computed } from "vue";

import {
  useGeneratedData,
  useGeneratedLabels,
  type BundledFactColumn,
  type BundledFactDataset,
} from "./generated";

const props = withDefaults(
  defineProps<{
    source: string;
    format?: "table" | "list" | "inline";
  }>(),
  {
    format: "table",
  },
);

const generated = useGeneratedData();
const { label } = useGeneratedLabels();

const dataset = computed<BundledFactDataset | undefined>(
  () => generated.value.facts?.[props.source],
);

const columns = computed<BundledFactColumn[]>(() => dataset.value?.columns ?? []);
const rows = computed<Record<string, string>[]>(() => dataset.value?.rows ?? []);

const primaryColumn = computed<BundledFactColumn | undefined>(() => {
  const key = dataset.value?.labelKey;
  if (key) {
    return columns.value.find((column) => column.key === key) ?? columns.value[0];
  }
  return columns.value[0];
});

const secondaryColumns = computed<BundledFactColumn[]>(() => {
  const primary = primaryColumn.value?.key;
  return columns.value.filter((column) => column.key !== primary);
});

const primaryAsCode = computed<boolean>(() => {
  if (typeof dataset.value?.codeLabel === "boolean") {
    return dataset.value.codeLabel;
  }
  return primaryColumn.value?.code === true;
});

interface TextSegment {
  text: string;
  code: boolean;
}

function splitInlineCode(text: string): TextSegment[] {
  const result: TextSegment[] = [];
  const pattern = /`([^`]+)`/g;
  let last = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text))) {
    if (match.index > last) {
      result.push({ text: text.slice(last, match.index), code: false });
    }
    result.push({ text: match[1], code: true });
    last = match.index + match[0].length;
  }
  if (last < text.length) {
    result.push({ text: text.slice(last), code: false });
  }
  return result;
}

function cellText(row: Record<string, string>, key: string): string {
  const value = row[key];
  return value === undefined || value === null ? "" : String(value);
}

function isSwatchCell(column: BundledFactColumn, value: string): boolean {
  return column.swatch === true && /^#[0-9a-fA-F]{3,8}$/.test(value);
}

function rowSecondaryText(row: Record<string, string>): string {
  return secondaryColumns.value
    .filter((column) => column.swatch !== true)
    .map((column) => cellText(row, column.key))
    .filter((value) => Boolean(value))
    .join(" — ");
}

function separator(index: number, total: number): string {
  return index < total - 1 ? label("gen_argument_separator") || "、" : "";
}
</script>

<template>
  <span
    v-if="props.format === 'inline'"
    class="fact-list-inline"
    :aria-label="label('gen_aria_fact_list')"
  >
    <template v-if="!rows.length || !primaryColumn">{{ label("gen_placeholder") || "—" }}</template>
    <template v-for="(row, index) in rows" v-else :key="index">
      <code v-if="primaryAsCode">{{ cellText(row, primaryColumn.key) }}</code>
      <span v-else>{{ cellText(row, primaryColumn.key) }}</span>
      <template v-if="separator(index, rows.length)">{{ separator(index, rows.length) }}</template>
    </template>
  </span>
  <section
    v-else
    class="fact-list"
    :aria-label="label('gen_aria_fact_list')"
  >
    <p v-if="!dataset || !rows.length" class="generated-hint">
      {{ label("gen_missing_fact", { source: props.source }) }}
    </p>
    <ul v-else-if="props.format === 'list' && primaryColumn" class="fact-list__items">
      <li v-for="(row, index) in rows" :key="index">
        <code v-if="primaryAsCode">{{ cellText(row, primaryColumn.key) }}</code>
        <strong v-else>{{ cellText(row, primaryColumn.key) }}</strong>
        <template v-if="rowSecondaryText(row)">
          ：<template
            v-for="(segment, segIndex) in splitInlineCode(rowSecondaryText(row))"
            :key="segIndex"
          >
            <code v-if="segment.code">{{ segment.text }}</code>
            <template v-else>{{ segment.text }}</template>
          </template>
        </template>
      </li>
    </ul>
    <div v-else class="generated-table">
      <table>
        <thead>
          <tr>
            <th v-for="column in columns" :key="column.key">{{ column.label }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, rowIndex) in rows" :key="rowIndex">
            <td v-for="column in columns" :key="column.key">
              <template v-if="!cellText(row, column.key)">
                {{ label("gen_placeholder") || "—" }}
              </template>
              <template v-else-if="isSwatchCell(column, cellText(row, column.key))">
                <span
                  class="fact-list__swatch"
                  :style="{ backgroundColor: cellText(row, column.key) }"
                  :title="cellText(row, column.key)"
                  :aria-label="cellText(row, column.key)"
                ></span>
              </template>
              <code v-else-if="column.code">{{ cellText(row, column.key) }}</code>
              <template v-else>
                <template
                  v-for="(segment, segIndex) in splitInlineCode(cellText(row, column.key))"
                  :key="segIndex"
                >
                  <code v-if="segment.code">{{ segment.text }}</code>
                  <template v-else>{{ segment.text }}</template>
                </template>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.fact-list__swatch {
  display: inline-block;
  width: 2.2em;
  height: 1.1em;
  border: 1px solid var(--vp-c-divider, rgba(128, 128, 128, 0.35));
  border-radius: 4px;
  vertical-align: middle;
}
</style>
