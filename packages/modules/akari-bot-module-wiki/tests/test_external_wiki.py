"""wiki 模块集成测试，覆盖基础查询、URL 策略、search、iw、headers 与 prefix。"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from akaribot.core.utils.url_audit import GlobalURLAllowlist, GlobalURLBlocklist
from akaribot.testing import All, Contains, HasI18N, Not, Tester, func_case
from akaribot.testing.mock.session import MockMessageSession

START_WIKI = "~wiki set https://zh.minecraft.wiki/api.php"
_original_mock_session_init = MockMessageSession.async_init


async def _init_url_manager_session(self, msg):
    await _original_mock_session_init(self, msg)
    self.session_info.use_url_manager = True


@func_case
async def test_wiki(tester: Tester):
    """wiki 模块测试，验证 MediaWiki 查询。"""
    await tester.integrate(START_WIKI, HasI18N("wiki.message.set.success"), "wiki set 应提示成功")
    await tester.integrate("~wiki", Contains("Minecraft"), "wiki 应返回 Minecraft Wiki 内容")
    await tester.integrate("~wiki Minecraft", Contains("Minecraft"), "wiki Minecraft 应返回页面内容")
    return tester


@func_case
async def test_wiki_set_url_policy(tester: Tester):
    """wiki set 按规范 API 端点的全局 URL 策略判定可信状态测试。"""
    from akaribot.modules.wiki.database.models import WikiTargetInfo

    api = "https://zh.minecraft.wiki/api.php"
    with TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        allowlist_directory = root / "allowlist"
        blocklist_directory = root / "blocklist"
        with (
            patch.object(GlobalURLAllowlist, "directory", allowlist_directory),
            patch.object(GlobalURLAllowlist, "builtin_path", allowlist_directory / "global.txt"),
            patch.object(GlobalURLAllowlist, "user_path", allowlist_directory / "user.txt"),
            patch.object(GlobalURLBlocklist, "directory", blocklist_directory),
            patch.object(GlobalURLBlocklist, "builtin_path", blocklist_directory / "global.txt"),
            patch.object(GlobalURLBlocklist, "user_path", blocklist_directory / "user.txt"),
            patch.object(MockMessageSession, "async_init", _init_url_manager_session),
        ):
            GlobalURLAllowlist.clear_cache()
            GlobalURLBlocklist.clear_cache()
            try:
                GlobalURLBlocklist.add_user_rule(api)
                await tester.integrate(
                    START_WIKI,
                    HasI18N("wiki.message.invalid.blocked"),
                    "wiki set 应拦截全局 URL 阻止列表中的 API",
                )
                blocked_target = await WikiTargetInfo.get_by_target_id("TEST|Console|0")
                await tester.test(lambda: blocked_target.api_link is None, "处于阻止列表中的 Wiki 默认绑定应保持为空")

                GlobalURLBlocklist.remove_user_rule(api)
                await tester.integrate(
                    START_WIKI,
                    All(
                        HasI18N("wiki.message.set.success"),
                        HasI18N("wiki.message.url_policy.untrust"),
                    ),
                    "wiki set 应提示 API 未加入全局 URL 允许列表",
                )
                untrusted_target = await WikiTargetInfo.get_by_target_id("TEST|Console|0")
                await tester.test(
                    lambda: untrusted_target.api_link == api, "未加入允许列表的 Wiki API 提示后仍应完成绑定"
                )

                GlobalURLAllowlist.add_user_rule(api)
                await tester.integrate(
                    START_WIKI,
                    All(
                        HasI18N("wiki.message.set.success"),
                        Not(HasI18N("wiki.message.url_policy.untrust")),
                    ),
                    "全局 URL 允许列表中的 API 应作为可信 Wiki",
                )

                GlobalURLBlocklist.add_user_rule(api)
                with (
                    patch("akaribot.modules.wiki.utils.wikilib.WikiLib.parse_page_info", side_effect=AssertionError),
                    patch("akaribot.modules.wiki.utils.wikilib.WikiLib.search_page", side_effect=AssertionError),
                ):
                    await tester.integrate(
                        "~wiki Minecraft",
                        HasI18N("wiki.message.invalid.blocked"),
                        "已绑定 Wiki 的 API 进入全局阻止列表后应拒绝页面查询",
                    )
                    await tester.integrate(
                        "~wiki search Minecraft",
                        HasI18N("wiki.message.invalid.blocked"),
                        "已绑定 Wiki 的 API 进入全局阻止列表后应拒绝搜索",
                    )
            finally:
                GlobalURLAllowlist.clear_cache()
                GlobalURLBlocklist.clear_cache()
    return tester


@func_case
async def test_wiki_search(tester: Tester):
    """wiki search 搜索测试。"""
    await tester.integrate(START_WIKI, HasI18N("wiki.message.set.success"), "设置 Wiki")
    await tester.integrate(
        "~wiki search Minecraft",
        All(HasI18N("wiki.message.search"), Contains("Minecraft")),
        "wiki search 应返回搜索结果",
    )
    return tester


@func_case
async def test_wiki_iw_manage(tester: Tester):
    """wiki iw 管理测试。"""
    await tester.integrate(
        "~wiki iw list",
        All(HasI18N("wiki.message.iw.list.none"), Contains("Interwiki")),
        "wiki iw list 应显示 InterWiki 列表",
    )
    return tester


@func_case
async def test_wiki_headers_manage(tester: Tester):
    """wiki headers 管理测试。"""
    await tester.integrate(START_WIKI, HasI18N("wiki.message.set.success"), "设置 Wiki")
    await tester.integrate(
        "~wiki headers show",
        HasI18N("wiki.message.headers.show", headers=Contains("accept-language")),
        "wiki headers show 应显示请求标头",
    )
    return tester


@func_case
async def test_wiki_prefix_manage(tester: Tester):
    """wiki prefix 管理测试。"""
    await tester.integrate(START_WIKI, HasI18N("wiki.message.set.success"), "设置 Wiki")
    await tester.integrate(
        "~wiki prefix set Test",
        HasI18N("wiki.message.prefix.set.success", wiki_prefix="Test"),
        "wiki prefix set 应提示设置结果",
    )
    await tester.integrate(
        "~wiki prefix reset",
        HasI18N("wiki.message.prefix.reset.success"),
        "wiki prefix reset 应提示重置",
    )
    return tester


@func_case
async def test_wiki_not_found(tester: Tester):
    """wiki 不存在页面测试。"""
    await tester.integrate(START_WIKI, HasI18N("wiki.message.set.success"), "设置 Wiki")
    await tester.integrate(
        "~wiki nonexistent_page_xyz_12345",
        HasI18N("wiki.message.not_found", title="Nonexistent page xyz 12345"),
        "不存在的页面应提示未找到",
    )
    return tester


@func_case
async def test_wiki_start_wiki_not_set(tester: Tester):
    """未设置默认 Wiki 提示测试。"""
    await tester.integrate("~wiki Minecraft", HasI18N("wiki.message.set.not_set"), "wiki 查询应提示未设置默认 Wiki")
    await tester.integrate(
        "~wiki search Minecraft", HasI18N("wiki.message.set.not_set"), "wiki search 应提示未设置默认 Wiki"
    )
    return tester
