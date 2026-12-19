import type { Theme } from "vitepress";

import DocsFooter from "./footer/DocsFooter.vue";
import CliCommandList from "./generated/CliCommandList.vue";
import DocMetric from "./generated/DocMetric.vue";
import FactList from "./generated/FactList.vue";
import PackageCatalog from "./generated/PackageCatalog.vue";
import AkariTheme from "./theme-entry";
import { provideAkariComponents } from "./composables/useAkariConfig";

/**
 * 站点主题入口沿用模板主题，替换 `Footer` 插槽并注册引擎内置的自动生成组件。
 * 模板主题原样保留在 `theme-entry.ts`，升级模板时可避免与引擎扩展冲突。
 */
export default {
  ...AkariTheme,
  enhanceApp(context) {
    AkariTheme.enhanceApp?.(context);
    provideAkariComponents(context.app, { Footer: DocsFooter });
    context.app.component("DocMetric", DocMetric);
    context.app.component("PackageCatalog", PackageCatalog);
    context.app.component("CliCommandList", CliCommandList);
    context.app.component("FactList", FactList);
  },
} satisfies Theme;

export * from "./theme-entry";
