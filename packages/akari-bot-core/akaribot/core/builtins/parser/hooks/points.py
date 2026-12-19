"""Parser 与出站生命周期入口点。"""

from enum import StrEnum


class HookPoint(StrEnum):
    """Parser 与出站生命周期入口。"""

    # 会话信息刷新后、等待任务投递前，用于过滤消息或补充临时元数据。
    SESSION_READY = "session.ready"
    # 会话入口策略完成后、投递等待任务前，用于确定是否交由等待任务认领与处理。
    SESSION_BEFORE_WAIT = "session.before_wait"
    # 消息文本规范化后、前缀判断前，允许重写触发文本。
    MESSAGE_NORMALIZED = "parser.message.normalized"
    # 命令候选选定后、模块处理前，用于冷却、临时封禁和模块策略校验。
    COMMAND_PREPARE = "parser.command.prepare"
    # 模块权限处理后、模板解析前，用于服务条款（ToS）令牌桶计数。
    COMMAND_BEFORE_PARSE = "parser.command.before_parse"
    # 模板解析后、命令函数调用前，用于命令级权限与平台策略校验。
    COMMAND_BEFORE_EXECUTE = "parser.command.before_execute"
    # 命令候选通过前缀与别名解析后、通道认领前，用于执行模块匹配策略。
    COMMAND_ROUTE = "parser.command.route"
    # 命令未匹配任何模块或模板时触发，用于提供纠错建议。
    COMMAND_UNMATCHED = "parser.command.unmatched"
    # 消息完成基础规范化后、开始遍历正则候选前，用于执行正则匹配策略。
    REGEX_ROUTE = "parser.regex.route"
    # 每个正则模块候选匹配前，用于执行模块级匹配策略。
    REGEX_CANDIDATE = "parser.regex.candidate"
    # 命令或正则候选通过策略后、通道认领前，用于执行通道避让策略。
    CHANNEL_CLAIM = "parser.channel.claim"
    # 正则匹配并完成候选去重后，用于执行正则策略校验。
    REGEX_PREPARE = "parser.regex.prepare"
    # 正则场景冷却之后、获取执行锁之前，用于正则的服务条款计数。
    REGEX_BEFORE_EXECUTE = "parser.regex.before_execute"
    # 命令或正则实际调用结束后触发，用于统计观察。
    EXECUTION_FINISHED = "parser.execution.finished"
    # 命令或正则抛出可分类异常时触发，例如因服务条款拒绝当前请求。
    EXECUTION_ERROR = "parser.execution.error"
    # parser 主流程 finally 清理之后触发，用于消息级计数。
    FINISHED = "parser.finished"
    # 公共出站协调入口，位于安全检查之后、发送至平台之前，可改写消息链。
    OUTGOING_BEFORE_SEND = "outgoing.before_send"
    # 平台实际发送成功后触发观察。
    OUTGOING_SENT = "outgoing.sent"
    # 平台发送失败后触发观察。
    OUTGOING_FAILED = "outgoing.failed"


# 允许构建 SessionDraft 并在成功后提交的入口。
SESSION_DRAFT_POINTS: frozenset[HookPoint] = frozenset(
    {
        HookPoint.SESSION_READY,
        HookPoint.COMMAND_PREPARE,
        HookPoint.COMMAND_BEFORE_PARSE,
        HookPoint.COMMAND_UNMATCHED,
    }
)

# 分发时按此顺序校验，未知入口拒绝注册。
ALL_HOOK_POINTS: tuple[HookPoint, ...] = (
    HookPoint.SESSION_READY,
    HookPoint.SESSION_BEFORE_WAIT,
    HookPoint.MESSAGE_NORMALIZED,
    HookPoint.COMMAND_PREPARE,
    HookPoint.COMMAND_BEFORE_PARSE,
    HookPoint.COMMAND_BEFORE_EXECUTE,
    HookPoint.COMMAND_ROUTE,
    HookPoint.COMMAND_UNMATCHED,
    HookPoint.REGEX_ROUTE,
    HookPoint.REGEX_CANDIDATE,
    HookPoint.CHANNEL_CLAIM,
    HookPoint.REGEX_PREPARE,
    HookPoint.REGEX_BEFORE_EXECUTE,
    HookPoint.EXECUTION_FINISHED,
    HookPoint.EXECUTION_ERROR,
    HookPoint.FINISHED,
    HookPoint.OUTGOING_BEFORE_SEND,
    HookPoint.OUTGOING_SENT,
    HookPoint.OUTGOING_FAILED,
)


__all__ = ["HookPoint", "ALL_HOOK_POINTS", "SESSION_DRAFT_POINTS"]
