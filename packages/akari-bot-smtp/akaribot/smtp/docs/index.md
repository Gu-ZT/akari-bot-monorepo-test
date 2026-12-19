# SMTP 邮件

`akaribot.smtp` 提供邮件消息构建与 SMTP 发送工具，包括 `SmtpSettings`、`build_email_message()`、`send_message()` 与 `send_email()`。

该包作为 `akari-bot-core` 的可选依赖组（extra）`smtp` 分发。未安装该包时，核心运行时的邮件上报功能强制停用，`email_report_enabled()` 始终返回 `False`，上报会回退至配置的上报场景。

## 包依赖

<PackageDependencies package="akari-bot-smtp" />
