---
order: 32
submenu: 钩子
---

# parser_errors

此模块用于统一处理命令与正则表达式抛出的异常，当前区分 <DocMetric name="core.parser_errors" /> 类反馈路径：

<FactList source="core.parser_errors" />

错误详情按平台能力渲染。平台支持 Markdown 时使用 Markdown 代码块，其他平台以纯文本输出。启用表情且平台支持图片时，还会附带随机表情。

错误报告通过 `send_report()` 发送至 `report_targets`。若已启用 SMTP 报告，也会同步发送邮件通知。

此模块还提供带名称的 Hook `format_error_detail`，RPC 错误报告也复用同一套格式化逻辑。
