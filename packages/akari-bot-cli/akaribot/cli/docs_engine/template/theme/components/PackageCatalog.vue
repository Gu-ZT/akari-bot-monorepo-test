<script setup lang="ts">
import { computed } from "vue";

import {
  resolveSiteLink,
  useGeneratedData,
  useGeneratedLabels,
  type BundledCatalogPackage,
} from "./generated";

const props = withDefaults(
  defineProps<{
    group?: string;
    format?: "table" | "list" | "inline";
    categorized?: boolean;
    package?: string;
  }>(),
  {
    group: "",
    format: "table",
    categorized: false,
    package: "",
  },
);

const generated = useGeneratedData();
const { label } = useGeneratedLabels();

interface CatalogItem {
  id: string;
  title: string;
  summary: string;
  category: string;
  categoryOrder: number;
  link: string;
  codeTitle?: boolean;
}

const packageEntry = computed<BundledCatalogPackage | undefined>(() => {
  if (!props.package) {
    return undefined;
  }
  const index = generated.value.catalog?.packages ?? {};
  return (
    index[props.package] ??
    index[`akari-bot-module-${props.package}`] ??
    index[`akari-bot-adapter-${props.package}`]
  );
});

const items = computed<CatalogItem[]>(() => {
  if (props.package) {
    const pkg = packageEntry.value;
    if (!pkg) {
      return [];
    }
    const provides = pkg.provides ?? [];
    if (provides.length) {
      return provides.map((name) => ({
        id: name,
        title: name,
        summary: pkg.summary ?? "",
        category: pkg.category ?? "",
        categoryOrder: pkg.categoryOrder ?? 0,
        link: pkg.link,
        codeTitle: true,
      }));
    }
    return [
      {
        id: pkg.key,
        title: pkg.title || pkg.name || pkg.key,
        summary: pkg.summary ?? "",
        category: pkg.category ?? "",
        categoryOrder: pkg.categoryOrder ?? 0,
        link: pkg.link,
      },
    ];
  }

  const groupEntries = generated.value.catalog?.groups?.[props.group] ?? [];
  if (
    props.group === "builtin" &&
    groupEntries.length === 1 &&
    (groupEntries[0].pages ?? []).length > 1
  ) {
    return (groupEntries[0].pages ?? [])
      .filter((page) => page.path !== "index.md")
      .map((page) => ({
        id: page.path,
        title: page.title,
        summary: "",
        category: page.submenu ?? "",
        categoryOrder: 0,
        link: page.link,
      }));
  }

  return groupEntries.map((pkg) => ({
    id: pkg.key,
    title: pkg.title || pkg.name || pkg.key,
    summary: pkg.summary ?? "",
    category: pkg.category ?? "",
    categoryOrder: pkg.categoryOrder ?? 0,
    link: pkg.link,
  }));
});

interface CategoryBucket {
  name: string;
  order: number;
  items: CatalogItem[];
}

const buckets = computed<CategoryBucket[]>(() => {
  if (!props.categorized) {
    return [{ name: "", order: 0, items: items.value }];
  }
  const byCategory = new Map<string, CategoryBucket>();
  for (const item of items.value) {
    const key = item.category || label("gen_col_group") || "其他";
    const existing = byCategory.get(key);
    if (existing) {
      existing.items.push(item);
      existing.order = Math.min(existing.order, item.categoryOrder);
    } else {
      byCategory.set(key, { name: key, order: item.categoryOrder, items: [item] });
    }
  }
  return [...byCategory.values()].sort((left, right) =>
    left.order === right.order
      ? left.name.localeCompare(right.name, "zh-CN")
      : left.order - right.order,
  );
});

const hasCategory = computed(
  () => !props.categorized && items.value.some((item) => Boolean(item.category)),
);

const hasSummary = computed(() => items.value.some((item) => Boolean(item.summary)));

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
    class="package-catalog-inline"
    :aria-label="label('gen_aria_package_catalog')"
  >
    <template v-if="!items.length">{{ label("gen_placeholder") || "—" }}</template>
    <template v-for="(item, index) in items" v-else :key="item.id">
      <code v-if="item.codeTitle">{{ item.title }}</code>
      <a v-else-if="item.link" :href="resolveSiteLink(item.link)">{{ item.title }}</a>
      <span v-else>{{ item.title }}</span>
      <template v-if="index < items.length - 1">{{ inlineSeparator(index, items.length) }}</template>
    </template>
  </span>
  <section
    v-else
    class="package-catalog"
    :aria-label="label('gen_aria_package_catalog')"
  >
    <p v-if="!items.length" class="generated-hint">
      {{ label("gen_missing_catalog") }}
    </p>
    <template v-else>
      <div v-for="bucket in buckets" :key="bucket.name" class="package-catalog__bucket">
        <h3 v-if="props.categorized && bucket.name" class="package-catalog__heading">
          {{ bucket.name }}
        </h3>
        <ul v-if="props.format === 'list'" class="package-catalog__list">
          <li v-for="item in bucket.items" :key="item.id">
            <code v-if="item.codeTitle">{{ item.title }}</code>
            <a v-else-if="item.link" :href="resolveSiteLink(item.link)">{{ item.title }}</a>
            <span v-else>{{ item.title }}</span>
            <template v-if="item.summary">：{{ item.summary }}</template>
          </li>
        </ul>
        <div v-else class="generated-table">
          <table>
            <thead>
              <tr>
                <th>{{ props.package ? label("gen_col_module") : label("gen_col_name") }}</th>
                <th v-if="hasCategory">{{ label("gen_col_group") }}</th>
                <th v-if="hasSummary">{{ label("gen_comment") }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in bucket.items" :key="item.id">
                <td>
                  <code v-if="item.codeTitle">{{ item.title }}</code>
                  <a v-else-if="item.link" :href="resolveSiteLink(item.link)">{{ item.title }}</a>
                  <span v-else>{{ item.title }}</span>
                </td>
                <td v-if="hasCategory">{{ item.category || label("gen_placeholder") }}</td>
                <td v-if="hasSummary">{{ item.summary || label("gen_placeholder") }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </section>
</template>
