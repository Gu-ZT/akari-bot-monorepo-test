<div align="center">
<img width="512" src="./packages/akari-bot-assets-brand/akaribot/assets/brand/character_marked.png" alt="character">

# 小可 · AkariBot

_多功能、跨平台、可自由扩展的异步聊天机器人助手_

<img width="256" src="./packages/akari-bot-assets-brand/akaribot/assets/brand/akaribot_logo.png" alt="logo">

[![GitHub issues](https://img.shields.io/github/issues/Teahouse-Studios/akari-bot)](https://github.com/Teahouse-Studios/akari-bot/issues)
[![GitHub pull requests](https://img.shields.io/github/issues-pr/Teahouse-Studios/akari-bot)](https://github.com/Teahouse-Studios/akari-bot/pulls)
[![GitHub releases](https://img.shields.io/github/v/release/Teahouse-Studios/akari-bot
)](https://github.com/Teahouse-Studios/akari-bot/releases)
[![Weblate translation](https://hosted.weblate.org/widget/akaribot/svg-badge.svg)](https://hosted.weblate.org/engage/akaribot/)
![GitHub Repo stars](https://img.shields.io/github/stars/Teahouse-Studios/akari-bot?style=social)
<br>
[![Python](https://img.shields.io/badge/Python-3.12+-blue)](https://www.python.org/downloads/release/python-3120/)
[![OneBot 11](https://img.shields.io/badge/OneBot-11-black)](https://github.com/botuniverse/onebot-11)
[![Milky v1.1](https://img.shields.io/badge/Milky-v1.1-white)](https://github.com/SaltifyDev/milky)
[![License](https://img.shields.io/github/license/Teahouse-Studios/akari-bot)](https://github.com/Teahouse-Studios/akari-bot/blob/master/LICENSE)
</div>

## 运行

机器人支持 QQ（官方机器人与第三方协议）、Discord、Telegram、KOOK（开黑啦）、Matrix、Web 与 Satori（Beta）。

### 公共实例

茶馆工作室和问谛居共同提供小可的公共实例。

#### QQ

<!--##### 官方机器人-->
<div align="left">
  <img width="200" src="./assets/qqbot_qr_guild.png" alt="guild qr">
  <img width="200" src="./assets/qqbot_qr_group.png" alt="group qr">
</div>
<!--
##### 第三方协议
由于腾讯风控问题，请[在此提交](https://github.com/Teahouse-Studios/akari-bot/issues/new?assignees=OasisAkari&labels=New&template=add_new_group.yaml&title=%5BNEW%5D%3A+)入群申请。
-->

QQ 公共实例反馈群：[738829671](https://qm.qq.com/q/Rmuo5ORYgq)

#### Discord

邀请链接：<https://discord.com/oauth2/authorize?client_id=879379218209861712&scope=bot&permissions=71605695277126>

#### Telegram

邀请链接：<https://t.me/oasisakaribot>

#### KOOK（开黑啦）

邀请链接：<https://www.kookapp.cn/app/oauth2/authorize?id=19512&permissions=949248&client_id=xiDWoVygvPsP6bov&redirect_uri=&scope=bot>

#### Matrix

邀请链接：<https://matrix.to/#/@akaribot:matrix.org>

### 自搭建

机器人使用独立实例目录，通过 CLI 管理实例虚拟环境（venv）、适配器、模块、配置和运行状态。运行环境需要 Python（版本要求参见页首徽章或各成员包的 `pyproject.toml`）与 [uv](https://docs.astral.sh/uv/)。基本安装与初始化命令如下：

```sh
uv tool install akari-bot-cli
akaribot init /opt/akaribot --adapter telegram
cd /opt/akaribot
akaribot module add wiki
akaribot config schema --table bot_telegram
akaribot doctor
akaribot run
```

填写适配器登录信息并启用对应适配器后，再启动实例。使用 `akaribot config set <字段> <值> --table <表名>` 可按模板类型转换并写入配置值。

CLI 独立安装，机器人与模块安装在实例环境内。默认安装的 core 包含品牌资源、表情资源和常规可选依赖，执行 `akaribot init --minimal` 时仅安装核心最小依赖。

源码开发与包安装的工作区约定参见 [CONTRIBUTING.md](CONTRIBUTING.md)。历史部署的备份、试运行和迁移参见[迁移指南](docs/migrating-to-packages.md)。

完整的搭建步骤参见[自搭建指南](https://bot.teahouse.team/wiki/%E8%87%AA%E6%90%AD%E5%BB%BA)（[镜像](https://github.com/Teahouse-Studios/akari-bot/wiki/%E8%87%AA%E6%90%AD%E5%BB%BA%E6%8C%87%E5%8D%97)）。

反馈问题请提交 [Issue](https://github.com/Teahouse-Studios/akari-bot/issues/new)。

### 本地化

本地化内容由 Weblate 托管，参与翻译或改进文案请前往 [Weblate](https://hosted.weblate.org/engage/akaribot)。

### 贡献

贡献流程与提交约定参见 [CONTRIBUTING.md](/CONTRIBUTING.md)。

## 相关项目

- [`AkariBot I18N`](https://github.com/Teahouse-Studios/akari-bot-i18n)
- [`AkariBot WebRender`](https://github.com/Teahouse-Studios/akari-bot-webrender)
- [`AkariBot WebUI`](https://github.com/Teahouse-Studios/akari-bot-webui)

## 鸣谢

- [`Graia`](https://github.com/GraiaProject/Application)：小可早期基于该项目开发。

## 许可

除另有说明外，本项目的所有代码与资源均使用 [AGPL-3.0](./LICENSE) 协议授权。

## 赞助者

<p align="center">
  <a href="https://afdian.com/a/teahouse">
    <img src='https://fe.wd-ljt.com/m3me/sP0ns0r5/sP0ns0r5.svg'>
  </a>
</p>
