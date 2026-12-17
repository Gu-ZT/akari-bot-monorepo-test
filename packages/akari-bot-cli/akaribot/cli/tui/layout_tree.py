"""平铺停靠布局树与几何计算引擎。

该模块仅使用 Python 标准库，负责维护二叉树形的平铺内容框布局、拖放停靠分区判定、约束裁剪以及序列化读写。
"""

from __future__ import annotations

from collections.abc import Mapping, Set as AbstractSet
from dataclasses import dataclass
from typing import Any, Literal

Axis = Literal["x", "y"]
DropZone = Literal[
    "center",
    "left",
    "right",
    "top",
    "bottom",
    "root_left",
    "root_right",
    "root_top",
    "root_bottom",
]
ROOT_DROP_ZONES: frozenset[str] = frozenset({"root_left", "root_right", "root_top", "root_bottom"})

MIN_SPLIT_RATIO = 0.1
MAX_SPLIT_RATIO = 0.9
EDGE_ZONE_RATIO = 0.30
ROOT_DOCK_RATIO = 0.42

__all__ = [
    "EDGE_ZONE_RATIO",
    "MAX_SPLIT_RATIO",
    "MIN_SPLIT_RATIO",
    "ROOT_DOCK_RATIO",
    "ROOT_DROP_ZONES",
    "Axis",
    "DockLeaf",
    "DockNode",
    "DockSplit",
    "DropZone",
    "LayoutPlan",
    "PaneConstraints",
    "Rect",
    "SplitterRect",
    "adjust_pane_split",
    "collect_leaf_ids",
    "compute_layout",
    "deserialize_tree",
    "detect_drop_zone",
    "detect_root_drop_zone",
    "find_pane_split",
    "insert_pane",
    "is_root_dock_noop",
    "move_pane",
    "pane_axis_to_peer",
    "preview_rect",
    "prune_tree",
    "remove_pane",
    "reset_split",
    "resize_split",
    "serialize_tree",
]


@dataclass(frozen=True)
class DockLeaf:
    """布局树中的单个内容框叶子节点。

    :param pane_id: 内容框唯一标识。
    """

    pane_id: str


@dataclass(frozen=True)
class DockSplit:
    """布局树中的二元分割节点。

    :param split_id: 分隔条唯一标识。
    :param axis: 分割方向，``x`` 表示左右并排，``y`` 表示上下堆叠。
    :param ratio: 首个子区域占可用净空间的比例。
    :param first: 首个子树。
    :param second: 第二个子树。
    :param fixed_first: 可选首个子区域的固定尺寸（大于 0 时优先于 ``ratio``）。
    :param fixed_second: 可选第二个子区域的固定尺寸（大于 0 时优先于 ``ratio``）。
    """

    split_id: str
    axis: Axis
    ratio: float
    first: DockNode
    second: DockNode
    fixed_first: int = 0
    fixed_second: int = 0


DockNode = DockLeaf | DockSplit


@dataclass(frozen=True)
class PaneConstraints:
    """单个内容框的最小尺寸约束。

    :param min_width: 最小列宽。
    :param min_height: 最小行数。
    """

    min_width: int = 10
    min_height: int = 4


@dataclass(frozen=True)
class Rect:
    """容器坐标系中的整数矩形区域。"""

    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        """返回右边界坐标（开区间）。"""
        return self.x + self.width

    @property
    def bottom(self) -> int:
        """返回下边界坐标（开区间）。"""
        return self.y + self.height

    def contains(self, px: int, py: int) -> bool:
        """判断给定点是否落在矩形区域内。"""
        return self.x <= px < self.right and self.y <= py < self.bottom


@dataclass(frozen=True)
class SplitterRect:
    """分隔条的位置与所属父容器几何信息。"""

    split_id: str
    axis: Axis
    rect: Rect
    parent_rect: Rect
    first_min: int
    second_min: int


@dataclass(frozen=True)
class LayoutPlan:
    """一次布局计算的完整结果，包含全部内容框与分隔条矩形。"""

    panes: Mapping[str, Rect]
    splitters: tuple[SplitterRect, ...]


def collect_leaf_ids(node: DockNode) -> tuple[str, ...]:
    """按先序遍历返回布局树中的全部内容框标识。"""
    if isinstance(node, DockLeaf):
        return (node.pane_id,)
    return collect_leaf_ids(node.first) + collect_leaf_ids(node.second)


def _collect_split_ids(node: DockNode) -> set[str]:
    if isinstance(node, DockLeaf):
        return set()
    return {node.split_id} | _collect_split_ids(node.first) | _collect_split_ids(node.second)


def _next_split_id(used: set[str], base: str) -> str:
    candidate = base
    counter = 1
    while candidate in used:
        counter += 1
        candidate = f"{base}-{counter}"
    used.add(candidate)
    return candidate


def _clamp_ratio(ratio: float) -> float:
    return max(MIN_SPLIT_RATIO, min(MAX_SPLIT_RATIO, float(ratio)))


def prune_tree(node: DockNode | None, visible_ids: AbstractSet[str]) -> DockNode | None:
    """剪除不可见的内容框并自动折叠单边分割节点。

    :param node: 原始布局树根节点。
    :param visible_ids: 当前可见内容框标识集合。
    :return: 仅保留可见节点的布局树，全部不可见时返回 ``None``。
    """
    if node is None:
        return None
    if isinstance(node, DockLeaf):
        return node if node.pane_id in visible_ids else None
    left = prune_tree(node.first, visible_ids)
    right = prune_tree(node.second, visible_ids)
    if left is None:
        return right
    if right is None:
        return left
    if left is node.first and right is node.second:
        return node
    return DockSplit(
        split_id=node.split_id,
        axis=node.axis,
        ratio=node.ratio,
        first=left,
        second=right,
        fixed_first=node.fixed_first,
        fixed_second=node.fixed_second,
    )


def _subtree_min(
    node: DockNode,
    constraints: Mapping[str, PaneConstraints],
    splitter_size: int,
) -> tuple[int, int]:
    if isinstance(node, DockLeaf):
        spec = constraints.get(node.pane_id, PaneConstraints())
        return max(1, int(spec.min_width)), max(1, int(spec.min_height))
    w1, h1 = _subtree_min(node.first, constraints, splitter_size)
    w2, h2 = _subtree_min(node.second, constraints, splitter_size)
    if node.axis == "x":
        return w1 + w2 + splitter_size, max(h1, h2)
    return max(w1, w2), h1 + h2 + splitter_size


def _allocate_span(
    total: int,
    *,
    ratio: float,
    min_first: int,
    min_second: int,
    fixed_first: int,
    fixed_second: int,
) -> tuple[int, int]:
    if total <= 0:
        return 0, 0
    if total == 1:
        return 1, 0
    if min_first + min_second <= total:
        if fixed_first > 0 and fixed_second <= 0:
            raw_first = fixed_first
        elif fixed_second > 0 and fixed_first <= 0:
            raw_first = total - fixed_second
        else:
            raw_first = round(total * _clamp_ratio(ratio))
        first = max(min_first, min(total - min_second, raw_first))
        return first, total - first
    # 总空间不足以满足 2 项最小约束时按最小约束比例缩放，避免任一子框宽或高归零。
    weight = max(1, min_first + min_second)
    first = max(1, min(total - 1, round(total * (min_first / weight))))
    return first, total - first


def compute_layout(
    node: DockNode | None,
    width: int,
    height: int,
    constraints: Mapping[str, PaneConstraints] | None = None,
    visible_ids: AbstractSet[str] | None = None,
    *,
    splitter_size: int = 1,
) -> LayoutPlan:
    """根据容器尺寸与约束计算全部内容框及分隔条的精确矩形。

    :param node: 布局树根节点。
    :param width: 容器总列宽。
    :param height: 容器总行数。
    :param constraints: 各内容框最小尺寸映射。
    :param visible_ids: 可见内容框集合，为 ``None`` 时默认全部可见。
    :param splitter_size: 分隔条占据的列宽或行数，默认 1。
    :return: 布局计算结果。
    """
    if node is None or width <= 0 or height <= 0:
        return LayoutPlan(panes={}, splitters=())
    active = node if visible_ids is None else prune_tree(node, visible_ids)
    if active is None:
        return LayoutPlan(panes={}, splitters=())

    limits = constraints or {}
    sep = max(0, int(splitter_size))
    panes: dict[str, Rect] = {}
    splitters: list[SplitterRect] = []

    def walk(current: DockNode, area: Rect) -> None:
        if isinstance(current, DockLeaf):
            panes[current.pane_id] = area
            return
        w1, h1 = _subtree_min(current.first, limits, sep)
        w2, h2 = _subtree_min(current.second, limits, sep)
        if current.axis == "x":
            gap = sep if area.width > sep + 1 else 0
            net = max(0, area.width - gap)
            first_w, second_w = _allocate_span(
                net,
                ratio=current.ratio,
                min_first=w1,
                min_second=w2,
                fixed_first=current.fixed_first,
                fixed_second=current.fixed_second,
            )
            first_rect = Rect(area.x, area.y, first_w, area.height)
            second_rect = Rect(area.x + first_w + gap, area.y, second_w, area.height)
            if gap > 0:
                splitters.append(
                    SplitterRect(
                        split_id=current.split_id,
                        axis="x",
                        rect=Rect(area.x + first_w, area.y, gap, area.height),
                        parent_rect=area,
                        first_min=w1,
                        second_min=w2,
                    )
                )
            walk(current.first, first_rect)
            walk(current.second, second_rect)
            return

        gap = sep if area.height > sep + 1 else 0
        net = max(0, area.height - gap)
        first_h, second_h = _allocate_span(
            net,
            ratio=current.ratio,
            min_first=h1,
            min_second=h2,
            fixed_first=current.fixed_first,
            fixed_second=current.fixed_second,
        )
        first_rect = Rect(area.x, area.y, area.width, first_h)
        second_rect = Rect(area.x, area.y + first_h + gap, area.width, second_h)
        if gap > 0:
            splitters.append(
                SplitterRect(
                    split_id=current.split_id,
                    axis="y",
                    rect=Rect(area.x, area.y + first_h, area.width, gap),
                    parent_rect=area,
                    first_min=h1,
                    second_min=h2,
                )
            )
        walk(current.first, first_rect)
        walk(current.second, second_rect)

    walk(active, Rect(0, 0, int(width), int(height)))
    return LayoutPlan(panes=panes, splitters=tuple(splitters))


def _swap_leaves(node: DockNode, first_id: str, second_id: str) -> DockNode:
    if isinstance(node, DockLeaf):
        if node.pane_id == first_id:
            return DockLeaf(second_id)
        if node.pane_id == second_id:
            return DockLeaf(first_id)
        return node
    new_first = _swap_leaves(node.first, first_id, second_id)
    new_second = _swap_leaves(node.second, first_id, second_id)
    if new_first is node.first and new_second is node.second:
        return node
    fixed_first = node.fixed_first
    fixed_second = node.fixed_second
    ratio = node.ratio
    # 直接交换位于固定尺寸槽位上的叶子时解除固定约束，避免换入的内容框被挤压在窄槽位内。
    if isinstance(node.first, DockLeaf) and new_first is not node.first and fixed_first > 0:
        fixed_first = 0
        ratio = max(ratio, 0.35)
    if isinstance(node.second, DockLeaf) and new_second is not node.second and fixed_second > 0:
        fixed_second = 0
        ratio = min(ratio, 0.65)
    return DockSplit(
        split_id=node.split_id,
        axis=node.axis,
        ratio=ratio,
        first=new_first,
        second=new_second,
        fixed_first=fixed_first,
        fixed_second=fixed_second,
    )


def _remove_leaf(node: DockNode, pane_id: str) -> DockNode | None:
    if isinstance(node, DockLeaf):
        return None if node.pane_id == pane_id else node
    left = _remove_leaf(node.first, pane_id)
    right = _remove_leaf(node.second, pane_id)
    if left is None:
        return right
    if right is None:
        return left
    if left is node.first and right is node.second:
        return node
    return DockSplit(
        split_id=node.split_id,
        axis=node.axis,
        ratio=node.ratio,
        first=left,
        second=right,
        fixed_first=node.fixed_first,
        fixed_second=node.fixed_second,
    )


def remove_pane(root: DockNode, pane_id: str) -> DockNode | None:
    """从布局树中移除指定内容框并自动折叠其父分割节点。

    :param root: 当前布局树根节点。
    :param pane_id: 待移除的内容框标识。
    :return: 移除后的布局树根节点，无剩余内容框时返回 ``None``。
    """
    return _remove_leaf(root, pane_id)


def _insert_beside(
    node: DockNode,
    target_id: str,
    source_id: str,
    zone: DropZone,
    split_id: str,
    *,
    ratio: float = 0.5,
) -> DockNode:
    if isinstance(node, DockLeaf):
        if node.pane_id != target_id:
            return node
        axis: Axis = "x" if zone in ("left", "right") else "y"
        source = DockLeaf(source_id)
        split_ratio = _clamp_ratio(ratio)
        if zone in ("left", "top"):
            return DockSplit(split_id=split_id, axis=axis, ratio=split_ratio, first=source, second=node)
        return DockSplit(split_id=split_id, axis=axis, ratio=split_ratio, first=node, second=source)
    new_first = _insert_beside(node.first, target_id, source_id, zone, split_id, ratio=ratio)
    new_second = _insert_beside(node.second, target_id, source_id, zone, split_id, ratio=ratio)
    if new_first is node.first and new_second is node.second:
        return node
    fixed_first = node.fixed_first
    fixed_second = node.fixed_second
    ratio = node.ratio
    # 单一固定槽位沿同轴拆分，或过窄的纵向固定条带横向拆分时，解除固定约束以提供均衡空间。
    release_first = (
        isinstance(node.first, DockLeaf)
        and isinstance(new_first, DockSplit)
        and fixed_first > 0
        and (new_first.axis == node.axis or (node.axis == "y" and fixed_first <= 8))
    )
    if release_first:
        fixed_first = 0
        ratio = max(ratio, 0.55 if new_first.axis == node.axis else 0.48)
    release_second = (
        isinstance(node.second, DockLeaf)
        and isinstance(new_second, DockSplit)
        and fixed_second > 0
        and (new_second.axis == node.axis or (node.axis == "y" and fixed_second <= 8))
    )
    if release_second:
        fixed_second = 0
        ratio = min(ratio, 0.45 if new_second.axis == node.axis else 0.52)
    return DockSplit(
        split_id=node.split_id,
        axis=node.axis,
        ratio=ratio,
        first=new_first,
        second=new_second,
        fixed_first=fixed_first,
        fixed_second=fixed_second,
    )


def is_root_dock_noop(root: DockNode | None, source_id: str, zone: DropZone) -> bool:
    """判断将指定内容框停靠至工作区外缘通栏时是否与当前结构等价。

    :param root: 当前可见布局树根节点。
    :param source_id: 被拖拽的内容框标识。
    :param zone: 工作区外缘通栏停靠方位。
    :return: 与当前布局结构等价时返回 ``True``。
    """
    if not isinstance(root, DockSplit):
        return True
    if zone == "root_left":
        return root.axis == "x" and root.first == DockLeaf(source_id)
    if zone == "root_right":
        return root.axis == "x" and root.second == DockLeaf(source_id)
    if zone == "root_top":
        return root.axis == "y" and root.first == DockLeaf(source_id)
    if zone == "root_bottom":
        return root.axis == "y" and root.second == DockLeaf(source_id)
    return False


def _wrap_root(base: DockNode, pane_id: str, zone: DropZone, *, ratio: float | None = None) -> DockNode:
    used_splits = _collect_split_ids(base)
    new_split_id = _next_split_id(used_splits, f"split-{pane_id}-root")
    axis: Axis = "x" if zone in ("root_left", "root_right") else "y"
    source = DockLeaf(pane_id)
    if zone in ("root_left", "root_top"):
        split_ratio = _clamp_ratio(ROOT_DOCK_RATIO if ratio is None else ratio)
        return DockSplit(
            split_id=new_split_id,
            axis=axis,
            ratio=split_ratio,
            first=source,
            second=base,
        )
    default_second = round(1.0 - ROOT_DOCK_RATIO, 4)
    split_ratio = _clamp_ratio(default_second if ratio is None else ratio)
    return DockSplit(
        split_id=new_split_id,
        axis=axis,
        ratio=split_ratio,
        first=base,
        second=source,
    )


def insert_pane(
    root: DockNode,
    pane_id: str,
    target_id: str,
    zone: DropZone,
    *,
    ratio: float | None = None,
) -> DockNode:
    """将外部内容框插入当前布局树的指定目标方位或工作区外缘。

    :param root: 当前布局树根节点。
    :param pane_id: 待插入的内容框标识。
    :param target_id: 目标内容框标识，使用工作区外缘通栏停靠方位时可为空字符串。
    :param zone: 停靠方位，传入 ``center`` 时回退至右侧停靠。
    :param ratio: 可选新分割节点的首子区域占比，未指定时使用默认比例。
    :return: 更新后的布局树根节点。
    """
    leaves = set(collect_leaf_ids(root))
    if pane_id in leaves:
        return move_pane(root, pane_id, target_id, zone, ratio=ratio)
    if zone in ROOT_DROP_ZONES:
        return _wrap_root(root, pane_id, zone, ratio=ratio)
    if target_id not in leaves:
        return root
    resolved_zone: DropZone = "right" if zone == "center" else zone
    used_splits = _collect_split_ids(root)
    new_split_id = _next_split_id(used_splits, f"split-{pane_id}-{target_id}")
    return _insert_beside(
        root,
        target_id,
        pane_id,
        resolved_zone,
        new_split_id,
        ratio=0.5 if ratio is None else ratio,
    )


def move_pane(
    root: DockNode,
    source_id: str,
    target_id: str,
    zone: DropZone,
    *,
    ratio: float | None = None,
) -> DockNode:
    """将源内容框与目标内容框交换位置，或停靠至目标内容框及工作区外缘的指定方位。

    :param root: 当前布局树根节点。
    :param source_id: 被拖拽的内容框标识。
    :param target_id: 目标内容框标识，使用工作区外缘通栏停靠方位时可为空字符串。
    :param zone: 停靠方位，``center`` 表示互换位置，``root_*`` 表示独占整行或整列停靠。
    :param ratio: 可选新分割节点的首子区域占比，未指定时使用默认比例。
    :return: 更新后的布局树根节点。
    """
    leaves = set(collect_leaf_ids(root))
    if source_id not in leaves:
        return root
    if zone in ROOT_DROP_ZONES:
        if len(leaves) < 2 or is_root_dock_noop(root, source_id, zone):
            return root
        without_source = _remove_leaf(root, source_id)
        if without_source is None:
            return root
        return _wrap_root(without_source, source_id, zone, ratio=ratio)
    if source_id == target_id or target_id not in leaves:
        return root
    if zone == "center":
        return _swap_leaves(root, source_id, target_id)
    without_source = _remove_leaf(root, source_id)
    if without_source is None:
        return root
    used_splits = _collect_split_ids(without_source)
    new_split_id = _next_split_id(used_splits, f"split-{source_id}-{target_id}")
    return _insert_beside(
        without_source,
        target_id,
        source_id,
        zone,
        new_split_id,
        ratio=0.5 if ratio is None else ratio,
    )


def resize_split(root: DockNode, split_id: str, ratio: float) -> DockNode:
    """更新指定分割节点的比例，并解除其初始固定尺寸约束。

    :param root: 当前布局树根节点。
    :param split_id: 分隔条标识。
    :param ratio: 新的首子区域占比。
    :return: 更新后的布局树根节点。
    """
    if isinstance(root, DockLeaf):
        return root
    if root.split_id == split_id:
        return DockSplit(
            split_id=root.split_id,
            axis=root.axis,
            ratio=_clamp_ratio(ratio),
            first=root.first,
            second=root.second,
            fixed_first=0,
            fixed_second=0,
        )
    new_first = resize_split(root.first, split_id, ratio)
    new_second = resize_split(root.second, split_id, ratio)
    if new_first is root.first and new_second is root.second:
        return root
    return DockSplit(
        split_id=root.split_id,
        axis=root.axis,
        ratio=root.ratio,
        first=new_first,
        second=new_second,
        fixed_first=root.fixed_first,
        fixed_second=root.fixed_second,
    )


def _find_split(node: DockNode, split_id: str) -> DockSplit | None:
    if isinstance(node, DockLeaf):
        return None
    if node.split_id == split_id:
        return node
    return _find_split(node.first, split_id) or _find_split(node.second, split_id)


def reset_split(root: DockNode, split_id: str, default_root: DockNode) -> DockNode:
    """将指定分割节点的比例恢复为默认值。

    :param root: 当前布局树根节点。
    :param split_id: 分隔条标识。
    :param default_root: 默认布局树根节点。
    :return: 更新后的布局树根节点。
    """
    default_node = _find_split(default_root, split_id)
    target_ratio = default_node.ratio if default_node is not None else 0.5
    fixed_first = default_node.fixed_first if default_node is not None else 0
    fixed_second = default_node.fixed_second if default_node is not None else 0

    def walk(node: DockNode) -> DockNode:
        if isinstance(node, DockLeaf):
            return node
        if node.split_id == split_id:
            return DockSplit(
                split_id=node.split_id,
                axis=node.axis,
                ratio=target_ratio,
                first=node.first,
                second=node.second,
                fixed_first=fixed_first,
                fixed_second=fixed_second,
            )
        new_first = walk(node.first)
        new_second = walk(node.second)
        if new_first is node.first and new_second is node.second:
            return node
        return DockSplit(
            split_id=node.split_id,
            axis=node.axis,
            ratio=node.ratio,
            first=new_first,
            second=new_second,
            fixed_first=node.fixed_first,
            fixed_second=node.fixed_second,
        )

    return walk(root)


def find_pane_split(root: DockNode, pane_id: str) -> tuple[DockSplit, bool] | None:
    """查找直接包含指定内容框的父分割节点及该内容框是否位于首个子树。

    :param root: 布局树根节点。
    :param pane_id: 内容框标识。
    :return: ``(父分割节点, 是否位于 first 子树)``，未找到时返回 ``None``。
    """
    if isinstance(root, DockLeaf):
        return None
    if isinstance(root.first, DockLeaf) and root.first.pane_id == pane_id:
        return root, True
    if isinstance(root.second, DockLeaf) and root.second.pane_id == pane_id:
        return root, False
    return find_pane_split(root.first, pane_id) or find_pane_split(root.second, pane_id)


def adjust_pane_split(root: DockNode, pane_id: str, delta_ratio: float) -> DockNode:
    """按给定比例步进放大或缩小指定内容框在其父分割中的占比。

    :param root: 当前布局树根节点。
    :param pane_id: 目标内容框标识。
    :param delta_ratio: 正值表示扩大目标内容框，负值表示缩小。
    :return: 更新后的布局树根节点。
    """
    found = find_pane_split(root, pane_id)
    if found is None:
        return root
    parent, is_first = found
    next_ratio = parent.ratio + delta_ratio if is_first else parent.ratio - delta_ratio
    return resize_split(root, parent.split_id, next_ratio)


def pane_axis_to_peer(root: DockNode, pane_id: str, peer_id: str) -> Axis | None:
    """返回 2 个内容框的最近公共分割节点方向。

    :param root: 布局树根节点。
    :param pane_id: 首个内容框标识。
    :param peer_id: 另一个内容框标识。
    :return: ``x`` 表示水平并排，``y`` 表示垂直堆叠，无公共节点时返回 ``None``。
    """
    if isinstance(root, DockLeaf):
        return None
    first_leaves = set(collect_leaf_ids(root.first))
    second_leaves = set(collect_leaf_ids(root.second))
    if (pane_id in first_leaves and peer_id in second_leaves) or (pane_id in second_leaves and peer_id in first_leaves):
        return root.axis
    if pane_id in first_leaves and peer_id in first_leaves:
        return pane_axis_to_peer(root.first, pane_id, peer_id)
    if pane_id in second_leaves and peer_id in second_leaves:
        return pane_axis_to_peer(root.second, pane_id, peer_id)
    return None


def detect_root_drop_zone(
    workspace_rect: Rect,
    px: int,
    py: int,
    *,
    allow_top_rim: bool = True,
    bottom_rim_rows: int = 1,
) -> DropZone | None:
    """判定指针是否落在工作区外缘的通栏停靠触发带。

    :param workspace_rect: 工作区在屏幕坐标系中的矩形区域。
    :param px: 指针横坐标。
    :param py: 指针纵坐标。
    :param allow_top_rim: 是否将工作区首行视为顶部通栏触发带。
    :param bottom_rim_rows: 底部通栏触发带在工作区内部占据的行数，默认 1 行。
    :return: 位于外缘通栏触发带内时返回对应 ``root_*`` 方位，否则返回 ``None``。
    """
    if workspace_rect.width <= 0 or workspace_rect.height <= 0:
        return None
    if px < workspace_rect.x - 4 or px >= workspace_rect.right + 4:
        return None
    if py < workspace_rect.y - 4 or py >= workspace_rect.bottom + 6:
        return None
    if py < workspace_rect.y:
        return "root_top"
    bottom_band = max(1, min(workspace_rect.height // 3, int(bottom_rim_rows)))
    if py >= workspace_rect.bottom - bottom_band:
        return "root_bottom"
    if allow_top_rim and py == workspace_rect.y:
        return "root_top"
    if px <= workspace_rect.x + 1:
        return "root_left"
    if px >= workspace_rect.right - 2:
        return "root_right"
    return None


def detect_drop_zone(
    rect: Rect,
    px: int,
    py: int,
    *,
    allow_center: bool = True,
) -> DropZone:
    """根据指针在目标矩形中的相对坐标判定停靠方位。

    :param rect: 目标内容框矩形区域。
    :param px: 指针横坐标。
    :param py: 指针纵坐标。
    :param allow_center: 是否允许判定为中央交换位置，为 ``False`` 时始终返回最近的四边方位。
    :return: 停靠方位标识。
    """
    if rect.width <= 0 or rect.height <= 0:
        return "center" if allow_center else "right"
    dx_left = max(0, px - rect.x)
    dx_right = max(0, rect.right - 1 - px)
    dy_top = max(0, py - rect.y)
    dy_bottom = max(0, rect.bottom - 1 - py)

    edge_x = max(1, min(rect.width // 3, round(rect.width * EDGE_ZONE_RATIO)))
    # 高度较小的横向内容框压缩上下触发带至 1 行，确保左右并排停靠易于触发。
    if rect.height <= 8:
        edge_y = 1
    else:
        edge_y = max(2, min(rect.height // 3, round(rect.height * 0.25)))

    candidates: list[tuple[float, DropZone]] = []
    if dx_left < edge_x:
        candidates.append(((dx_left + 0.5) / edge_x, "left"))
    if dx_right < edge_x:
        candidates.append(((dx_right + 0.5) / edge_x, "right"))
    allow_vertical = rect.height > 4 or (dx_left >= edge_x and dx_right >= edge_x)
    if allow_vertical and dy_top < edge_y:
        candidates.append(((dy_top + 0.5) / edge_y, "top"))
    if allow_vertical and dy_bottom < edge_y:
        candidates.append(((dy_bottom + 0.5) / edge_y, "bottom"))
    if candidates:
        return min(candidates, key=lambda item: item[0])[1]
    if allow_center:
        return "center"
    # 跨工作区停靠不允许直接交换位置，指针落在中央时按规范化边距归入最近的侧边方位。
    fallback: tuple[tuple[float, DropZone], ...] = (
        ((dx_left + 0.5) / rect.width, "left"),
        ((dx_right + 0.5) / rect.width, "right"),
        ((dy_top + 0.5) / rect.height, "top"),
        ((dy_bottom + 0.5) / rect.height, "bottom"),
    )
    return min(fallback, key=lambda item: item[0])[1]


def preview_rect(target_rect: Rect, zone: DropZone) -> Rect:
    """计算停靠预览浮层的目标矩形区域。

    :param target_rect: 目标内容框或工作区矩形。
    :param zone: 停靠方位。
    :return: 预览高亮框矩形。
    """
    if zone == "center":
        return target_rect
    if zone == "left":
        return Rect(target_rect.x, target_rect.y, max(1, target_rect.width // 2), target_rect.height)
    if zone == "right":
        half = max(1, target_rect.width // 2)
        return Rect(target_rect.right - half, target_rect.y, half, target_rect.height)
    if zone == "top":
        return Rect(target_rect.x, target_rect.y, target_rect.width, max(1, target_rect.height // 2))
    if zone == "bottom":
        half = max(1, target_rect.height // 2)
        return Rect(target_rect.x, target_rect.bottom - half, target_rect.width, half)
    if zone == "root_left":
        span = max(3, min(target_rect.width - 1, round(target_rect.width * ROOT_DOCK_RATIO)))
        return Rect(target_rect.x, target_rect.y, span, target_rect.height)
    if zone == "root_right":
        span = max(3, min(target_rect.width - 1, round(target_rect.width * ROOT_DOCK_RATIO)))
        return Rect(target_rect.right - span, target_rect.y, span, target_rect.height)
    if zone == "root_top":
        span = max(3, min(target_rect.height - 1, round(target_rect.height * ROOT_DOCK_RATIO)))
        return Rect(target_rect.x, target_rect.y, target_rect.width, span)
    span = max(3, min(target_rect.height - 1, round(target_rect.height * ROOT_DOCK_RATIO)))
    return Rect(target_rect.x, target_rect.bottom - span, target_rect.width, span)


def serialize_tree(node: DockNode) -> dict[str, Any]:
    """将布局树序列化为可持久化保存的字典结构。"""
    if isinstance(node, DockLeaf):
        return {"type": "leaf", "pane": node.pane_id}
    payload: dict[str, Any] = {
        "type": "split",
        "id": node.split_id,
        "axis": node.axis,
        "ratio": round(float(node.ratio), 4),
        "first": serialize_tree(node.first),
        "second": serialize_tree(node.second),
    }
    if node.fixed_first > 0:
        payload["fixed_first"] = int(node.fixed_first)
    if node.fixed_second > 0:
        payload["fixed_second"] = int(node.fixed_second)
    return payload


def _parse_node(raw: Any, valid_ids: AbstractSet[str], seen: set[str]) -> DockNode | None:
    if not isinstance(raw, Mapping):
        return None
    kind = raw.get("type")
    if kind == "leaf":
        pane = raw.get("pane")
        if not isinstance(pane, str) or pane not in valid_ids or pane in seen:
            return None
        seen.add(pane)
        return DockLeaf(pane)
    if kind != "split":
        return None
    axis = raw.get("axis")
    split_id = raw.get("id")
    raw_ratio = raw.get("ratio")
    if axis not in ("x", "y") or not isinstance(split_id, str) or not split_id:
        return None
    if isinstance(raw_ratio, bool) or not isinstance(raw_ratio, (int, float)):
        return None
    first = _parse_node(raw.get("first"), valid_ids, seen)
    second = _parse_node(raw.get("second"), valid_ids, seen)
    if first is None or second is None:
        return None
    raw_ff = raw.get("fixed_first", 0)
    raw_fs = raw.get("fixed_second", 0)
    fixed_first = raw_ff if isinstance(raw_ff, int) and not isinstance(raw_ff, bool) and raw_ff > 0 else 0
    fixed_second = raw_fs if isinstance(raw_fs, int) and not isinstance(raw_fs, bool) and raw_fs > 0 else 0
    return DockSplit(
        split_id=split_id,
        axis=axis,
        ratio=_clamp_ratio(float(raw_ratio)),
        first=first,
        second=second,
        fixed_first=fixed_first,
        fixed_second=fixed_second,
    )


def deserialize_tree(
    raw: Any,
    valid_ids: AbstractSet[str],
    *,
    optional_ids: AbstractSet[str] = frozenset(),
) -> DockNode | None:
    """从持久化字典恢复布局树，结构不完整或缺少必需内容框时返回 ``None``。

    :param raw: 持久化读取的字典数据。
    :param valid_ids: 必需的内容框标识集合。
    :param optional_ids: 可选共存的外部内容框标识集合。
    :return: 校验通过的布局树根节点，无效时返回 ``None``。
    """
    if not valid_ids:
        return None
    required = set(valid_ids)
    allowed = required | set(optional_ids)
    seen: set[str] = set()
    parsed = _parse_node(raw, allowed, seen)
    if parsed is None or not required.issubset(seen) or not seen.issubset(allowed):
        return None
    return parsed
