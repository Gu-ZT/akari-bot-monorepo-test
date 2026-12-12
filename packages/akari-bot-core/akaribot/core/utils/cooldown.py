import time

from akaribot.core.builtins.session.internal import MessageSession
from akaribot.core.utils.container import ExpiringTempDict

_cd_dict = ExpiringTempDict()


class CoolDown:
    """
    冷却事件构建器。
    :param key: 冷却事件名称
    :param msg: 消息会话
    :param delay: 冷却时间（秒）
    :param whole_target: 是否应用至整个场景（默认为 False）
    """

    def __init__(self, key: str, msg: MessageSession, delay: float, whole_target: bool = False):
        self.key = key
        self.msg = msg
        self.delay = delay
        self.whole_target = whole_target
        # 场景维度按消息通道划分，因为仅共享 union 而通道编号不同的场景属于不同的现实场景，
        # 不应共用一份冷却。用户维度仅按 union，同一用户更换平台账号仍受同一份冷却约束。
        self.channel_key = self.msg.session_info.channel_key
        self.sender_union_id = self.msg.session_info.sender_union_id

    def _get_cd_dict(self) -> ExpiringTempDict:
        # 获取或创建冷却事件字典。
        # 对于单个用户，返回 sender_union_id -> key 的结构。
        # 对于 whole_target，返回 channel_key -> key 的结构。
        target_dict = _cd_dict[self.channel_key]

        # 上述容器嵌套在 _cd_dict 之下，清理操作通过根容器递归执行，不必各自记录为根项。
        if self.whole_target:
            if self.key not in target_dict:
                target_dict[self.key] = ExpiringTempDict(exp=self.delay, root=False)
            return target_dict[self.key]

        sender_dict = target_dict[self.sender_union_id]
        if self.key not in sender_dict:
            sender_dict[self.key] = ExpiringTempDict(exp=self.delay, root=False)
        return sender_dict[self.key]

    def _find_cd_dict(self) -> ExpiringTempDict | None:
        # 与 :meth:`_get_cd_dict` 不同，此处不创建缺失层级，以区分“从未使用”与“冷却已结束”。
        # 代理方法在过期后会先清理再刷新时间戳（等同延长冷却），因此直接读取底层字典。
        target_dict = _cd_dict.data.get(self.channel_key)
        if not isinstance(target_dict, ExpiringTempDict):
            return None

        if self.whole_target:
            cd_instance = target_dict.data.get(self.key)
        else:
            sender_dict = target_dict.data.get(self.sender_union_id)
            if not isinstance(sender_dict, ExpiringTempDict):
                return None
            cd_instance = sender_dict.data.get(self.key)

        if not isinstance(cd_instance, ExpiringTempDict) or cd_instance.is_expired():
            return None
        return cd_instance

    def check(self) -> float:
        """
        检查冷却事件剩余时间。
        :return: 剩余冷却时间（秒），返回 0 表示已可用。
        """
        cd_instance = self._find_cd_dict()
        if cd_instance is None:
            return 0
        # 记录仅在 reset() 时创建，其 exp 即冷却时长、ts 即上次重置时刻。
        remaining = cd_instance.exp - (time.time() - cd_instance.ts)
        return remaining if remaining > 0 else 0

    def reset(self):
        """重置冷却事件。"""
        cd_instance = self._get_cd_dict()
        cd_instance.refresh()
