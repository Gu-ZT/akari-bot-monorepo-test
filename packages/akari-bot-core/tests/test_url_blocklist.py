"""全局 URL 阻止列表命令集成测试。"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from akaribot.core.builtins.message.elements import ImageElement
from akaribot.core.i18n import Locale
from akaribot.core.utils.url_audit import GlobalURLBlocklist
from akaribot.testing import Contains, Empty, Exist, HasI18N, Not, Tester, func_case


@func_case
async def test_url_blocklist_commands(tester: Tester):
    with TemporaryDirectory() as temp_dir:
        directory = Path(temp_dir)
        with (
            patch.object(GlobalURLBlocklist, "directory", directory),
            patch.object(GlobalURLBlocklist, "builtin_path", directory / "global.txt"),
            patch.object(GlobalURLBlocklist, "user_path", directory / "user.txt"),
        ):
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "global.txt").write_text("https://repo-blocked.example.test/release\n", encoding="utf-8")
            GlobalURLBlocklist.clear_cache()
            locale = Locale("zh_cn")
            global_source = locale.t("core.message.url-audit.blocklist.source.global")
            user_source = locale.t("core.message.url-audit.blocklist.source.user")
            await tester.integrate(
                "~url-audit blocklist query https://repo-blocked.example.test/release",
                HasI18N(
                    "core.message.url-audit.blocklist.query.blocked",
                    url="https://repo-blocked.example.test/release",
                    rules=Contains(f"[{global_source}] https://repo-blocked.example.test/release")
                    & Not(Contains("{I18N:")),
                ),
                "全局阻止列表规则应被识别并标记来源",
            )
            await tester.integrate(
                "~url-audit blocklist add https://repo-blocked.example.test/release",
                HasI18N(
                    "core.message.url-audit.blocklist.add.exists", rule="https://repo-blocked.example.test/release"
                ),
                "重复添加全局阻止列表规则时应提示规则已存在",
            )
            await tester.integrate(
                "~url-audit blocklist add https://blocked.example.test/docs/1",
                HasI18N("core.message.url-audit.blocklist.add.success", rule="https://blocked.example.test/docs/1"),
                "应能通过命令添加精确 URL 阻止列表规则",
            )
            await tester.integrate(
                "~url-audit blocklist query https://blocked.example.test/docs/1",
                HasI18N(
                    "core.message.url-audit.blocklist.query.blocked",
                    url="https://blocked.example.test/docs/1",
                    rules=Contains(f"[{user_source}] https://blocked.example.test/docs/1") & Not(Contains("{I18N:")),
                ),
                "精确 URL 阻止列表规则应立即生效",
            )
            await tester.integrate(
                r"~url-audit blocklist add-regex https://blocked-[a-z]{2}\.example\.test/docs/[0-9]+",
                HasI18N(
                    "core.message.url-audit.blocklist.add.success",
                    rule=r"regex:https://blocked-[a-z]{2}\.example\.test/docs/[0-9]+",
                ),
                "应能通过命令添加正则表达式 URL 阻止列表规则",
            )
            await tester.integrate(
                "~url-audit blocklist query https://blocked-zh.example.test/docs/42",
                HasI18N(
                    "core.message.url-audit.blocklist.query.blocked",
                    url="https://blocked-zh.example.test/docs/42",
                    rules=Contains(f"[{user_source}] " + r"regex:https://blocked-[a-z]{2}\.example\.test/docs/[0-9]+")
                    & Not(Contains("{I18N:")),
                ),
                "正则表达式 URL 阻止列表规则应立即生效",
            )
            await tester.integrate(
                "~url-audit blocklist query https://blocked-zhXexampleYtest/docs/42",
                HasI18N(
                    "core.message.url-audit.blocklist.query.allowed", url="https://blocked-zhXexampleYtest/docs/42"
                ),
                "转义点号应仅匹配字面点号而非任意字符",
            )
            await tester.test(
                lambda: (
                    r"regex:https://blocked-[a-z]{2}\.example\.test/docs/[0-9]+"
                    in (directory / "user.txt").read_text(encoding="utf-8").splitlines()
                ),
                "命令写入 user.txt 时应保留正则表达式中的反斜杠",
            )
            render = AsyncMock(return_value=["https://example.test/blocklist.png"])
            with patch("akaribot.modules.core.su_tools.url_audit.image_table_render", new=render):
                await tester.integrate(
                    "~url-audit blocklist list",
                    HasI18N("core.message.url-audit.blocklist.list.title") & Exist(ImageElement),
                    "阻止列表应渲染为图片表格",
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
                        "https://repo-blocked.example.test/release",
                    ]
                    in render.await_args.args[0].data
                    and [
                        user_source,
                        locale.t("core.message.url-audit.list.table.type.regex"),
                        r"https://blocked-[a-z]{2}\.example\.test/docs/[0-9]+",
                    ]
                    in render.await_args.args[0].data
                ),
                "阻止列表图片表格应包含来源、类型与规则",
            )
            with patch("akaribot.modules.core.su_tools.url_audit.image_table_render", new=AsyncMock(return_value=None)):
                await tester.integrate(
                    "~url-audit blocklist list",
                    Empty(),
                    "WebRender 不可用时阻止列表命令输出应为空",
                )
            await tester.integrate(
                "~url-audit blocklist add-regex .*",
                HasI18N(
                    "core.message.url-audit.blocklist.error.invalid",
                    reason=HasI18N("core.message.url-audit.blocklist.error.reason.broad_regex"),
                ),
                "阻止列表中匹配范围过宽的正则表达式应被拒绝",
            )
            await tester.integrate(
                "~url-audit blocklist remove https://blocked.example.test/docs/1",
                HasI18N("core.message.url-audit.blocklist.remove.success", rule="https://blocked.example.test/docs/1"),
                "应能通过命令删除精确 URL 阻止列表规则",
            )
    GlobalURLBlocklist.clear_cache()
    return tester
