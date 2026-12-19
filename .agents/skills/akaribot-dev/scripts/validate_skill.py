#!/usr/bin/env python3
"""校验 akaribot-dev 技能与文档页的映射。

检查项：
1. `SKILL.md` 行数少于 500 行。
2. `SKILL.md` 引用的文档页均存在于仓库中。
3. 路由表覆盖各领域的主要文档页。
4. `SKILL.md` 不包含已失效的旧路径。
5. `SKILL.md` 保留全部必须包含的规则。

用法：
    uv run python .agents/skills/akaribot-dev/scripts/validate_skill.py
"""

import re
import sys
from pathlib import Path

MAX_ROOT_LINES = 500

DOC_LINK_PATTERN = re.compile(r"`(packages/[^`]+?/docs/[^`]+?\.md)`")

REQUIRED_DOCS = [
    "packages/akari-bot-core/akaribot/core/docs/architecture.md",
    "packages/akari-bot-core/akaribot/core/docs/config.md",
    "packages/akari-bot-core/akaribot/core/docs/database.md",
    "packages/akari-bot-core/akaribot/core/docs/queue.md",
    "packages/akari-bot-core/akaribot/core/docs/module-development.md",
    "packages/akari-bot-core/akaribot/core/docs/message-api.md",
    "packages/akari-bot-core/akaribot/core/docs/permissions.md",
    "packages/akari-bot-core/akaribot/core/docs/adapter-development.md",
    "packages/akari-bot-core/akaribot/core/docs/public-api.md",
    "packages/akari-bot-core/akaribot/core/docs/i18n.md",
    "packages/akari-bot-core/akaribot/core/docs/placeholders.md",
    "packages/akari-bot-core/akaribot/core/docs/development-workflow.md",
    "packages/akari-bot-testing/akaribot/testing/docs/index.md",
    "packages/akari-bot-testing/akaribot/testing/docs/writing-tests.md",
]

STALE_PATTERNS = [
    ("旧测试框架目录", r"core/tester"),
    ("旧适配器目录", r"(^|[^a-z])bots/"),
    ("旧 reference 链接", r"references/"),
    ("旧导出表模块", r"core\.exports"),
]

# SKILL.md 必须保留的规则。改动技能正文时若移除了其中任意一条，校验会失败。
REQUIRED_GUARDS = [
    ("zh_cn.json", r"zh_cn\.json"),
    ("Weblate", r"Weblate"),
    ("CI=1", r"CI=1"),
    ("union_id", r"union_id"),
    ("union_scope", r"union_scope"),
    ("Features instance rule", r"Features\(\.\.\.\).*实例"),
    ("SessionInfo", r"SessionInfo"),
    ("JobQueue", r"JobQueue"),
    ("akaribot.core.api", r"akaribot\.core\.api"),
]


def main() -> int:
    """执行技能文档校验。

    :return: 进程退出码。0 表示校验通过，1 表示存在校验错误。
    """
    skill_root = Path(__file__).resolve().parent.parent
    repo_root = skill_root.parents[2]
    root_path = skill_root / "SKILL.md"

    if not root_path.is_file():
        print(f"SKILL.md not found: {root_path}", file=sys.stderr)
        return 1

    errors: list[str] = []
    root_text = root_path.read_text(encoding="utf-8")
    root_line_count = len(root_text.splitlines())
    if root_line_count >= MAX_ROOT_LINES:
        errors.append(f"SKILL.md has {root_line_count} lines; expected fewer than {MAX_ROOT_LINES}.")

    linked = set(DOC_LINK_PATTERN.findall(root_text))
    for doc in sorted(linked):
        if not (repo_root / doc).is_file():
            errors.append(f"Missing doc page linked from SKILL.md: {doc}")

    for doc in REQUIRED_DOCS:
        if doc not in linked:
            errors.append(f"Routing table does not cover: {doc}")

    for label, pattern in STALE_PATTERNS:
        match = re.search(pattern, root_text, re.MULTILINE)
        if match:
            errors.append(f"Stale path in SKILL.md ({label}): {match.group(0)!r}")

    for label, pattern in REQUIRED_GUARDS:
        if not re.search(pattern, root_text):
            errors.append(f"Required rule is missing: {label}")

    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    print(f"Skill validation passed: SKILL.md={root_line_count} lines, docs={len(linked)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
