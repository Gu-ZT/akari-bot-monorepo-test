---
title: 安装与开发
---

# ai：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

使用以下命令安装此模块：

```bash
akaribot module add akari-bot-module-ai
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable ai" /> 启用模块。

## 配置项

<ModuleConfig table="module_ai" secret />

配置表 `module_ai` 字段说明如下：

<ModuleConfigFields table="module_ai" />

`ai_default_llm` 的取值必须出现在模型清单中。

密钥表 `module_ai_secret` 字段说明如下：

<ModuleConfigFields table="module_ai_secret" />

仅在填写 `e2b_api_key` 后，模块才会注册代码执行工具。

模型配置与提示词文件保存在实例数据目录 `data/module/ai/` 中。各文件用途如下：

| 文件 | 内容 |
| --- | --- |
| `llm_api_list.yaml` | `llm_api_list` 列表，每项必填 `api_key`、`api_url` 与 `model_name`，可选 `name`、`endpoint`（`openai`、`openai-response`、`anthropic`、`gemini`、`gemini-interaction`）、`superuser`、`price_in`、`price_out`、`price_cache_read`、`price_cache_write`、`billing` 与生成参数 |
| `image_api.yaml` | `image_api` 配置项包含 `model_name`、`base_url`、`api_key` 与 `costs`，仅在 `model_name` 非空时注册图片生成与编辑工具 |
| `instructions.txt`、`persona.txt` | 覆盖包内默认的系统提示词与人格提示词 |

## 权限与平台能力

命令对运行平台无特殊限制。当前会话支持引用回复时，机器人会在回复后等待引用消息以延续对话。不支持引用回复时，机器人单次回复后即结束，用户需要通过 `--ctx` 参数续接上下文。

其他运行依赖与状态存储说明：

- 网页抓取工具优先使用内置 HTTP 请求，失败或无正文时回退至 WebRender（`webrender.enable`）。网页与图片搜索工具使用 ddgs。
- 花瓣计费仅在 core 启用花瓣系统时生效。用户花瓣余额不足时，模块会在发起模型调用前终止命令。
- 会话级默认模型（`ai_default_llm`）、人格化开关（`ai_enable_persona`）与自定义提示词（`ai_custom_instructions`）保存在 Union 数据中。

## 数据表

<ModuleData />

会话设置保存在 core 的 Union 数据中。对话上下文保存在进程内缓存中，服务重启后即失效。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-ai" />

除 Python 依赖外，模块还会调用 YAML 清单中指定的模型接口、E2B 代码沙箱、ddgs 搜索与 WebRender。

模块对外提供带名称的 Hook `ai.ask`，供其他模块发起对话调用，该 Hook 无超时限制。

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
