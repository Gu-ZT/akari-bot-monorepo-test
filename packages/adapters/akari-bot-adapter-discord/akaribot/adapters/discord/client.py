import asyncio

import aiohttp
import discord

from akaribot.adapters.discord.info import sender_prefix_list, target_prefix_list
from akaribot.core.api import Logger, proxy, ssl_verify
from akaribot.core.api.adapters import client_cleanup, client_init

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

_client_init_task: asyncio.Task[None] | None = None


class AkariDiscordBot(discord.Bot):
    async def login(self, token: str) -> None:
        # 关闭证书校验仅能通过连接器实现，而连接器必须在事件循环内创建，因此推迟到登录前。
        if not ssl_verify and self.http.connector is None:
            self.http.connector = aiohttp.TCPConnector(ssl=False)
        await super().login(token)

    async def close(self) -> None:
        global _client_init_task
        try:
            try:
                from akaribot.adapters.discord.context import DiscordContextManager
                from akaribot.adapters.discord.slash_context import DiscordSlashContextManager

                results = await asyncio.gather(
                    DiscordContextManager.shutdown(),
                    DiscordSlashContextManager.shutdown(),
                    return_exceptions=True,
                )
                for result in results:
                    if isinstance(result, BaseException):
                        Logger.error(f"Failed to clean Discord typing state: {result!r}")
            except asyncio.CancelledError:
                raise
            except Exception:
                Logger.exception("Failed to clean Discord adapter state: ")
            await client_cleanup()
        finally:
            _client_init_task = None
            await super().close()


# 所有消息相关操作均使用事件上下文、原始事件或主动 fetch，禁用 Pycord 默认的 1000 条消息缓存以节省内存。
discord_bot = AkariDiscordBot(intents=intents, proxy=proxy, max_messages=None)


async def ensure_client_initialized() -> None:
    """初始化 Discord 客户端，使并发到达的事件共享同一初始化任务。"""
    global _client_init_task

    task = _client_init_task
    if task is not None and task.done() and (task.cancelled() or task.exception() is not None):
        task = None

    if task is None:
        task = asyncio.create_task(
            client_init(target_prefix_list, sender_prefix_list),
            name="discord-client-init",
        )
        _client_init_task = task

    await asyncio.shield(task)
