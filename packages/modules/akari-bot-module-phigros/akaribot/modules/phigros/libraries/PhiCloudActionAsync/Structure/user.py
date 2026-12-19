from .DataType import Byte, String


class user01:
    file_head = b"\x01"

    showPlayerId: Byte
    """右上角展示用户 ID。"""

    selfIntro: String
    """自我介绍。"""

    avatar: String
    """头像。"""

    background: String
    """背景曲目封面。"""
