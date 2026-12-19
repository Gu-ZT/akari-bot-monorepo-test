from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from akaribot.core.builtins.session.internal import MessageSession
from akaribot.core.builtins.session.tasks import SessionTaskManager
from akaribot.core.logger import Logger
from akaribot.core.utils.container import ExpiringTempDict

# 游戏对局状态的过期时长（单位为秒）。
GAME_EXPIRED = 3600

_ps_dict = ExpiringTempDict(exp=GAME_EXPIRED)


class PlayState:
    """
    游戏事件构建器。

    :param game: 游戏事件名称。
    :param msg: 消息会话。
    """

    def __init__(self, game: str, msg: MessageSession):
        self.game = game
        self.msg = msg
        # 按照消息通道构建键，因为同一 Union 下通道编号不同的场景属于不同的现实场景。
        # 若合并存储，会导致一个场景开始游戏时使另一场景同时进入游戏状态。
        self.channel_key = self.msg.session_info.channel_key
        self.sender_union_id = self.msg.session_info.sender_union_id
        self._generation = None

    def _get_ps_dict(self) -> ExpiringTempDict:
        target_dict = _ps_dict[self.channel_key]
        return target_dict[self.game]

    def enable(self) -> None:
        """启动游戏对局。"""
        playstate_dict = self._get_ps_dict()
        self._generation = object()
        playstate_dict["_status"] = True
        playstate_dict["_generation"] = self._generation
        # 记录启动当前对局的命令会话，结束对局时据此取消仍在等待中的会话任务。
        playstate_dict["_session"] = self.msg
        playstate_dict.refresh()
        Logger.info(f"[{self.channel_key}]: Enabled {self.game} by {self.sender_union_id}.")

    def disable(self) -> None:
        """关闭游戏事件。"""
        if self.channel_key not in _ps_dict:
            return
        playstate_dict = _ps_dict[self.channel_key].get(self.game)
        if playstate_dict and playstate_dict.get("_status"):
            # 主流程可能仍停留在 wait_*，此时先取消等待对象，避免对局结束后旧的等待继续取走消息，
            # 或在同一通道内提前响应下一局注册的等待。
            session = playstate_dict.get("_session")
            if session is not None:
                SessionTaskManager.cancel_wait(session)
            playstate_dict["_status"] = False
            playstate_dict["_generation"] = None
            playstate_dict["_session"] = None
            Logger.info(f"[{self.channel_key}]: Disabled {self.game} by {self.sender_union_id}.")

    @contextmanager
    def running(self) -> Generator["PlayState", None, None]:
        """在当前调用执行期间维护游戏状态，并且仅清理当前调用启动的对局。"""
        self.enable()
        try:
            yield self
        finally:
            playstate_dict = self._get_ps_dict()
            if playstate_dict.get("_generation") is self._generation:
                self.disable()

    def update(self, **kwargs) -> None:
        """更新游戏事件中的指定字段值。"""
        playstate_dict = self._get_ps_dict()
        for k, v in kwargs.items():
            playstate_dict[k] = v
        Logger.debug(f"[{self.game}]: Updated {kwargs} at {self.channel_key}.")

    def check(self) -> bool:
        """检查游戏事件状态。"""
        playstate_dict = self._get_ps_dict()
        return playstate_dict.get("_status", False)

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取游戏事件中的指定字段值。

        :param key: 键名。
        :param default: 默认值。
        """
        playstate_dict = self._get_ps_dict()
        return playstate_dict.get(key, default)
