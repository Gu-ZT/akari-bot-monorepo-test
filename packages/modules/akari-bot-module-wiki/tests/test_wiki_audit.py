"""wiki-audit 全局 URL 允许列表与阻止列表命令集成测试。"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from akaribot.core.utils.url_audit import GlobalURLAllowlist, GlobalURLBlocklist
from akaribot.modules.wiki.utils.wikilib import BlockedWikiError, WikiInfo, WikiLib, WikiStatus
from akaribot.testing import All, Contains, HasI18N, Tester, func_case

PAGE_URL = "https://wiki.example.test/wiki/Example_Page"
API_URL = "https://wiki.example.test/w/api.php"


@func_case
async def test_wiki_audit_global_allowlist(tester: Tester):
    """wiki-audit 命令管理全局 URL 允许列表与阻止列表测试。"""
    resolver = AsyncMock(
        return_value=WikiStatus(
            available=True,
            value=WikiInfo(api=API_URL, name="Example Wiki"),
            message="",
        )
    )
    cache_resolver = AsyncMock(
        return_value=WikiStatus(
            available=True,
            value=WikiInfo(api=API_URL, name="Example Wiki"),
            message="",
        )
    )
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
            patch.object(WikiLib, "check_wiki_available", new=resolver),
            patch.object(WikiLib, "check_wiki_info_from_database_cache", new=cache_resolver),
        ):
            GlobalURLAllowlist.clear_cache()
            GlobalURLBlocklist.clear_cache()
            await tester.integrate(
                f"~wiki-audit trust {PAGE_URL}",
                HasI18N("core.message.url-audit.allowlist.add.success", rule=API_URL),
                "wiki-audit 应将页面解析所得的 API URL 加入全局允许列表",
            )
            await tester.test(
                lambda: (
                    GlobalURLAllowlist.is_allowed(API_URL)
                    and not GlobalURLAllowlist.is_allowed(PAGE_URL)
                    and GlobalURLAllowlist.user_path.read_text(encoding="utf-8").splitlines() == [API_URL]
                ),
                "wiki-audit 应仅写入规范 API URL",
            )
            await tester.integrate(
                f"~wiki-audit query {PAGE_URL}",
                HasI18N("core.message.url-audit.allowlist.query.allowed", url=API_URL, rules=Contains(API_URL)),
                "query 应查询页面对应 API URL 的全局允许列表状态",
            )
            await tester.integrate(
                f"~wau trust {PAGE_URL}",
                HasI18N("core.message.url-audit.allowlist.add.exists", rule=API_URL),
                "wiki-audit 别名应生效且重复添加具备幂等性",
            )
            await tester.integrate(
                f"~wiki-audit block {PAGE_URL}",
                HasI18N("core.message.url-audit.blocklist.add.success", rule=API_URL),
                "block 应将解析所得的 API URL 加入全局阻止列表",
            )
            await tester.test(
                lambda: (
                    GlobalURLBlocklist.is_blocked(API_URL)
                    and not GlobalURLBlocklist.is_blocked(PAGE_URL)
                    and GlobalURLBlocklist.user_path.read_text(encoding="utf-8").splitlines() == [API_URL]
                ),
                "block 应仅写入规范 API URL",
            )
            await tester.integrate(
                f"~wiki-audit distrust {PAGE_URL}",
                HasI18N("core.message.url-audit.allowlist.remove.success", rule=API_URL),
                "distrust 应使用缓存解析 API URL 并移除允许列表规则",
            )
            await tester.integrate(
                f"~wiki-audit unblock {PAGE_URL}",
                HasI18N("core.message.url-audit.blocklist.remove.success", rule=API_URL),
                "unblock 应使用缓存解析 API URL 并移除阻止列表规则",
            )
            await tester.integrate(
                f"~wiki-audit query {PAGE_URL}",
                HasI18N("core.message.url-audit.allowlist.query.denied", url=API_URL),
                "query 应提示该 API URL 未被全局允许列表放行",
            )
            resolver.return_value = WikiStatus(available=False, value=False, message="not a MediaWiki")
            await tester.integrate(
                "~wiki-audit trust https://invalid.example.test/page",
                All(HasI18N("wiki.message.error.add"), Contains("not a MediaWiki")),
                "Wiki 地址解析失败时应提示无法添加",
            )
            resolver.side_effect = BlockedWikiError("https://blocked.example.test/wiki/Page")
            await tester.integrate(
                "~wiki-audit trust https://blocked.example.test/wiki/Page",
                HasI18N("wiki.message.invalid.blocked"),
                "目标在全局 URL 阻止列表中时，wiki-audit 应拒绝添加",
            )
            await tester.test(
                lambda: (
                    GlobalURLAllowlist.user_path.read_text(encoding="utf-8") == ""
                    and GlobalURLBlocklist.user_path.read_text(encoding="utf-8") == ""
                ),
                "Wiki 解析失败或被阻止时，全局允许列表与阻止列表文件应保持为空",
            )
        GlobalURLAllowlist.clear_cache()
        GlobalURLBlocklist.clear_cache()
    return tester
