---
title: 安装与开发
---

# ai：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

通过 CLI 安装模块：

```bash
akaribot module add akari-bot-module-ai
```

之后由管理员在目标会话中执行 <CommandInline command="module enable ai" /> 即可启用。

## 配置项

<ModuleConfig table="module_ai" secret />

公开配置表 `module_ai` 包含以下字段：

<ModuleConfigFields table="module_ai" />

`ai_default_llm` 的值必须存在于模型清单中。

密钥表 `module_ai_secret` 的字段说明：

<ModuleConfigFields table="module_ai_secret" />

代码执行工具仅在填写 `e2b_api_key` 后注册。

模型清单与提示词文件存放在实例数据目录 `data/module/ai/` 下：

| 文件 | 内容 |
| --- | --- |
| `llm_api_list.yaml` | `llm_api_list` 列表，每项必填 `api_key`、`api_url` 与 `model_name`，可选 `name`、`endpoint`（`openai`、`openai-response`、`anthropic`、`gemini`、`gemini-interaction`）、`superuser`、`price_in`、`price_out`、`price_cache_read`、`price_cache_write`、`billing` 与生成参数 |
| `image_api.yaml` | `image_api` 配置项包含 `model_name`、`base_url`、`api_key` 与 `costs`，仅在 `model_name` 非空时注册图片生成与编辑工具 |
| `instructions.txt`、`persona.txt` | 覆盖包内默认的系统提示词与人格提示词 |

## 权限与平台能力

各平台均可使用模块命令。会话支持引用回复时，机器人会等待用户引用上条回复以延续对话。不支持时则单次回复结束，需靠 `--ctx` 参数手动续接上下文。

运行依赖与状态存储规则：

- 网页抓取工具优先走内置 HTTP 请求，失败或未取到正文时回退至 WebRender（`webrender.enable`）。网页与图片搜索工具依赖 ddgs。
- 花瓣计费仅在 core 启用花瓣系统时生效。余额不足时，模块在调用模型前终止命令。
- 会话级默认模型（`ai_default_llm`）、人格化开关（`ai_enable_persona`）与自定义提示词（`ai_custom_instructions`）写入 Union 数据。

## 数据表

<ModuleData />

会话设置保存在 core 的 Union 数据中，对话上下文仅缓存在进程内存里，重启服务后失效。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-ai" />

除 Python 依赖外，模块还依赖 YAML 清单中的模型接口、E2B 代码沙箱、ddgs 搜索和 WebRender。

对外暴露带名称的 Hook `ai.ask`，供其他模块调用对话能力，无超时限制。

输入参数：

- `prompt`：提问内容。
- `instructions`：追加的系统提示词。
- `llm`：模型名称。
- `use_tools`：是否启用工具。

返回字段：

- `status`：执行状态。
- `text`：纯文本回复。
- `chain`：消息链。
- `petal`：扣除的花瓣数量。
- `llm`：实际调用的模型名称。
