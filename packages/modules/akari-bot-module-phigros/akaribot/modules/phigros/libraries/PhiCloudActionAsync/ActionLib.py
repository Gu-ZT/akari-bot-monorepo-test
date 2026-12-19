from copy import deepcopy
from io import BytesIO
from re import match
from typing import Any, Dict, List, Optional
from zipfile import ZipFile, ZIP_DEFLATED

from .AES import decrypt, encrypt
from .Structure import headGetStructure, getFileHead, Reader, Writer
from .logger import logger


DEFAULT_TIMEOUT = 30.0
"""单次 HTTP 请求默认最长等待 30 秒。

存档下载耗时可能超过 httpx 默认的 5 秒，因此设为 30 秒。
"""


def checkSessionToken(sessionToken: str, _raise: bool = True) -> bool:
    """检查 sessionToken 格式是否有效。

    :param sessionToken: 玩家的 sessionToken。
    :param _raise: 检测到格式无效时是否抛出异常，为 False 时返回 False，默认为 True。
    :return: sessionToken 格式是否有效。
    """
    if sessionToken == "" or sessionToken is None:
        if _raise:
            raise ValueError("sessionToken 为空。")

        else:
            return False

    elif len(sessionToken) != 25:
        if _raise:
            raise ValueError(f"sessionToken 长度错误，应为 25 位，而不是 {len(sessionToken)} 位：{sessionToken}")

        else:
            return False

    elif not match(r"^[0-9a-z]{25}$", sessionToken):
        if _raise:
            raise ValueError(f"sessionToken 不合法，应只有数字与小写字母：{sessionToken}")

        else:
            return False

    else:
        logger.debug(f"sessionToken 正确：{sessionToken}")
        return True


def unzipFile(zip_data: bytes, file_name: Optional[str] = None) -> Dict[str, bytes]:
    """读取压缩包并解压文件数据。

    :param zip_data: 压缩包数据。
    :param file_name: 指定解压的单个文件名，为 None 时解压全部文件。
    :return: 解压后的文件数据映射。
    """
    files_dict = {}
    with ZipFile(BytesIO(zip_data)) as zip_file:
        if file_name is not None:
            file_name_list = [i.filename for i in zip_file.filelist]
            if file_name in file_name_list:
                with zip_file.open(file_name) as file:
                    files_dict[file_name] = file.read()

            else:
                raise FileNotFoundError(f"无法在压缩包中找到文件：{file_name}")

        else:
            for file in zip_file.filelist:
                filename = file.filename
                logger.debug(f'解压 "{filename}" 文件')
                with zip_file.open(filename) as file:
                    files_dict[filename] = file.read()

    logger.debug("解压完毕。")
    return files_dict


def zipSave(files_dict: Dict[str, Any]) -> bytes:
    """创建存档压缩包。

    :param files_dict: 压缩包文件数据映射。
    :return: 压缩后的字节数据。
    """
    with BytesIO() as file:
        with ZipFile(file, "w", compression=ZIP_DEFLATED) as zip_file:
            for filename, filedata in files_dict.items():
                logger.debug(f'压缩 "{filename}" 文件')
                zip_file.writestr(filename, filedata)

        logger.debug("压缩完毕。")
        return file.getvalue()


def addDifficulty(record_data: dict, difficulty: Dict[str, list]) -> Dict[str, dict]:
    """为所有成绩添加谱面定数信息。

    :param record_data: gameRecord 或完整存档的反序列化数据。
    :param difficulty: 歌曲谱面定数数据。
    :return: 添加谱面定数信息后的数据。
    """
    diff_list = {"EZ": 0, "HD": 1, "IN": 2, "AT": 3, "Legacy": 4}

    # 支持单独传入 gameRecord 反序列化数据与传入完整存档反序列化数据 2 种场景。
    if record_data.get("gameRecord") is not None and isinstance(record_data["gameRecord"], dict):
        gameRecord = record_data["gameRecord"]

    else:
        gameRecord = record_data

    for songName, song in gameRecord.items():
        for diff in song.keys():
            try:
                record_diff: float = difficulty[songName][diff_list[diff]]

            except KeyError:
                record_diff: float = 0
                logger.warning(f'歌曲 "{songName}" 的 {diff} 定数不存在。')

            except IndexError:
                record_diff: float = 0
                logger.warning(f'歌曲 "{songName}" 可能存在旧谱记录。')

            gameRecord[songName][diff].update({"difficulty": record_diff})

    return record_data


def countRks(record_data: dict, difficulty: Dict[str, list], onlyCountRks: bool = False) -> Dict[str, dict]:
    """为反序列化后的 gameRecord 添加难度定数并计算等效 rks。

    :param record_data: gameRecord 或完整存档的反序列化数据。
    :param difficulty: 歌曲定数数据。
    :param onlyCountRks: 为 True 时仅计算等效 rks 并跳过谱面定数补充，默认为 False。
    :return: 处理后的反序列化数据。
    """
    if not onlyCountRks:
        record_data = addDifficulty(record_data, difficulty)

    if record_data.get("gameRecord") is not None and isinstance(record_data["gameRecord"], dict):
        gameRecord = record_data["gameRecord"]

    else:
        gameRecord = record_data

    for songName, song in gameRecord.items():
        for diff in song.keys():
            try:
                record_diff: float = gameRecord[songName][diff]["difficulty"]
                acc = gameRecord[songName][diff]["acc"]
                if acc > 70:
                    rks = (((acc - 55) / 45) ** 2) * record_diff

                else:
                    rks = 0.0

            except KeyError:
                rks: float = 0
                logger.warning(f'歌曲 "{songName}" 的 {diff} 定数不存在。')

            gameRecord[songName][diff].update({"rks": rks})

    return record_data


def getBest(record_data: dict, phi_count: int = 3, best_count: int = 27) -> Dict[str, List[dict]]:
    """获取 best 成绩列表。

    :param record_data: gameRecord 或完整存档的反序列化数据。
    :param phi_count: 返回 phi 榜的成绩数量，默认为 3。
    :param best_count: 返回 best 榜的成绩数量，默认为 27。
    :return: 包含 phi 与 best 成绩列表的字典。
    """
    all_record = []

    if record_data.get("gameRecord") is not None and isinstance(record_data["gameRecord"], dict):
        gameRecord = record_data["gameRecord"]

    else:
        gameRecord = record_data

    # 深拷贝成绩数据字典，避免排序操作影响原始数据。
    record = deepcopy(gameRecord)

    for song in record.items():
        for song_record in song[1].items():
            song_record[1]["name"] = song[0]

            song_record[1]["level"] = song_record[0]
            all_record.append(song_record[1])

    all_record.sort(key=lambda x: x["rks"], reverse=True)
    try:
        phi_list = list(filter(lambda x: x["score"] == 1000000, all_record))[:phi_count]

    except ValueError:
        logger.warning("记录中不存在 AP 成绩。")
        phi_list = []

    for p in phi_list:
        all_record.remove(p)

    return {"phi": phi_list, "best": all_record[:best_count]}


def getB19(records: dict) -> List[dict]:
    """获取 B19 成绩列表（已弃用，请改用 getB30()）。

    :param records: gameRecord 或完整存档的反序列化数据。
    :return: B19 成绩列表。
    """
    best_dict = getBest(records, 1, 19)
    phi, best = best_dict["phi"], best_dict["best"]

    phi.extend(best)
    return phi  # B19 实际包含前 20 项成绩记录（P1 与 B19）。


def getB30(records: dict):
    """获取 B30 成绩列表。

    :param records: gameRecord 或完整存档的反序列化数据。
    :return: B30 成绩列表。
    """
    best_dict = getBest(records, 3, 27)
    phi, best = best_dict["phi"], best_dict["best"]

    phi.extend(best)
    return phi


def decryptSave(save_dict: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """反序列化存档原始数据。

    :param save_dict: 存档原始数据映射。
    :return: 存档反序列化数据映射。
    """
    file_head = {}
    # 文件头标识位于每个存档文件的第 1 字节。
    for key, value in save_dict.items():
        file_head[key] = value[0].to_bytes()

    structure_list = headGetStructure(file_head)

    for key, value in save_dict.items():
        save_dict[key] = decrypt(value[1:])

        reader = Reader(save_dict[key])
        save_dict[key] = reader.parseStructure(structure_list[key])

    return save_dict


def encryptSave(save_dict: Dict[str, Any]):
    """序列化存档数据。

    :param save_dict: 存档反序列化数据映射。
    :return: 存档序列化字节映射。
    """
    file_head = getFileHead(save_dict)
    structure_list = headGetStructure(file_head)

    for key, value in save_dict.items():
        reader = Writer()
        value = reader.buildStructure(structure_list[key], save_dict[key])

        save_dict[key] = file_head[key] + encrypt(bytes(value))

    return save_dict


def parseSaveDict(save_data: bytes):
    """将存档压缩包反序列化为字典数据。

    :param save_data: 存档压缩包字节数据。
    :return: 存档反序列化数据映射。
    """
    return decryptSave(unzipFile(save_data))


def buildSaveDict(save_dict: Dict[str, dict]):
    """将存档字典数据序列化为压缩包字节数据。

    :param save_dict: 存档反序列化数据映射。
    :return: 存档压缩包字节数据。
    """
    return zipSave(encryptSave(save_dict))
