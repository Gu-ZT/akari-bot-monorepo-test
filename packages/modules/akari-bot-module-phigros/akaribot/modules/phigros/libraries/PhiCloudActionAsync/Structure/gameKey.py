from typing import Annotated

from .DataType import GameKey, Bits, Byte


class gameKey03:
    """版本号 ≥ 3.9.0。"""

    file_head = b"\x03"

    keyList: GameKey
    """游戏中所有 key 的状态值。

    - type：状态标志，依次对应收藏品阅读、单曲解锁、收藏品、背景与头像。
    - flag：与收藏品碎片收集有关的标记，长度与 type 中 1 的数量一致，每位值相同且默认为 1。
    """

    lanotaReadKeys: Annotated[str, Bits[6]]
    """Lanota 收藏品阅读进度（解锁倒霉蛋与船的 AT）。"""

    camelliaReadKey: Bits
    """极星卫收藏品阅读进度（解锁 S.A.T.E.L.L.I.T.E. 的 AT）。"""

    sideStory4BeginReadKey: Byte
    """支线 4 解锁标记。"""

    oldScoreClearedV390: Byte
    """是否已清除改谱之前的成绩（为 0 时会清除）。"""


class gameKey02:
    """版本号 < 3.9.0。"""

    file_head = b"\x02"

    keyList: GameKey

    lanotaReadKeys: Annotated[str, Bits[6]]
    """Lanota 收藏品阅读进度（解锁倒霉蛋与船的 AT）。"""

    camelliaReadKey: Bits
    """极星卫收藏品阅读进度（解锁 S.A.T.E.L.L.I.T.E. 的 AT）。"""
