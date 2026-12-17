<script setup lang="ts">
import { computed } from "vue";

import { configParagraphs } from "./facts";
import { useGeneratedLabels } from "./generated";
import ModuleFactLine from "./ModuleFactLine.vue";

// 联合布尔属性未传入时会按 false 处理，此处将 globalFile 默认设为空字符串，以便按默认规则推断路径。
// 内置主题未引入 TypeScript 依赖，无法解析跨文件类型，此处内联声明属性。
const props = withDefaults(
  defineProps<{
    table?: string;
    secret?: boolean | string;
    file?: string;
    globalFile?: string | false;
    instance?: string;
  }>(),
  { globalFile: "" },
);
const { label } = useGeneratedLabels();

function resolveConfigLabel(
  key: string,
  params?: Readonly<Record<string, string | number>>,
): string {
  switch (key) {
    case "gen_config_none":
      return label("gen_config_none", params);
    case "gen_config_public":
      return label("gen_config_public", params);
    case "gen_config_public_no_global":
      return label("gen_config_public_no_global", params);
    case "gen_config_public_secret":
      return label("gen_config_public_secret", params);
    case "gen_config_secret_only":
      return label("gen_config_secret_only", params);
    case "gen_config_secret_no_global":
      return label("gen_config_secret_no_global", params);
    case "gen_config_instance":
      return label("gen_config_instance", params);
    default:
      return "";
  }
}

const paragraphs = computed(() => configParagraphs(props, resolveConfigLabel));
</script>

<template>
  <ModuleFactLine kind="config" :paragraphs="paragraphs" />
</template>
