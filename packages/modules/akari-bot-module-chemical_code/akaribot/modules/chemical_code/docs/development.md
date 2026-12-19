---
title: 安装与开发
---

# chemical-code：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-chemical_code
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable chemical-code" /> 启用此模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的所有命令均为公开权限。对局运行需要平台支持发送图片消息，并支持在会话中等待后续回复。

随机出题时，PubChem 化合物编号（CID）的取值范围为 1 至 200000000。出题时，此模块向 PubChem 请求对应化合物的分子结构表达式（SMILES）属性，获取失败时最多尝试 3 次。

此模块使用 `rdkit` 与内置元素配色表绘制化合物结构图，将生成的图片写入临时缓存目录后，再以图片消息形式发送。对局状态按会话隔离，保存在键为 `chemical_code` 的 `PlayState` 中。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-chemical_code" />

第三方依赖说明：

- `rdkit`：用于解析与绘制分子结构，在首次出题时按需导入。
- `Pillow`：用于将绘制结果保存为图片文件，在首次出题时按需导入。
- `tenacity`：用于处理 PubChem 接口的请求重试。

出题数据来自外部服务 PubChem PUG REST 接口（`pubchem.ncbi.nlm.nih.gov/rest/pug`）。
