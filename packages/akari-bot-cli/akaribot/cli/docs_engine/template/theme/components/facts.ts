/** 组装内置主题的模块与配置说明段落。 */

export type FactSegment = { text: string } | { code: string };

function text(value: string): FactSegment {
  return { text: value };
}

function code(value: string): FactSegment {
  return { code: value };
}

export type FactLabelResolver = (
  key: string,
  params?: Readonly<Record<string, string | number>>,
) => string;

/** 将已替换占位符的文案按反引号拆分为纯文本与代码片段。 */
export function templateSegments(rendered: string): FactSegment[] {
  if (!rendered) {
    return [];
  }
  const segments: FactSegment[] = [];
  const pattern = /`([^`]+)`/g;
  let cursor = 0;
  for (const match of rendered.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start > cursor) {
      segments.push(text(rendered.slice(cursor, start)));
    }
    segments.push(code(match[1]));
    cursor = start + match[0].length;
  }
  if (cursor < rendered.length) {
    segments.push(text(rendered.slice(cursor)));
  }
  return segments;
}

export interface ConfigFacts {
  table?: string;
  secret?: boolean | string;
  file?: string;
  globalFile?: string | false;
  instance?: string;
}

function stripSecretSuffix(name: string): string {
  if (name === "secret") {
    return "config";
  }
  return name.endsWith("_secret") ? name.slice(0, -"_secret".length) : name;
}

function resolveConfigTables(props: ConfigFacts): {
  publicTable: string;
  secretTable: string;
  base: string;
} {
  const rawTable = (props.table ?? "").trim();
  if (
    rawTable.endsWith("_secret") &&
    (props.secret === undefined || props.secret === false)
  ) {
    const base = stripSecretSuffix(rawTable);
    return { publicTable: "", secretTable: rawTable, base };
  }
  const publicTable = rawTable;
  let secretTable = "";
  if (typeof props.secret === "string" && props.secret.trim()) {
    secretTable = props.secret.trim();
  } else if ((props.secret === true || props.secret === "") && publicTable) {
    secretTable = publicTable === "config" ? "secret" : `${publicTable}_secret`;
  }
  const base = publicTable || (secretTable ? stripSecretSuffix(secretTable) : "");
  return { publicTable, secretTable, base };
}

export function configParagraphs(
  props: ConfigFacts,
  resolveLabel: FactLabelResolver,
): FactSegment[][] {
  const { publicTable, secretTable, base } = resolveConfigTables(props);
  const instance = (props.instance ?? "").trim();
  const paragraphs: FactSegment[][] = [];

  if (!publicTable && !secretTable) {
    const none = templateSegments(resolveLabel("gen_config_none"));
    if (none.length) {
      paragraphs.push(none);
    }
  } else {
    const file = (props.file ?? "").trim() || `config/${base}.toml`;
    const globalFile =
      props.globalFile === false
        ? ""
        : (typeof props.globalFile === "string" ? props.globalFile.trim() : "") ||
          `config/global/${base}.global.toml`;
    let line = "";
    if (publicTable && secretTable) {
      line = resolveLabel("gen_config_public_secret", {
        table: publicTable,
        secret: secretTable,
        file,
        global_file: globalFile,
      });
    } else if (publicTable) {
      line = globalFile
        ? resolveLabel("gen_config_public", {
            table: publicTable,
            file,
            global_file: globalFile,
          })
        : resolveLabel("gen_config_public_no_global", {
            table: publicTable,
            file,
          });
    } else {
      line = globalFile
        ? resolveLabel("gen_config_secret_only", {
            secret: secretTable,
            file,
            global_file: globalFile,
          })
        : resolveLabel("gen_config_secret_no_global", {
            secret: secretTable,
            file,
          });
    }
    const primary = templateSegments(line);
    if (primary.length) {
      paragraphs.push(primary);
    }
  }

  if (instance) {
    const instanceBase = base || `bot_${instance}`;
    const extra = templateSegments(
      resolveLabel("gen_config_instance", {
        instance,
        base: instanceBase,
      }),
    );
    if (extra.length) {
      paragraphs.push(extra);
    }
  }

  return paragraphs;
}

export interface DataFacts {
  tables?: string | string[];
  model?: string;
  list?: boolean;
}

export function tableNames(tables?: string | string[]): string[] {
  if (!tables) {
    return [];
  }
  const items = Array.isArray(tables) ? tables : tables.split(",");
  return items.map((item) => item.trim()).filter(Boolean);
}

export function dataSegments(
  props: DataFacts,
  resolveLabel: FactLabelResolver,
): FactSegment[] {
  const tables = tableNames(props.tables);
  if (!tables.length) {
    return templateSegments(resolveLabel("gen_data_none"));
  }
  const model = (props.model ?? "").trim() || "database/models.py";
  if (props.list === false) {
    return templateSegments(
      resolveLabel("gen_data_count", { count: tables.length, model }),
    );
  }
  const declaration = `owned_tables = [${tables.map((table) => `"${table}"`).join(", ")}]`;
  return templateSegments(
    resolveLabel("gen_data_list", { declaration, model }),
  );
}

export function aliasNames(names?: string | string[]): string[] {
  return tableNames(names);
}
