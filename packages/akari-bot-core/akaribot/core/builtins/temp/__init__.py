"""临时存储模块，用于在会话生命周期内存储临时数据。"""


class Temp:
    """临时存储类，提供全局字典用于在会话或消息处理期间保存临时数据。

    数据仅保存在内存中，程序重启后清空。

    示例：

    ```python
    Temp.data['key'] = 'value'
    value = Temp.data['key']
    ```
    """

    data = {}


__all__ = ["Temp"]
