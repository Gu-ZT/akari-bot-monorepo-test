import os
import re
import tempfile
import threading
from collections import deque
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from akaribot.core.builtins.filter.protect import get_protected_intervals, is_protected
from akaribot.core.builtins.message.internal import I18NContext
from akaribot.core.constants.path import filter_words_path
from akaribot.core.logger import Logger

# 词库文件约束。WebUI 与命令写入前按此校验，避免将机器人无法读取的文件放入目录。
FILTER_WORD_SUFFIX = ".txt"
MAX_FILTER_CATEGORIES = 64
MAX_FILTER_WORDS_PER_CATEGORY = 20000
MAX_FILTER_WORD_LENGTH = 128
MAX_FILTER_FILE_BYTES = 1024 * 1024

# 分类名称同时用作文件名，因此限制为字母、数字、下划线与连字符。
_CATEGORY_NAME_PATTERN = re.compile(r"^[0-9A-Za-z_-]{1,64}$")

_write_lock = threading.Lock()
_matcher_lock = threading.Lock()


class _BadwordMatcher:
    __slots__ = ("_transitions", "_fail", "_outputs")

    def __init__(self, entries: list[tuple[str, str]]):
        transitions: list[dict[str, int]] = [{}]
        fail: list[int] = [0]
        outputs: dict[int, list[tuple[int, int, str]]] = {}

        for rank, (word, label) in enumerate(entries):
            node = 0
            for ch in word:
                nxt = transitions[node].get(ch)
                if nxt is None:
                    nxt = len(transitions)
                    transitions[node][ch] = nxt
                    transitions.append({})
                    fail.append(0)
                node = nxt
            outputs.setdefault(node, []).append((len(word), rank, label))

        queue: deque[int] = deque(transitions[0].values())
        while queue:
            state = queue.popleft()
            for ch, next_state in transitions[state].items():
                queue.append(next_state)
                fallback = fail[state]
                while fallback and ch not in transitions[fallback]:
                    fallback = fail[fallback]
                fail_state = transitions[fallback].get(ch, 0)
                fail[next_state] = fail_state
                if fail_state in outputs:
                    outputs.setdefault(next_state, []).extend(outputs[fail_state])

        self._transitions = transitions
        self._fail = fail
        self._outputs = {state: tuple(items) for state, items in outputs.items()}

    def find_all(self, content: str) -> list[tuple[int, int, int, int, str]]:
        hits: list[tuple[int, int, int, int, str]] = []
        transitions = self._transitions
        root_transitions = transitions[0]
        fail = self._fail
        outputs = self._outputs
        state = 0

        for index, ch in enumerate(content):
            if state == 0:
                state = root_transitions.get(ch, 0)
            else:
                while state and ch not in transitions[state]:
                    state = fail[state]
                state = transitions[state].get(ch, 0)
            if state in outputs:
                end = index + 1
                for word_len, rank, label in outputs[state]:
                    hits.append((end - word_len, end, word_len, rank, label))
        return hits


_cached_rules_signature: tuple[tuple[str, tuple[Any, ...]], ...] | None = None
_cached_matcher: _BadwordMatcher | None = None


def _invalidate_matcher_cache() -> None:
    global _cached_rules_signature, _cached_matcher
    with _matcher_lock:
        _cached_rules_signature = None
        _cached_matcher = None


def _get_badword_matcher() -> _BadwordMatcher | None:
    global _cached_rules_signature, _cached_matcher
    if not badword_rules:
        return None
    signature = tuple((label, tuple(words)) for label, words in badword_rules.items())
    with _matcher_lock:
        if _cached_rules_signature == signature:
            return _cached_matcher

    entries: list[tuple[str, str]] = []
    seen: set[str] = set()
    for label, words in signature:
        for raw_word in words:
            word = str(raw_word).strip()
            if not word or word in seen:
                continue
            seen.add(word)
            entries.append((word, label))

    matcher = _BadwordMatcher(entries) if entries else None
    with _matcher_lock:
        _cached_rules_signature = signature
        _cached_matcher = matcher
    return matcher


class FilterWordError(ValueError):
    """词库写入失败的原因。"""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _read_filter_file(file: Path) -> list[str] | None:
    try:
        return [line.strip() for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError) as exc:
        Logger.warning(f"Failed to load filter words from {file}: {exc}")
        return None


def list_categories() -> dict[str, list[str]]:
    """按文件名排序列出全部分类及其词条（保留文件中的原始顺序）。"""
    categories: dict[str, list[str]] = {}

    if not filter_words_path.is_dir():
        return categories

    for file in sorted(filter_words_path.glob(f"*{FILTER_WORD_SUFFIX}")):
        if not file.is_file():
            continue

        words = _read_filter_file(file)
        if words is not None:
            categories[file.stem] = words

    return categories


def _load_badword_rules() -> dict[str, list[str]]:
    return {f"local_{name}": words for name, words in list_categories().items() if words}


badword_rules = _load_badword_rules()


def reload_filter_words() -> dict[str, list[str]]:
    """重新读取词库并原地替换已加载规则，使写入的词条立即生效。"""
    rules = _load_badword_rules()
    badword_rules.clear()
    badword_rules.update(rules)
    _invalidate_matcher_cache()
    return badword_rules


def normalize_category(category: str) -> str:
    """校验分类名称，无效时抛出 :class:`FilterWordError`。"""
    value = str(category).strip()
    if not _CATEGORY_NAME_PATTERN.fullmatch(value):
        raise FilterWordError("invalid_category")
    return value


def category_path(category: str) -> Path:
    """获取分类对应的词库文件路径。"""
    return filter_words_path / f"{normalize_category(category)}{FILTER_WORD_SUFFIX}"


def normalize_words(words: Iterable[str]) -> list[str]:
    """规范化清洗词条，去除空白字符与空行，按首次出现顺序去重，再校验长度与数量。"""
    normalized: list[str] = []
    seen: set[str] = set()

    for word in words:
        value = str(word).strip()
        if not value or value in seen:
            continue
        if len(value) > MAX_FILTER_WORD_LENGTH:
            raise FilterWordError("word_too_long")
        seen.add(value)
        normalized.append(value)

    if len(normalized) > MAX_FILTER_WORDS_PER_CATEGORY:
        raise FilterWordError("too_many_words")

    return normalized


def read_filter_words(category: str) -> list[str] | None:
    """读取分类的原始词条，文件不存在时返回 None。"""
    path = category_path(category)
    if not path.is_file():
        return None
    return _read_filter_file(path)


def _atomic_write(path: Path, content: str) -> None:
    # 临时文件与目标同目录，确保 os.replace 仅在同一文件系统内执行。
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, newline="\n") as file:
            temp_path = Path(file.name)
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _check_category_quota(path: Path) -> None:
    if path.exists():
        return
    if len(list_categories()) >= MAX_FILTER_CATEGORIES:
        raise FilterWordError("too_many_categories")


def write_filter_words(category: str, words: Iterable[str]) -> list[str]:
    """整体替换分类词条，空列表表示删除该分类。写入后立即重载词库。"""
    path = category_path(category)
    normalized = normalize_words(words)

    with _write_lock:
        if not normalized:
            path.unlink(missing_ok=True)
        else:
            _check_category_quota(path)
            content = "".join(f"{word}\n" for word in normalized)
            if len(content.encode("utf-8")) > MAX_FILTER_FILE_BYTES:
                raise FilterWordError("file_too_large")
            _atomic_write(path, content)
        reload_filter_words()

    return normalized


def append_filter_words(category: str, words: Iterable[str]) -> list[str]:
    """追加词条并按首次出现顺序去重，返回写入后的完整词条。"""
    existing = read_filter_words(category) or []
    return write_filter_words(category, [*existing, *words])


def remove_filter_words(category: str, words: Iterable[str]) -> tuple[list[str], int]:
    """删除指定词条，返回剩余词条与删除数量。"""
    existing = read_filter_words(category)
    if existing is None:
        return [], 0

    targets = {str(word).strip() for word in words if str(word).strip()}
    remaining = [word for word in existing if word not in targets]
    removed = len(existing) - len(remaining)
    if removed:
        write_filter_words(category, remaining)
    return remaining, removed


def delete_filter_category(category: str) -> bool:
    """删除分类文件并重载词库。文件不存在时返回 False。"""
    path = category_path(category)

    with _write_lock:
        if not path.is_file():
            return False
        path.unlink()
        reload_filter_words()

    return True


def _find_badword_matches(content: str) -> list[tuple[int, int, str]]:
    if not content:
        return []
    matcher = _get_badword_matcher()
    if matcher is None:
        return []

    raw_hits = matcher.find_all(content)
    if not raw_hits:
        return []

    protected_intervals = get_protected_intervals(content)
    # 按词长降序、词库声明顺序与起始位置排序，保持长关键词优先占用匹配区间。
    candidates = [hit for hit in raw_hits if not is_protected(protected_intervals, hit[0], hit[1])]
    if not candidates:
        return []
    candidates.sort(key=lambda item: (-item[2], item[3], item[0]))

    matches: list[tuple[int, int, str]] = []
    replaced_intervals: list[tuple[int, int]] = []
    reason_cache: dict[str, str] = {}

    for start, end, _word_len, _rank, label in candidates:
        # 跳过已被更长关键词占用的区间。
        if any(start < replaced_end and end > replaced_start for replaced_start, replaced_end in replaced_intervals):
            continue

        reason = reason_cache.get(label)
        if reason is None:
            reason = str(I18NContext("check.redacted", reason=label))
            reason_cache[label] = reason
        matches.append((start, end, reason))
        replaced_intervals.append((start, end))

    return matches


def filter_badwords(content: str) -> str:
    """过滤文本中的关键词并返回过滤后的字符串。"""
    matches = _find_badword_matches(content)

    if not matches:
        return content

    # 从后向前替换，避免改变前向索引位置。
    matches.sort(key=lambda item: item[0], reverse=True)

    for start, end, replacement in matches:
        content = content[:start] + replacement + content[end:]

    return content


def contain_badwords(content: str) -> bool:
    """检测文本是否包含关键词。"""
    return bool(_find_badword_matches(content))


__all__ = [
    "FilterWordError",
    "append_filter_words",
    "category_path",
    "contain_badwords",
    "delete_filter_category",
    "filter_badwords",
    "list_categories",
    "normalize_category",
    "normalize_words",
    "read_filter_words",
    "reload_filter_words",
    "remove_filter_words",
    "write_filter_words",
]
