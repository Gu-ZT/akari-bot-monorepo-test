from attrs import define

DEFAULT_PLATFORM = "TEST"
DEFAULT_TARGET_ID = "TEST|Console|0"
DEFAULT_SENDER_ID = "TEST|0"


@define(frozen=True)
class MockEnvironment:
    """集成测试会话的环境配置，未指定的字段保持集成测试的默认行为。"""

    # 场景前缀（例如 "QQ|Group"），为 None 时沿用 TEST 会话。
    platform: str | None = None
    # 为 True 时按场景实际的模块启用状态判定，默认预先启用全部模块。
    require_enable: bool = False
    superuser: bool = True
    admin: bool = True

    @property
    def target_from(self) -> str:
        return self.platform or DEFAULT_PLATFORM

    @property
    def client_name(self) -> str:
        return self.target_from.split("|", 1)[0]

    @property
    def target_id(self) -> str:
        return f"{self.target_from}|0" if self.platform else DEFAULT_TARGET_ID

    @property
    def sender_id(self) -> str:
        return f"{self.client_name}|0" if self.platform else DEFAULT_SENDER_ID

    @property
    def sender_from(self) -> str:
        return self.client_name

    @property
    def sender_name(self) -> str:
        return self.client_name


__all__ = ["MockEnvironment"]
