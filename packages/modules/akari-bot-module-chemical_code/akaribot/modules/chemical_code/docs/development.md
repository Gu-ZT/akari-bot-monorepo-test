---
title: 安装与开发
---

# chemical-code：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-chemical_code
```

安装后，管理员需要在会话中执行 `module enable chemical-code` 以启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

题目抽取区间为 1 至 200000000。每次出题时，此模块从区间内随机选取一个化合物编号（CID），再向 PubChem 请求该化合物的分子结构表达式（SMILES）属性。

结构图由 rdkit 绘制，颜色配置随代码一同分发。图片写入临时缓存目录后，以图片消息形式发送。对局状态保存在 `PlayState`（键为 `chemical_code`）中，按会话隔离。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-chemical_code" />

`rdkit` 用于分子结构解析与绘制，`tenacity` 用于请求重试。`rdkit` 与 `Pillow` 在首次出题时按需导入。外部服务为 PubChem PUG REST（`pubchem.ncbi.nlm.nih.gov/rest/pug`）。
