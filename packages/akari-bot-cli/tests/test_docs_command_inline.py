"""``akaribot.cli.docs_engine.command_inline`` 的构建阶段行内命令前缀替换测试。"""

import re
from pathlib import Path
from tempfile import TemporaryDirectory

from akaribot.cli.docs_engine.chat_i18n import _non_code_spans
from akaribot.cli.docs_engine.command_inline import DEFAULT_COMMAND_PREFIX, compile_command_inlines
from akaribot.cli.docs_engine.config import DocsConfig, DocsLocaleConfig, DocsSiteConfig, load_config
from akaribot.cli.docs_engine.generator import generate
from akaribot.cli.docs_engine.model import DocCatalog, DocPackage, DocPage
from akaribot.testing import Tester, func_case


class _Instance:
    def __init__(self, root: Path) -> None:
        self.root = root


def _test_default_and_custom_prefix():
    source = (
        '安装后，管理员需要在会话中分别执行 <CommandInline command="module enable <模块名称>" /> 启用对应的模块。\n'
        "查询请使用 <CommandInline command='wiki set <站点地址>' /> 或 <CommandInline command=\"help\" />。\n"
    )
    warnings_default: list[str] = []
    default_out = compile_command_inlines(source, "", source="demo/index.md", warnings=warnings_default)

    warnings_slash: list[str] = []
    slash_out = compile_command_inlines(source, "/", source="demo/index.md", warnings=warnings_slash)

    warnings_bang: list[str] = []
    bang_out = compile_command_inlines(source, "!", source="demo/index.md", warnings=warnings_bang)

    return (
        DEFAULT_COMMAND_PREFIX == "~"
        and warnings_default == []
        and warnings_slash == []
        and warnings_bang == []
        and "`~module enable <模块名称>`" in default_out
        and "`~wiki set <站点地址>`" in default_out
        and "`~help`" in default_out
        and "`/module enable <模块名称>`" in slash_out
        and "`/wiki set <站点地址>`" in slash_out
        and "`/help`" in slash_out
        and "`!module enable <模块名称>`" in bang_out
        and "<CommandInline" not in default_out
        and "<CommandInline" not in slash_out
    )


def _test_explicit_prefix_override_and_paired_tags():
    source = (
        '自定义覆盖：<CommandInline command="help" prefix="!" />、'
        '无前缀：<CommandInline command="help" prefix="" />、'
        '成对标签：<CommandInline command="ping"></CommandInline>、'
        "正文回退：<CommandInline>about</CommandInline>。\n"
    )
    warnings: list[str] = []
    rendered = compile_command_inlines(source, "/", source="demo/index.md", warnings=warnings)
    return (
        warnings == []
        and "`!help`" in rendered
        and "`help`" in rendered
        and "`/ping`" in rendered
        and "`/about`" in rendered
    )


def _test_placeholders_entities_backticks_and_headings():
    source = (
        '### 等待确认（<CommandInline command="greet reset" />）\n\n'
        '| <CommandInline command="admin add <user>" /> | 添加管理员 |\n\n'
        '实体与反引号：<CommandInline command="echo &quot;a&quot; `b`" /> 与 '
        '<CommandInline command="hi" prefix="`" />。\n'
    )
    warnings: list[str] = []
    rendered = compile_command_inlines(source, "/", source="demo/index.md", warnings=warnings)
    return (
        warnings == []
        and "### 等待确认（`/greet reset`）" in rendered
        and "| `/admin add <user>` | 添加管理员 |" in rendered
        and '`` /echo "a" `b` ``' in rendered
        and "`` `hi ``" in rendered
    )


def _test_skips_code_comments_frontmatter_and_other_tags():
    source = (
        "---\n"
        'title: <CommandInline command="frontmatter" />\n'
        "---\n\n"
        "主目录路径 `~/.akaribot/instances.toml` 与包含匹配 `~`、`!~` 保持原样。\n\n"
        '行内示例：`<CommandInline command="inline_skip" />`\n\n'
        '<!-- <CommandInline command="comment_skip" /> -->\n\n'
        "```markdown\n"
        '<CommandInline command="fence_skip" />\n'
        "```\n\n"
        "~~~md\n"
        '<CommandInline command="tilde_fence_skip" />\n'
        "~~~\n\n"
        "<ChatExample :messages=\"[{ role: 'user', text: '<CommandInline command=&quot;chat_skip&quot; />' }]\" />\n\n"
        '有效正文：<CommandInline command="module enable dice" />\n'
    )
    warnings: list[str] = []
    rendered = compile_command_inlines(source, "!", source="demo/index.md", warnings=warnings)
    return (
        warnings == []
        and 'title: <CommandInline command="frontmatter" />' in rendered
        and "`~/.akaribot/instances.toml`" in rendered
        and "`~`、`!~`" in rendered
        and '`<CommandInline command="inline_skip" />`' in rendered
        and '<!-- <CommandInline command="comment_skip" /> -->' in rendered
        and '<CommandInline command="fence_skip" />' in rendered
        and '<CommandInline command="tilde_fence_skip" />' in rendered
        and "<ChatExample :messages=\"[{ role: 'user', text: '<CommandInline command=&quot;chat_skip&quot; />' }]\" />"
        in rendered
        and "有效正文：`!module enable dice`" in rendered
    )


def _test_malformed_tags_record_warnings_and_continue():
    source = (
        "缺少命令：<CommandInline />\n"
        '空命令：<CommandInline command="   " />\n'
        '未闭合：<CommandInline command="help">\n'
        '后续正常：<CommandInline command="status" />\n'
    )
    warnings: list[str] = []
    rendered = compile_command_inlines(source, "/", source="demo/broken.md", warnings=warnings)
    return (
        len(warnings) == 3
        and all("demo/broken.md" in item for item in warnings)
        and "<CommandInline />" in rendered
        and '<CommandInline command="   " />' in rendered
        and '<CommandInline command="help">' in rendered
        and "后续正常：`/status`" in rendered
    )


def _test_generator_reads_config_prefix_and_fallback_locales():
    with TemporaryDirectory(prefix="akari-cmd-inline-") as raw:
        root = Path(raw)
        (root / "config" / "global").mkdir(parents=True)
        (root / "config" / "global" / "config.global.toml").write_text(
            '[config]\ncommand_prefix = ["~", "～"]\n',
            encoding="utf-8",
        )
        (root / "config" / "config.toml").write_text(
            '[config]\ncommand_prefix = ["/", "!"]\n',
            encoding="utf-8",
        )
        doc_dir = root / "pkg" / "docs"
        (doc_dir / "en-US").mkdir(parents=True)
        (doc_dir / "index.md").write_text(
            '# Demo\n\n执行 <CommandInline command="module enable <模块名称>" />。\n',
            encoding="utf-8",
        )
        (doc_dir / "development.md").write_text(
            '# 开发\n\n执行 <CommandInline command="demo reload" />。\n',
            encoding="utf-8",
        )
        (doc_dir / "en-US" / "index.md").write_text(
            '# Demo\n\nRun <CommandInline command="module enable <module>" />.\n',
            encoding="utf-8",
        )
        package = DocPackage(
            key="module-demo",
            group="module",
            dist="akari-bot-module-demo",
            name="demo",
            version="1.0.0",
            title="demo",
            summary="",
            doc_path=doc_dir,
            pages=(DocPage("index.md", "Demo", 0), DocPage("development.md", "开发", 20)),
        )
        loaded = load_config(_Instance(root))
        config = DocsConfig(
            root=root,
            site=DocsSiteConfig(command_prefix=loaded.site.command_prefix),
            locales=(
                DocsLocaleConfig(tag="zh-CN", label="简体中文"),
                DocsLocaleConfig(tag="en-US", label="English"),
            ),
        )
        src_dir = root / "cache" / "docs" / "src"
        warnings: list[str] = []
        generate(DocCatalog(packages=(package,)), src_dir, config, warnings=warnings)
        zh_index = (src_dir / "module-demo" / "index.md").read_text(encoding="utf-8")
        en_index = (src_dir / "en-US" / "module-demo" / "index.md").read_text(encoding="utf-8")
        en_dev_fallback = (src_dir / "en-US" / "module-demo" / "development.md").read_text(encoding="utf-8")

        # 清空核心配置前缀后，构建阶段回退至默认前缀。
        (root / "config" / "config.toml").write_text("[config]\ncommand_prefix = []\n", encoding="utf-8")
        empty_config = load_config(_Instance(root))
        fallback_warnings: list[str] = []
        generate(DocCatalog(packages=(package,)), src_dir, empty_config, warnings=fallback_warnings)
        zh_fallback = (src_dir / "module-demo" / "index.md").read_text(encoding="utf-8")
    return (
        warnings == []
        and fallback_warnings == []
        and "`/module enable <模块名称>`" in zh_index
        and "`/module enable <module>`" in en_index
        and "`/demo reload`" in en_dev_fallback
        and empty_config.site.command_prefix == ""
        and "`~module enable <模块名称>`" in zh_fallback
    )


def _test_real_repo_command_inlines_zero_warnings():
    repo_root = Path(__file__).resolve().parents[3]
    packages_dir = repo_root / "packages"
    if not packages_dir.is_dir():
        return True
    warnings: list[str] = []
    checked_tags = 0
    for doc_dir in sorted(packages_dir.rglob("docs")):
        if not doc_dir.is_dir():
            continue
        if any(part in {"tests", "node_modules", ".vitepress", "vendor"} for part in doc_dir.parts):
            continue
        for md_path in sorted(doc_dir.rglob("*.md")):
            raw = md_path.read_text(encoding="utf-8")
            if "<CommandInline" not in raw:
                continue
            checked_tags += len(re.findall(r"<CommandInline\b", raw))
            rendered = compile_command_inlines(raw, "/", source=str(md_path.relative_to(repo_root)), warnings=warnings)
            # 展开后的非代码正文中不得残留未展开的 CommandInline 标签。
            for start, end, is_code in _non_code_spans(rendered):
                if not is_code and "<CommandInline" in rendered[start:end]:
                    return False
    return checked_tags > 0 and warnings == []


@func_case
async def test_docs_command_inline(tester: Tester):
    """cli.docs_engine.command_inline 构建阶段行内命令前缀替换测试"""
    await tester.test(_test_default_and_custom_prefix, "使用默认回退前缀与自定义前缀展开行内命令")
    await tester.test(_test_explicit_prefix_override_and_paired_tags, "支持指定前缀覆盖、无前缀与成对标签")
    await tester.test(
        _test_placeholders_entities_backticks_and_headings, "在标题、表格、尖括号占位符与反引号场景正确展开"
    )
    await tester.test(
        _test_skips_code_comments_frontmatter_and_other_tags, "跳过代码区、注释、front matter 与其他组件标签"
    )
    await tester.test(_test_malformed_tags_record_warnings_and_continue, "标签缺失命令或未闭合时记录警告并保留原样")
    await tester.test(
        _test_generator_reads_config_prefix_and_fallback_locales, "站点生成从实例配置读取前缀并覆盖多语言与回退页"
    )
    await tester.test(_test_real_repo_command_inlines_zero_warnings, "整个仓库包文档 CommandInline 构建阶段展开无警告")
    return tester
