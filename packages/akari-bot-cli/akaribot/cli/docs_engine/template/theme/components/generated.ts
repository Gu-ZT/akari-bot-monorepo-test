import { computed, type ComputedRef } from "vue";
import * as vitepress from "vitepress";

/** 生成数据中自动生成清单的列定义。 */
export interface BundledFactColumn {
  key: string;
  label: string;
  code?: boolean;
  swatch?: boolean;
}

/** 生成数据中的一组静态清单数据。 */
export interface BundledFactDataset {
  columns: BundledFactColumn[];
  rows: Record<string, string>[];
  labelKey?: string;
  codeLabel?: boolean;
}

/** 生成数据中单个包的页面条目。 */
export interface BundledCatalogPage {
  title: string;
  path: string;
  link: string;
  submenu?: string;
}

/** 生成数据目录索引中的单个包条目。 */
export interface BundledCatalogPackage {
  key: string;
  dist: string;
  name: string;
  title: string;
  summary?: string;
  group: string;
  category?: string;
  categoryOrder?: number;
  link: string;
  provides?: string[];
  pages?: BundledCatalogPage[];
}

/** 生成数据中的包目录索引。 */
export interface BundledCatalog {
  groups?: Record<string, BundledCatalogPackage[]>;
  packages?: Record<string, BundledCatalogPackage>;
}

/** 生成数据中的单条 CLI 命令概要。 */
export interface BundledCliGroupEntry {
  command: string;
  subcommand?: string;
  group?: string;
  summary?: string;
  usage?: string;
}

/** 构建阶段写入主题配置的全部生成数据。 */
export interface BundledGeneratedData {
  labels?: Record<string, string>;
  metrics?: Record<string, number | string>;
  facts?: Record<string, BundledFactDataset>;
  catalog?: BundledCatalog;
  cliGroups?: Record<string, BundledCliGroupEntry[]>;
  packages?: Record<string, BundledPackageEntry>;
  cli?: Record<string, BundledCliCommand>;
}

/** 填充 `{name}` 占位符，调用方未指定的名称保持原样。 */
export function formatGeneratedLabel(
  template: string,
  params: Readonly<Record<string, string | number>> = {},
): string {
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in params ? String(params[name]) : match,
  );
}

/** 读取构建阶段写入主题配置的生成数据对象，优先使用当前语言的主题配置。 */
export function useGeneratedData(): ComputedRef<BundledGeneratedData> {
  const { theme, site } = vitepress.useData();
  return computed<BundledGeneratedData>(() => {
    const active = (theme?.value ?? site?.value?.themeConfig ?? {}) as {
      akari?: { generated?: BundledGeneratedData };
    };
    const root = (site?.value?.themeConfig ?? {}) as {
      akari?: { generated?: BundledGeneratedData };
    };
    const generated = active.akari?.generated ?? root.akari?.generated;
    return generated && typeof generated === "object" ? generated : {};
  });
}

/**
 * 读取构建阶段写入的组件文案。
 * 站点未写入时返回空表，组件正常渲染缺失提示，以便直接发现构建配置问题。
 */
export function useGeneratedLabels(): {
  labels: ComputedRef<Record<string, string>>;
  label: (
    key: string,
    params?: Readonly<Record<string, string | number>>,
  ) => string;
} {
  const generated = useGeneratedData();
  const labels = computed<Record<string, string>>(() => {
    const value = generated.value.labels;
    return value && typeof value === "object" ? value : {};
  });

  function label(
    key: string,
    params?: Readonly<Record<string, string | number>>,
  ): string {
    return formatGeneratedLabel(labels.value[key] ?? "", params);
  }

  return { labels, label };
}

/** 为站内绝对路径补齐部署基础路径，外部链接与锚点保持原样。 */
export function resolveSiteLink(href: string): string {
  if (!href || href.startsWith("#") || /^[a-z][a-z0-9+.-]*:/i.test(href)) {
    return href;
  }
  return typeof vitepress.withBase === "function" ? vitepress.withBase(href) : href;
}

/** 能力项的文案键，例如 `support_image` 对应 `gen_feature_image`。 */
export function featureLabelKey(feature: string): string {
  const name = feature.startsWith("support_")
    ? feature.slice("support_".length)
    : feature;
  return `gen_feature_${name}`;
}

/** 文案未覆盖时使用的能力名称。 */
export function featureName(feature: string): string {
  return feature.startsWith("support_")
    ? feature.slice("support_".length)
    : feature;
}

/** 生成数据中单个包的结构化数据。 */
export interface BundledPackageEntry {
  facts?: {
    config?: BundledConfigTable[];
    features?: Record<string, boolean>;
  };
}

/** 生成数据中单个配置字段。 */
export interface BundledConfigField {
  name: string;
  type: string;
  default?: unknown;
  secret?: boolean;
  comment?: string;
  required?: boolean;
}

/** 生成数据中的单个配置表。 */
export interface BundledConfigTable {
  table: string;
  file?: string;
  secret?: boolean;
  fields?: BundledConfigField[];
}

/** 生成数据中的单条命令选项结构。 */
export interface BundledCliCommand {
  usage?: string | string[];
  summary?: string;
  arguments?: { name: string; required?: boolean }[];
  options?: {
    names?: string[];
    metavar?: string;
    help?: string;
    isFlag?: boolean;
    required?: boolean;
  }[];
}
