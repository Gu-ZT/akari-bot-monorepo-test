使用该模块前，请先在实例目录的 `data/module/ai/` 中创建 `llm_api_list.yaml`。缺少该文件时，模块无法正常运行。

说明：

- 实例目录由环境变量 `AKARI_INSTANCE_DIR` 指定，未设置时使用进程当前工作目录。
- 需要启用图片生成与编辑功能时，在同一目录下创建 `image_api.yaml`。

最小可用配置通常仅需 2 步：

1. 在 `data/module/ai/llm_api_list.yaml` 中填写模型的 `api_key`、`api_url`、`model_name` 与 `endpoint`。
2. 按服务商定价填写顶层 `price_in`、`price_out`、`price_cache_read` 与 `price_cache_write`（单位为花瓣 / 1M Token）。需要按次、阶梯或时段计费时，请使用 `billing` 结构。

---

## `llm_api_list.yaml` 文件结构

该 YAML 文件包含 `llm_api_list` 列表，每个元素表示一项大语言模型 API 配置。

### 基础配置示例

对于仅按 Token 数量计费的模型，价格字段直接填写在模型配置项顶层。

以下为基础配置示例：

```yaml
llm_api_list:
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: llm-v1
    name: example-llm
    endpoint: openai
    price_in: 50
    price_out: 50
    price_cache_read: 20
    price_cache_write: 40
    superuser: false
```

### 计费配置示例

对于采用按次计费、混合计费、阶梯计费或峰谷计费的模型，价格字段填写在 `billing` 中。

以下为计费配置示例：

```yaml
llm_api_list:
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: new-model
    name: example-llm
    endpoint: openai
    superuser: false

    billing:
      type: token
      price_in: 50
      price_out: 50
      price_cache_read: 20
      price_cache_write: 40
      # 可选
      call_price: 10
      # 可选
      tiers:
        - context_threshold: 131072
          price_in: 100
          price_out: 100
          price_cache_read: 50
          price_cache_write: 80
      # 可选
      time_rules:
        - time_range: "00:00-08:30"
          week: [1, 2, 3, 4, 5, 6, 7]
          price_in: 20
          price_out: 20
          price_cache_read: 10
          price_cache_write: 20
```

---

## 参数说明

### 基础参数

- `api_key`：大语言模型接口的 API 密钥。
- `api_url`：大语言模型 API 的 URL。
- `model_name`：大语言模型的名称。
- `endpoint`：大语言模型 API 的类型，支持以下取值：

  - `openai`（默认）：OpenAI Chat Completions API。
  - `openai-response`：OpenAI Responses API。
  - `anthropic`：Anthropic Messages API。
  - `gemini`：Gemini GenerateContent API。
  - `gemini-interaction`：Gemini Interactions API。

### 可选参数

- `name`：向用户展示的名称。

  - 若为空，默认与 `model_name` 相同。
  - 多个配置项的 `name` 重复时，模块不加载这些配置项。

- `superuser`：是否仅限超级用户使用。

  - `true`：仅限超级用户使用。
  - `false` 或 `null`：所有用户均可使用。

### 生成参数

以下参数用于覆盖模块配置中的对应默认值，未设置时沿用模块配置：

- `temperature`：模型的采样温度参数。
- `top_p`：模型的核采样概率阈值。
- `top_logprobs`：模型返回对数概率的候选 Token 数量，取值范围为 0 到 20。
- `reasoning_effort`：模型的思考强度。取值为 `none` 时不启用思维链。

将 `temperature`、`top_p` 或 `top_logprobs` 明确设为 `null` 时，请求中会省略对应字段，适用于不支持相应参数的模型。

以下为生成参数配置示例：

```yaml
llm_api_list:
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: llm-v1
    name: example-llm
    temperature: 0.3
    top_p: 0.9
    top_logprobs: 5
    reasoning_effort: high
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: llm-v2
    name: example-llm-no-sampling
    temperature: null
    top_p: null
    top_logprobs: null
```

---

## 计费配置

`billing` 用于指定模型的计费方式。

示例：

```yaml
billing:
  type: token
```

`type` 支持以下 3 种取值：

| 类型         | 说明              |
| ---------- | --------------- |
| `token`    | 按 Token 数量计费    |
| `per_call` | 按 API 调用次数计费    |
| `hybrid`   | Token 计费 + 按次计费 |

### `token`

`token` 为默认的 Token 计费模式。

示例：

```yaml
billing:
  type: token
  price_in: 50
  price_cache_read: 20
  price_cache_write: 40
  price_out: 50
```

该模式按照输入 Token、缓存命中 Token、缓存写入 Token 与输出 Token 分别计算费用。

### `per_call`

`per_call` 按 API 调用次数收取固定费用。

示例：

```yaml
billing:
  type: per_call
  call_price: 10
```

每次调用扣除 `call_price` 个花瓣。

### `hybrid`

`hybrid` 同时启用按次计费与 Token 计费。

示例：

```yaml
billing:
  type: hybrid
  call_price: 10
  price_in: 50
  price_out: 50
  price_cache_read: 20
  price_cache_write: 40
```

每次 API 调用的最终费用由固定调用费用与 Token 使用费用共同组成。

---

## Token 价格参数

以下参数的单位均为 **花瓣 / 1M Token**：

- `price_in`：每 1M 输入 Token 所需的花瓣数量。
- `price_cache_read`：每 1M 输入缓存命中 Token 所需的花瓣数量。
- `price_cache_write`：每 1M 输入缓存写入 Token 所需的花瓣数量。
- `price_out`：每 1M 输出 Token 所需的花瓣数量。

计费仅读取 `price_cache_read` 与 `price_cache_write`。缓存写入价格仅在模型 API 返回缓存写入 Token 数量时生效。

若未设置，默认值为 `0`。

---

## 按次计费参数

### `call_price`

`call_price` 表示每次 API 调用固定扣除的花瓣数量。

示例：

```yaml
billing:
  type: per_call
  call_price: 10
```

在 `hybrid` 模式下，`call_price` 与 Token 费用同时计算。

示例：

```yaml
billing:
  type: hybrid
  call_price: 10
  price_in: 50
  price_out: 50
  price_cache_read: 20
  price_cache_write: 40
```

---

## 阶梯计费

`tiers` 按上下文长度设置不同的 Token 单价。

示例：

```yaml
tiers:
  - context_threshold: 131072
    price_in: 100
    price_out: 100
    price_cache_read: 40
    price_cache_write: 80
```

### `context_threshold`

`context_threshold` 表示上下文长度阈值，单位为 Token。

例如：

```yaml
context_threshold: 131072
```

上述配置表示上下文超过 128K Token 后适用该阶梯价格。

阶梯规则中的 `price_in`、`price_cache_read`、`price_cache_write` 与 `price_out` 分别覆盖该阶梯对应的输入、缓存命中、缓存写入和输出 Token 单价。

若某项价格未设置，则使用基础价格。

---

## 峰谷与时段计费

`time_rules` 按实例时区的时间与星期设置不同的 Token 单价。

示例：

```yaml
time_rules:
  - time_range: "00:00-08:30"
    week: [1, 2, 3, 4, 5, 6, 7]
    price_in: 25
    price_out: 25
    price_cache_read: 10
    price_cache_write: 20
```

### `time_range`

`time_range` 表示适用的时间范围，按实例时区计算。

例如：

```yaml
time_range: "00:00-08:30"
```

上述配置表示在实例时区 00:00 至 08:30 期间使用该价格。

### `week`

`week` 用于指定适用的星期。

示例：

```yaml
week: [1, 2, 3, 4, 5, 6, 7]
```

说明：

- `1`：星期一
- `2`：星期二
- `3`：星期三
- `4`：星期四
- `5`：星期五
- `6`：星期六
- `7`：星期日

---

## 阶梯计费与峰谷计费的冲突规则

`tiers` 与 `time_rules` **不能同时生效**。

若同一模型同时配置了 `tiers` 与 `time_rules`，二者均会失效，计费回退至基础价格。

因此，请勿在同一模型中同时配置 `tiers` 与 `time_rules`。

---

## 顶层价格字段

价格字段也可直接配置在模型配置项的顶层。

可配置的顶层价格字段示例如下：

```yaml
price_in: 50
price_cache_read: 20
price_cache_write: 40
price_out: 50
```

完整配置示例如下：

```yaml
llm_api_list:
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: llm-v1
    name: example-llm
    price_in: 50
    price_out: 50
    price_cache_read: 20
    price_cache_write: 40
```

该方式等价于以下基础 Token 计费配置：

```yaml
billing:
  type: token
  price_in: 50
  price_out: 50
  price_cache_read: 20
  price_cache_write: 40
```

`billing` 结构支持全部计费方式与计费规则。

---

## `price` 参数的计算

`price` 参数按服务商实际定价换算，比例为 **1 花瓣 = ¥0.01**。

例如 `deepseek-v4-pro` 模型的价格如下：

- **输入**：¥9 / 1M Token
- **缓存输入**：¥0.3 / 1M Token
- **输出**：¥27 / 1M Token

计算方法：

- **输入成本**：¥9 / 1M Token = 900 花瓣 / 1M Token
- **缓存成本**：¥0.3 / 1M Token = 30 花瓣 / 1M Token
- **输出成本**：¥27 / 1M Token = 2700 花瓣 / 1M Token

对应的配置示例如下：

```yaml
billing:
  type: token
  price_in: 900
  price_out: 2700
  price_cache_read: 30
```

请按实际用量与服务商定价设置 `price`，以控制成本。

---

## 图片生成与编辑

`image_api.yaml` 同样保存在实例目录的 `data/module/ai/` 中。该文件存在且 `model_name` 非空时，模块会向模型注册 `generate_image` 与 `edit_image` 工具。

配置示例：

```yaml
image_api:
  model_name: gpt-image-1
  base_url: https://api.openai.com/v1
  api_key: sk-xxxxxxxx
  costs:
    low: 4
    medium: 8
    high: 16
    auto: 8
    default: 8
```

说明：

- `base_url`、`api_key` 为空时沿用当前对话模型的地址与密钥。
- `costs` 以花瓣为单位表示单次调用费用，可填写固定数值或按参数查找的对照表。查找顺序为 `尺寸:品质` → 品质 → 尺寸 → `default` → `auto` → 第一个数值。
- 修改配置后需要重启机器人或重新加载 `ai` 模块才能生效。

---

Before using this module, create `llm_api_list.yaml` in `data/module/ai/` under the instance directory. Without this file, the module cannot run properly.

- The instance directory is specified by the `AKARI_INSTANCE_DIR` environment variable and defaults to the current working directory of the process.
- To enable image generation and editing, create `image_api.yaml` in the same directory.

A minimal working configuration typically takes two steps:

1. Fill in `api_key`, `api_url`, `model_name`, and `endpoint` for the model in `data/module/ai/llm_api_list.yaml`.
2. Set the top-level `price_in`, `price_out`, `price_cache_read`, and `price_cache_write` fields (in petals per 1M tokens) based on the provider's pricing. For per-call, tiered, or time-based pricing, use the `billing` structure instead.

---

## `llm_api_list.yaml` File Structure

The YAML file contains an `llm_api_list` list, where each element represents an LLM API configuration.

### Basic Configuration Example

For models billed solely by token count, price fields are placed directly at the top level of the model entry.

```yaml
llm_api_list:
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: llm-v1
    name: example-llm
    endpoint: openai
    price_in: 50
    price_out: 50
    price_cache_read: 20
    price_cache_write: 40
    superuser: false
```

### Billing Configuration Example

For models using per-call, hybrid, tiered, or time-based billing, price fields are configured inside `billing`.

```yaml
llm_api_list:
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: new-model
    name: example-llm
    endpoint: openai
    superuser: false

    billing:
      type: token
      price_in: 50
      price_out: 50
      price_cache_read: 20
      price_cache_write: 40
      # Optional
      call_price: 10
      # Optional
      tiers:
        - context_threshold: 131072
          price_in: 100
          price_out: 100
          price_cache_read: 50
          price_cache_write: 80
      # Optional
      time_rules:
        - time_range: "00:00-08:30"
          week: [1, 2, 3, 4, 5, 6, 7]
          price_in: 20
          price_out: 20
          price_cache_read: 10
          price_cache_write: 20
```

---

## Parameter Description

### Basic Parameters

* `api_key`: The API Key for the LLM API.
* `api_url`: The URL of the LLM API.
* `model_name`: The name of the LLM.
* `endpoint`: The type of the LLM API. Supported values:

  * `openai` (default): OpenAI Chat Completions API.
  * `openai-response`: OpenAI Responses API.
  * `anthropic`: Anthropic Messages API.
  * `gemini`: Gemini GenerateContent API.
  * `gemini-interaction`: Gemini Interactions API.

### Optional Parameters

* `name`: The display name shown to users.

  * If omitted, it defaults to `model_name`.
  * If multiple configurations have the same `name`, none of them will be loaded.

* `superuser`: Whether only superusers can use this configuration.

  * `true`: Restricted to superusers only.
  * `false` or `null`: No special permission required.

### Generation Parameters

The following parameters override the module configuration defaults. When omitted, the module configuration is used:

* `temperature`: The temperature sampling of the model.
* `top_p`: The nucleus sampling of the model.
* `top_logprobs`: The number of most likely tokens to return log probabilities for, ranging from 0 to 20.
* `reasoning_effort`: The reasoning effort of the model. If set to `none`, the chain of thought is disabled.

`temperature`, `top_p`, and `top_logprobs` can be set to `null` to omit the parameter from the request, for models that do not support it.

```yaml
llm_api_list:
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: llm-v1
    name: example-llm
    temperature: 0.3
    top_p: 0.9
    top_logprobs: 5
    reasoning_effort: high
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: llm-v2
    name: example-llm-no-sampling
    temperature: null
    top_p: null
    top_logprobs: null
```

---

## Billing Configuration

`billing` specifies the billing method for the model:

```yaml
billing:
  type: token
```

The `type` parameter supports the following three values:

| Type       | Description                                        |
| ---------- | -------------------------------------------------- |
| `token`    | Billing based on token usage                       |
| `per_call` | Billing based on the number of API calls           |
| `hybrid`   | Token-based billing combined with per-call billing |

### `token`

`token` is the default token-based billing mode.

```yaml
billing:
  type: token
  price_in: 50
  price_out: 50
  price_cache_read: 20
  price_cache_write: 40
```

This mode calculates the cost based on input tokens, cached input read tokens, cached input write tokens, and output tokens.

### `per_call`

`per_call` charges a fixed amount for each API call.

```yaml
billing:
  type: per_call
  call_price: 10
```

Each API call costs `call_price` petals.

### `hybrid`

`hybrid` enables both per-call billing and token-based billing.

```yaml
billing:
  type: hybrid
  call_price: 10
  price_in: 50
  price_out: 50
  price_cache_read: 20
  price_cache_write: 40
```

The final cost of each API call consists of the fixed per-call fee and the token usage cost.

---

## Token Pricing Parameters

The following parameters are measured in **petals per 1M tokens**:

* `price_in`: Number of petals required per 1M input tokens.
* `price_cache_read`: Number of petals required per 1M cached input tokens.
* `price_cache_write`: Number of petals required per 1M input tokens written to cache.
* `price_out`: Number of petals required per 1M output tokens.

Only `price_cache_read` and `price_cache_write` are read for billing. Cache write pricing is applied when the model API reports cache creation token usage.

If omitted, the default value is `0`.

---

## Per-Call Pricing

### `call_price`

`call_price` specifies the fixed number of petals charged for each API call.

```yaml
billing:
  type: per_call
  call_price: 10
```

In `hybrid` mode, `call_price` is charged in addition to the token usage cost:

```yaml
billing:
  type: hybrid
  call_price: 10
  price_in: 50
  price_out: 50
  price_cache_read: 20
  price_cache_write: 40
```

---

## Tiered Pricing

The `tiers` parameter can be used to define different token prices based on context length.

```yaml
tiers:
  - context_threshold: 131072
    price_in: 100
    price_out: 100
    price_cache_read: 40
    price_cache_write: 80
```

### `context_threshold`

`context_threshold` specifies the context length threshold, measured in tokens.

For example:

```yaml
context_threshold: 131072
```

This means that the specified tiered pricing is activated when the context length exceeds 128K tokens.

The following parameters inside a tier:

* `price_in`
* `price_cache_read`
* `price_cache_write`
* `price_out`

override the corresponding input, cached input read, cached input write, and output token prices for that tier.

If a price is omitted, the corresponding base price is used.

---

## Time-Based Pricing

The `time_rules` parameter can be used to define different token prices based on instance timezone time and weekdays.

```yaml
time_rules:
  - time_range: "00:00-08:30"
    week: [1, 2, 3, 4, 5, 6, 7]
    price_in: 25
    price_out: 25
    price_cache_read: 10
    price_cache_write: 20
```

### `time_range`

`time_range` specifies the applicable time range in the instance timezone.

For example:

```yaml
time_range: "00:00-08:30"
```

This means that the specified prices apply from 00:00 to 08:30 in the instance timezone.

### `week`

`week` specifies the applicable days of the week.

```yaml
week: [1, 2, 3, 4, 5, 6, 7]
```

Where:

* `1`: Monday
* `2`: Tuesday
* `3`: Wednesday
* `4`: Thursday
* `5`: Friday
* `6`: Saturday
* `7`: Sunday

---

## Conflict Between Tiered and Time-Based Pricing

`tiers` and `time_rules` **cannot be active at the same time**. If both `tiers` and `time_rules` are configured for the same model, **neither `tiers` nor `time_rules` will take effect**. No priority is applied between them, and their prices will not be combined.

Therefore, if you want to use tiered pricing, do not configure `time_rules` at the same time. Likewise, if you want to use time-based pricing, do not configure `tiers`.

---

## Top-Level Price Fields

Price fields can also be placed directly at the top level of a model entry:

```yaml
price_in: 50
price_cache_read: 20
price_cache_write: 40
price_out: 50
```

For example:

```yaml
llm_api_list:
  - api_key: sk-1145141919810
    api_url: https://api.examplellm.com/v1
    model_name: llm-v1
    name: example-llm
    price_in: 50
    price_out: 50
    price_cache_read: 20
    price_cache_write: 40
```

This is equivalent to the basic token-based billing configuration:

```yaml
billing:
  type: token
  price_in: 50
  price_out: 50
  price_cache_read: 20
  price_cache_write: 40
```

`billing` supports all billing methods and pricing rules.

---

## How to Calculate `price` Related Parameters

It is recommended to calculate the `price` values according to the service provider's actual pricing. A common conversion is:

**1 petal = ¥0.01**

For example, suppose the pricing of `deepseek-v4-pro` is:

* **Input: ¥9 / 1M tokens**
* **Cached Input: ¥0.3 / 1M tokens**
* **Output: ¥27 / 1M tokens**

Calculation:

* **Input cost:** ¥9 / 1M tokens = 900 petals / 1M tokens
* **Cached input cost:** ¥0.3 / 1M tokens = 30 petals / 1M tokens
* **Output cost:** ¥27 / 1M tokens = 2700 petals / 1M tokens

Therefore:

```yaml
billing:
  type: token
  price_in: 900
  price_out: 2700
  price_cache_read: 30
```

Please set the `price` values reasonably according to your own requirements and the service provider's pricing to control costs.

---

## Image Generation and Editing

`image_api.yaml` lives in `data/module/ai/` under the instance directory, like `llm_api_list.yaml`. When it exists and `model_name` is non-empty, the model receives the `generate_image` and `edit_image` tools.

```yaml
image_api:
  model_name: gpt-image-1
  base_url: https://api.openai.com/v1
  api_key: sk-xxxxxxxx
  costs:
    low: 4
    medium: 8
    high: 16
    auto: 8
    default: 8
```

* If `base_url` or `api_key` is empty, the current chat model's URL or key is used.
* `costs` specifies the per-call fee in petals, using either a fixed number or a lookup table keyed by parameters. Lookup order: `size:quality`, `quality`, `size`, `default`, `auto`, then the first numeric value.
* Restart the bot or reload the `ai` module after changing the file.
