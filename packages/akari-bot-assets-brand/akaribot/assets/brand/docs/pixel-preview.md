---
title: 像素动画预览
aside: false
toc: false
---

# 像素动画预览

本页在浏览器中运行 Pyodide 与 Pillow，可实时渲染小可的全部像素动作、表情与八向造型。画布边长的取值范围为 25 到 100 像素，你可以直接导出动态 PNG（APNG）、动态 WebP、图形交换格式（GIF）或单方向 PNG 图片。

<PixelPreview />

- 需要切换 Pyodide 镜像源时，可以在页面地址后附加 `?pyodide=<镜像地址>`，或在实例 `docs.toml` 的 `[site]` 中设置 `pyodide_url`。
- 角色设定参见[小可](character.md)，品牌资源包结构与本机渲染脚本说明参见[品牌资源](index.md)。
