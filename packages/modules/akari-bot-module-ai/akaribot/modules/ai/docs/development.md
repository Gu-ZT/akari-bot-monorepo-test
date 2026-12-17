---
title: 安装与开发
---

# ai：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-ai
```

安装后，管理员需要在会话中执行 `module enable ai` 启用模块。

## 配置项

<ModuleConfig table="module_ai" secret />

<ModuleConfigFields table="module_ai" />

`ai_default_llm` 的取值必须出现在模型清单中。

<ModuleConfigFields table="module_ai_secret" />

未填写 `e2b_api_key` 时，模块不注册代码执行工具。

模型配置与提示词文件放在实例数据目录 `data/module/ai/` 下：

| 文件 | 内容 |
| --- | --- |
| `llm_api_list.yaml` | `llm_api_list` 列表，每项包含 `name`、`model_name`、`api_url`、`api_key`，可选 `endpoint`（`openai`、`openai-response`、`anthropic`、`gemini`、`gemini-interaction`）、`superuser`、`price_in`、`price_out`、`price_cache_read`、`price_cache_write`、`billing` 与采样参数 |
| `image_api.yaml` | `image_api` 段包含 `model_name`、`base_url`、`api_key` 与 `costs`，缺少 `model_name` 时模块不注册图片工具 |
| `instructions.txt`、`persona.txt` | 覆盖包内默认的系统提示与人格提示 |

## 权限与平台能力

命令对运行平台无特殊限制。对话采用逐条等待回复还是连续发送，取决于当前会话是否支持引用回复。

- 网页抓取工具依赖 WebRender（`webrender.enable`），网页搜索工具使用 ddgs。
- 花瓣计费仅在 core 启用花瓣系统时生效。用户花瓣余额不足时，模块会在发起模型调用前终止命令。
- 会话级默认模型（`ai_default_llm`）、人格开关（`ai_enable_persona`）与自定义提示词（`ai_custom_instructions`）保存在 Union 数据中。

## 数据表

<ModuleData />

会话设置保存在 core 的 Union 数据中。对话上下文是进程内缓存，服务重启即失效。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-ai" />

外部服务包括 YAML 清单指定的模型接口、E2B 代码沙箱、ddgs 搜索与 WebRender。

模块对外提供带名称的 Hook `ai.ask`，供其他模块发起对话调用，该 Hook 无超时限制。

输入参数：

- `prompt`：提问内容。
- `instructions`：系统提示词。
- `llm`：模型名称。
- `use_tools`：是否启用工具。

返回字段：

- `status`：执行状态。
- `text`：纯文本回复。
- `chain`：消息链。
- `petal`：扣除的花瓣数量。
- `llm`：实际调用的模型名称。
