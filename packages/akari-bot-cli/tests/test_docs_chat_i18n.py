"""``akaribot.cli.docs_engine.chat_i18n`` 的构建阶段本地化展开与模块属性注入测试。"""

import html
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from akari_bot_i18n.i18n import TERM_KEY_PREFIX

from akaribot.cli.docs_engine.chat_i18n import (
    JsLiteralError,
    LocaleBundle,
    compile_chat_examples,
    inject_module_fact_props,
    locale_dirs_for_packages,
    normalize_locale_tag,
    parse_js_literal,
)
from akaribot.cli.docs_engine.model import DocPackage, DocPage
from akaribot.testing import Tester, func_case


def _extract_attr(rendered: str, name: str) -> object:
    match = re.search(rf'{re.escape(name)}="([^"]*)"', rendered)
    assert match is not None, f"missing attribute {name} in {rendered}"
    return json.loads(html.unescape(match.group(1)))


def _bundle(messages: dict[str, str], terms: dict[str, str] | None = None, *, locale: str = "zh_cn") -> LocaleBundle:
    prefixed_terms = {
        (key if key.startswith(TERM_KEY_PREFIX) else f"{TERM_KEY_PREFIX}{key}"): value
        for key, value in (terms or {}).items()
    }
    return LocaleBundle(locale, {locale: messages}, {locale: prefixed_terms})


def _test_parse_js_literal():
    parsed = parse_js_literal(
        """
        [
          // 单行注释
          { role: 'user', text: "第一行\\n第二行", flag: true, count: -3.5, empty: null, },
          /* 块注释 */
          { role: "bot", key: 'demo.ok', params: { ch: '\\u4e2d\\x41' } },
        ]
        """
    )
    try:
        parse_js_literal("{ bad: foo() }")
    except JsLiteralError:
        rejected = True
    else:
        rejected = False
    return (
        parsed[0] == {"role": "user", "text": "第一行\n第二行", "flag": True, "count": -3.5, "empty": None}
        and parsed[1]["params"]["ch"] == "中A"
        and rejected
    )


def _test_basic_key_params_and_nested_i18n():
    bundle = _bundle(
        {
            "demo.greet": "你好，${name}。${extra}",
            "demo.extra": "当前等级为 ${level}",
        }
    )
    source = (
        '<ChatExample v-bind:messages="['
        "{ role: 'user', text: '~hi' },"
        "{ role: 'bot', key: 'demo.greet', params: { name: '小可', extra: { key: 'demo.extra', params: { level: 3 } } } }"
        ']" />'
    )
    warnings: list[str] = []
    rendered = compile_chat_examples(source, bundle, source="demo/index.md", warnings=warnings)
    messages = _extract_attr(rendered, ":messages")
    return (
        warnings == []
        and "v-bind:messages" not in rendered
        and messages
        == [
            {"role": "user", "text": "~hi"},
            {"role": "bot", "text": "你好，小可。当前等级为 3"},
        ]
    )


def _test_parts_lines_and_markdown():
    bundle = _bundle(
        {
            "demo.head": "查询结果",
            "demo.tail": "耗时 ${ms} ms",
            "demo.body": "**成功**：${item}",
        }
    )
    source = (
        '<ChatExample :messages="['
        "{ role: 'bot', parts: ['@小明 ', { key: 'demo.head' }, ' · ', { key: 'demo.tail', params: { ms: 12 } }] },"
        "{ role: 'bot', markdown: true, lines: ["
        "'![结果](res.png)',"
        "{ key: 'demo.body', params: { item: 'OK' } },"
        "{ parts: ['备注：', { key: 'demo.head' }] }"
        "] }"
        ']" />'
    )
    warnings: list[str] = []
    rendered = compile_chat_examples(source, bundle, source="demo/index.md", warnings=warnings)
    messages = _extract_attr(rendered, ":messages")
    return warnings == [] and messages == [
        {"role": "bot", "text": "@小明 查询结果 · 耗时 12 ms"},
        {"role": "bot", "text": "![结果](res.png)\n**成功**：OK\n备注：查询结果", "markdown": True},
    ]


def _test_scope_term_and_recursive_i18n():
    bundle = _bundle(
        {
            "demo.welcome": "欢迎来到当前{TERM:target}！{I18N:demo.suffix}",
            "demo.suffix": "当前{TERM:target}权限：${role}",
        },
        {
            "target": "场景",
            "target.qq.group": "群聊",
            "target.private": "私聊",
            "target.discord": "频道",
        },
    )
    source = (
        '<ChatExample scope="qq.group" :messages="['
        "{ role: 'bot', key: 'demo.welcome', params: { role: '管理员' } },"
        "{ role: 'bot', scope: 'private', key: 'demo.suffix', params: { role: '成员' } },"
        "{ role: 'bot', scope: 'discord', key: 'demo.suffix', params: { role: '成员' } }"
        ']" />'
    )
    warnings: list[str] = []
    rendered = compile_chat_examples(source, bundle, source="demo/index.md", warnings=warnings)
    messages = _extract_attr(rendered, ":messages")
    return (
        warnings == []
        and "scope=" not in rendered
        and messages
        == [
            {"role": "bot", "text": "欢迎来到当前群聊！当前群聊权限：管理员"},
            {"role": "bot", "text": "当前私聊权限：成员"},
            {"role": "bot", "text": "当前频道权限：成员"},
        ]
    )


def _test_buttons_caption_and_card():
    bundle = _bundle(
        {
            "demo.caption": "演示：${topic}",
            "demo.btn": "确认${item}",
            "demo.loading": "正在处理…",
            "demo.reply": "已完成 ${item}",
            "demo.sub_btn": "详情",
            "demo.sub_reply": "**详情**：${info}",
            "demo.card_title": "结果卡片",
            "demo.card_body": "得分 ${score}",
        }
    )
    source = (
        "<ChatExample :caption=\"{ key: 'demo.caption', params: { topic: '按钮' } }\" "
        ":card=\"{ title: { key: 'demo.card_title' }, body: { key: 'demo.card_body', params: { score: 98 } } }\" "
        ':buttons="['
        "{ label: { key: 'demo.btn', params: { item: '绑定' } }, "
        "loading: { key: 'demo.loading' }, "
        "reply: { key: 'demo.reply', params: { item: '绑定' } }, "
        "buttons: [{ label: { key: 'demo.sub_btn' }, dismiss: true, "
        "reply: { markdown: true, key: 'demo.sub_reply', params: { info: '无异常' } } }] }"
        ']" />'
    )
    warnings: list[str] = []
    rendered = compile_chat_examples(source, bundle, source="demo/index.md", warnings=warnings)
    buttons = _extract_attr(rendered, ":buttons")
    card = _extract_attr(rendered, ":card")
    return (
        warnings == []
        and 'caption="演示：按钮"' in rendered
        and card == {"title": "结果卡片", "body": "得分 98"}
        and buttons
        == [
            {
                "label": "确认绑定",
                "loading": "正在处理…",
                "reply": "已完成 绑定",
                "buttons": [
                    {
                        "label": "详情",
                        "dismiss": True,
                        "messages": [{"role": "bot", "text": "**详情**：无异常", "markdown": True}],
                    }
                ],
            }
        ]
    )


def _test_backticks_and_code_exclusions():
    bundle = _bundle({"demo.echo": "命令 `${cmd}` 已生效"})
    source = (
        "行内示例：`<ChatExample :messages=\"[{ role: 'bot', key: 'demo.missing' }]\" />`\n\n"
        "<!-- <ChatExample :messages=\"[{ role: 'bot', key: 'demo.missing' }]\" /> -->\n\n"
        "```vue\n"
        "<ChatExample :messages=\"[{ role: 'bot', key: 'demo.missing' }]\" />\n"
        "```\n\n"
        "<ChatExample :log=\"['U: hi', 'B: ok']\" />\n\n"
        '<ChatExample :messages="['
        "{ role: 'user', text: '输入 `~greet` 或 ```raw``` 测试' },"
        "{ role: 'bot', key: 'demo.echo', params: { cmd: '~greet' } }"
        ']" />\n'
    )
    warnings: list[str] = []
    rendered = compile_chat_examples(source, bundle, source="demo/index.md", warnings=warnings)
    return (
        warnings == []
        and "`<ChatExample :messages=\"[{ role: 'bot', key: 'demo.missing' }]\" />`" in rendered
        and "<!-- <ChatExample :messages=\"[{ role: 'bot', key: 'demo.missing' }]\" /> -->" in rendered
        and "```vue\n<ChatExample :messages=\"[{ role: 'bot', key: 'demo.missing' }]\" />\n```" in rendered
        and "<ChatExample :log=\"['U: hi', 'B: ok']\" />" in rendered
        and "输入 `~greet` 或 ```raw``` 测试" in rendered
        and "命令 `~greet` 已生效" in rendered
    )


def _test_locale_fallback_isolation_and_warnings():
    import akari_bot_i18n

    before_store = getattr(akari_bot_i18n, "_store", None)
    before_keys = set(before_store.keys()) if isinstance(before_store, dict) else set()
    with TemporaryDirectory(prefix="akari-chat-i18n-") as raw:
        root = Path(raw)
        core_locales = root / "core" / "locales"
        (core_locales / "terms").mkdir(parents=True)
        (core_locales / "zh_cn.json").write_text(json.dumps({"core.ok": "完成于{TERM:target}"}), encoding="utf-8")
        (core_locales / "terms" / "zh_cn.json").write_text(
            json.dumps({"target": "场景", "target.qq.group": "群聊"}), encoding="utf-8"
        )
        demo_locales = root / "demo" / "locales"
        demo_locales.mkdir(parents=True)
        (demo_locales / "zh_cn.json").write_text(
            json.dumps({"demo.only_zh": "仅中文", "demo.both": "中文 ${x}", "demo.bad_term": "{TERM:unknown}"}),
            encoding="utf-8",
        )
        (demo_locales / "en_us.json").write_text(json.dumps({"demo.both": "English ${x}"}), encoding="utf-8")

        bundle = LocaleBundle.from_packages("en-US", "demo", {"core": core_locales, "demo": demo_locales})
        warnings: list[str] = []
        source = (
            '<ChatExample scope="qq.group" :messages="['
            "{ role: 'bot', key: 'demo.both', params: { x: '1' } },"
            "{ role: 'bot', key: 'demo.only_zh' },"
            "{ role: 'bot', key: 'core.ok' },"
            "{ role: 'bot', key: 'demo.missing' },"
            "{ role: 'bot', key: 'demo.both' },"
            "{ role: 'bot', key: 'demo.bad_term' }"
            ']" />\n'
            '<ChatExample :messages="[{ broken: (1+2) }]" />'
        )
        rendered = compile_chat_examples(source, bundle, source="demo/index.md", warnings=warnings)
    after_store = getattr(akari_bot_i18n, "_store", None)
    after_keys = set(after_store.keys()) if isinstance(after_store, dict) else set()
    return (
        normalize_locale_tag("zh-CN") == "zh_cn"
        and normalize_locale_tag("en-US") == "en_us"
        and "English 1" in rendered
        and "仅中文" in rendered
        and "完成于群聊" in rendered
        and any("demo.missing" in item for item in warnings)
        and any("缺少参数" in item and "x" in item for item in warnings)
        and any("unknown" in item for item in warnings)
        and any("解析失败" in item for item in warnings)
        and before_keys == after_keys
    )


def _test_inject_module_fact_props():
    facts = {
        "manifest": {"owned_tables": ["module_demo_bind", "module_demo_log"]},
        "aliases": ["d", "demo_alias"],
    }
    source = (
        "# Demo\n\n"
        "<ModuleAlias />\n"
        '<ModuleAlias names="custom" />\n'
        "<ModuleData />\n"
        '<ModuleData :list="false" />\n'
        '<ModuleData tables="explicit_table" />\n'
        "`<ModuleData />`\n"
        "```md\n<ModuleAlias />\n```\n"
    )
    rendered = inject_module_fact_props(source, facts)
    return (
        '<ModuleAlias names="d,demo_alias" />' in rendered
        and '<ModuleAlias names="custom" />' in rendered
        and '<ModuleData tables="module_demo_bind,module_demo_log" />' in rendered
        and '<ModuleData tables="module_demo_bind,module_demo_log" :list="false" />' in rendered
        and '<ModuleData tables="explicit_table" />' in rendered
        and "`<ModuleData />`" in rendered
        and "```md\n<ModuleAlias />\n```" in rendered
    )


def _test_real_repo_chat_examples_zero_warnings():
    repo_root = Path(__file__).resolve().parents[3]
    packages_dir = repo_root / "packages"
    if not packages_dir.is_dir():
        return True
    doc_packages: list[DocPackage] = []
    for doc_dir in sorted(packages_dir.rglob("docs")):
        if not doc_dir.is_dir():
            continue
        if any(part in {"tests", "node_modules", ".vitepress", "vendor"} for part in doc_dir.parts):
            continue
        parent = doc_dir.parent
        if parent.name == "core" and parent.parent.name == "akaribot":
            key = "core"
        elif parent.name == "core" and parent.parent.name == "modules":
            key = "builtin"
        else:
            key = f"{parent.parent.name}-{parent.name}"
        doc_packages.append(
            DocPackage(
                key=key,
                group="module",
                dist=key,
                name=parent.name,
                version="0.0.0",
                title=key,
                summary="",
                doc_path=doc_dir,
                pages=(DocPage("index.md", key, 0),),
            )
        )
    locale_dirs = locale_dirs_for_packages(doc_packages)
    warnings: list[str] = []
    checked_tags = 0
    for package in doc_packages:
        bundle = LocaleBundle.from_packages("zh-CN", package.key, locale_dirs)
        for md_path in sorted(package.doc_path.rglob("*.md")):
            raw = md_path.read_text(encoding="utf-8")
            if "<ChatExample" not in raw:
                continue
            checked_tags += len(re.findall(r"<ChatExample\b", raw))
            compile_chat_examples(raw, bundle, source=f"{package.key}/{md_path.name}", warnings=warnings)
    return checked_tags > 0 and warnings == []


@func_case
async def test_docs_chat_i18n(tester: Tester):
    """cli.docs_engine.chat_i18n 构建阶段本地化与静态属性注入测试"""
    await tester.test(_test_parse_js_literal, "解析 Vue 属性中的 JS 对象与数组字面量")
    await tester.test(_test_basic_key_params_and_nested_i18n, "展开 key、params、嵌套 i18n 与 v-bind 前缀")
    await tester.test(_test_parts_lines_and_markdown, "展开 parts、lines 拼接并保留 markdown 标志")
    await tester.test(_test_scope_term_and_recursive_i18n, "按 scope 展开 TERM 与递归 I18N 引用")
    await tester.test(_test_buttons_caption_and_card, "递归展开 buttons、caption 与 card")
    await tester.test(_test_backticks_and_code_exclusions, "保留属性值内反引号并跳过代码区与注释区")
    await tester.test(_test_locale_fallback_isolation_and_warnings, "多语言回退、全局存储隔离与警告记录")
    await tester.test(_test_inject_module_fact_props, "为省略参数的 ModuleData 与 ModuleAlias 注入静态属性")
    await tester.test(_test_real_repo_chat_examples_zero_warnings, "整个仓库文档 ChatExample 构建阶段展开无警告")
    return tester
