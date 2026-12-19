"""全局 URL 允许列表命令集成测试。"""

import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from akaribot.core.builtins.message.elements import ImageElement
from akaribot.core.i18n import Locale
from akaribot.core.utils.url_audit import GlobalURLAllowlist, URLRuleError, match_regex_rules, validate_regex_pattern
from akaribot.testing import Contains, Empty, Exist, HasI18N, Not, Tester, func_case


@func_case
async def test_url_allowlist_commands(tester: Tester):
    with TemporaryDirectory() as temp_dir:
        directory = Path(temp_dir)
        with (
            patch.object(GlobalURLAllowlist, "directory", directory),
            patch.object(GlobalURLAllowlist, "builtin_path", directory / "global.txt"),
            patch.object(GlobalURLAllowlist, "user_path", directory / "user.txt"),
        ):
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "global.txt").write_text("https://repo.example.test/release\n", encoding="utf-8")
            GlobalURLAllowlist.clear_cache()
            locale = Locale("zh_cn")
            global_source = locale.t("core.message.url-audit.allowlist.source.global")
            user_source = locale.t("core.message.url-audit.allowlist.source.user")
            await tester.integrate(
                "~url-audit allowlist query https://repo.example.test/release",
                HasI18N(
                    "core.message.url-audit.allowlist.query.allowed",
                    url="https://repo.example.test/release",
                    rules=Contains(f"[{global_source}] https://repo.example.test/release") & Not(Contains("{I18N:")),
                ),
                "全局规则应被识别并标记来源",
            )
            await tester.integrate(
                "~url-audit allowlist add https://repo.example.test/release",
                HasI18N("core.message.url-audit.allowlist.add.exists", rule="https://repo.example.test/release"),
                "重复添加全局规则时应提示规则已存在",
            )
            await tester.integrate(
                "~url-audit allowlist add https://example.test/docs/1",
                HasI18N("core.message.url-audit.allowlist.add.success", rule="https://example.test/docs/1"),
                "应能通过命令添加精确 URL 规则",
            )
            await tester.integrate(
                "~url-audit allowlist query https://example.test/docs/1",
                HasI18N(
                    "core.message.url-audit.allowlist.query.allowed",
                    url="https://example.test/docs/1",
                    rules=Contains(f"[{user_source}] https://example.test/docs/1") & Not(Contains("{I18N:")),
                ),
                "精确 URL 规则应立即生效",
            )
            await tester.integrate(
                r"~url-audit allowlist add-regex https://[a-z]{2}\.example\.test/docs/[0-9]+",
                HasI18N(
                    "core.message.url-audit.allowlist.add.success",
                    rule=r"regex:https://[a-z]{2}\.example\.test/docs/[0-9]+",
                ),
                "应能通过命令添加正则表达式 URL 规则",
            )
            await tester.integrate(
                "~url-audit allowlist query https://zh.example.test/docs/42",
                HasI18N(
                    "core.message.url-audit.allowlist.query.allowed",
                    url="https://zh.example.test/docs/42",
                    rules=Contains(f"[{user_source}] " + r"regex:https://[a-z]{2}\.example\.test/docs/[0-9]+")
                    & Not(Contains("{I18N:")),
                ),
                "正则表达式 URL 规则应立即生效",
            )
            await tester.integrate(
                "~url-audit allowlist query https://zhXexampleYtest/docs/42",
                HasI18N("core.message.url-audit.allowlist.query.denied", url="https://zhXexampleYtest/docs/42"),
                "转义点号应仅匹配字面点号而非任意字符",
            )
            await tester.test(
                lambda: (
                    r"regex:https://[a-z]{2}\.example\.test/docs/[0-9]+"
                    in (directory / "user.txt").read_text(encoding="utf-8").splitlines()
                ),
                "命令写入 user.txt 时应保留正则表达式中的反斜杠",
            )
            render = AsyncMock(return_value=["https://example.test/allowlist.png"])
            with patch("akaribot.modules.core.su_tools.url_audit.image_table_render", new=render):
                await tester.integrate(
                    "~url-audit allowlist list",
                    HasI18N("core.message.url-audit.allowlist.list.title") & Exist(ImageElement),
                    "允许列表应渲染为图片表格",
                )
            await tester.test(
                lambda: (
                    render.await_count == 1
                    and render.await_args.args[0].headers
                    == [
                        locale.t("core.message.url-audit.list.table.header.source"),
                        locale.t("core.message.url-audit.list.table.header.type"),
                        locale.t("core.message.url-audit.list.table.header.rule"),
                    ]
                    and [
                        global_source,
                        locale.t("core.message.url-audit.list.table.type.exact"),
                        "https://repo.example.test/release",
                    ]
                    in render.await_args.args[0].data
                    and [
                        user_source,
                        locale.t("core.message.url-audit.list.table.type.regex"),
                        r"https://[a-z]{2}\.example\.test/docs/[0-9]+",
                    ]
                    in render.await_args.args[0].data
                ),
                "允许列表图片表格应包含来源、类型与规则",
            )
            with patch("akaribot.modules.core.su_tools.url_audit.image_table_render", new=AsyncMock(return_value=None)):
                await tester.integrate(
                    "~url-audit allowlist list",
                    Empty(),
                    "WebRender 不可用时允许列表命令输出应为空",
                )
            await tester.integrate(
                "~url-audit allowlist add-regex .*",
                HasI18N(
                    "core.message.url-audit.allowlist.error.invalid",
                    reason=HasI18N("core.message.url-audit.allowlist.error.reason.broad_regex"),
                ),
                "匹配范围过宽的正则表达式应被拒绝",
            )
            await tester.integrate(
                "~url-audit allowlist remove https://example.test/docs/1",
                HasI18N("core.message.url-audit.allowlist.remove.success", rule="https://example.test/docs/1"),
                "应能通过命令删除精确 URL 规则",
            )

            def rejects_unsafe_regex():
                try:
                    validate_regex_pattern(r"https://example\.test/(a+)\1")
                except URLRuleError as exc:
                    return exc.reason == "unsafe_regex"
                return False

            await tester.test(rejects_unsafe_regex, "包含反向引用的正则表达式应被拒绝")

            def catastrophic_regex_is_bounded():
                started = time.monotonic()
                matched = match_regex_rules(
                    "https://example.test/" + "a" * 4000 + "!",
                    (r"https://example\.test/(a+)+$",),
                )
                return not matched and time.monotonic() - started < 0.2

            await tester.test(catastrophic_regex_is_bounded, "存在灾难性回溯的正则表达式应受执行时间限制")
    GlobalURLAllowlist.clear_cache()
    return tester
