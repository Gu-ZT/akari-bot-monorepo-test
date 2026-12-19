FROM python:3.12

LABEL org.opencontainers.image.url=https://github.com/Teahouse-Studios/akari-bot
LABEL org.opencontainers.image.documentation=https://bot.teahouse.team/
LABEL org.opencontainers.image.source=https://github.com/Teahouse-Studios/akari-bot
LABEL org.opencontainers.image.vendor="Teahouse Studios"
LABEL org.opencontainers.image.licenses=AGPL-3.0-or-later
LABEL org.opencontainers.image.title="AkariBot"
LABEL maintainer="Teahouse Studios <admin@teahou.se>"

ARG VERSION
LABEL version=$VERSION

RUN pip install uv

WORKDIR /akari-bot

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
# 明确声明实例目录，避免工作目录切换导致配置、日志与数据库的存放位置变化。
ENV AKARI_INSTANCE_DIR=/akari-bot

# 安装系统字体作为 core 的 find_font() 第三级回退字体，其中 fonts-noto-cjk 提供 Noto Sans CJK JP。
# 未安装资源包 akari-bot-assets-fonts 时，字体查找回退至这些系统字体。
RUN apt-get update && apt-get install -y \
    fonts-noto-cjk \
    fonts-noto-color-emoji \
    fonts-dejavu \
    && rm -rf /var/lib/apt/lists/*

# 复制源码与各成员包的 pyproject.toml 后按 workspace 安装，使 python -m akaribot.core.entrypoints.run 可导入 akaribot.*。
# 通过 --all-extras 安装全部可选依赖组（包含 s3、smtp、mysql、image 等），并使用 BuildKit 缓存挂载复用 uv 缓存。
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --all-extras

ENV PATH="/akari-bot/.venv/bin:$PATH"
CMD ["python", "-m", "akaribot.core.entrypoints.run"]
