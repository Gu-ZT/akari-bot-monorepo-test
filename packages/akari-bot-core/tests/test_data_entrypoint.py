"""`data` 入口的单元测试。

入口仅按主键读写，表名与列名仅识别已注册模型声明过的标识。未知表、未知列、缺少必填字段与修改主键列均
必须在入口层拒绝，输入参数错误一律以退出码 2 返回。

此外在 SQLite 上执行一次最小往返读写，覆盖新建、读取、修改、删除与重复删除，并核对读回的值是否可安全
序列化为 JSON。
"""

import asyncio
import io
import json
import os
import time
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tortoise import Tortoise

from akaribot.core.database import close_db, init_db
from akaribot.core.database import link as db_link_module
from akaribot.core.database import local as db_local_module
from akaribot.core.entrypoints import data
from akaribot.testing import Tester, func_case

TABLE = "module_status"
# 多列修改的测试用例需要包含 2 列以上常规数据列的数据表。
WIDE_TABLE = "module_wiki_bot_account_list"
PROBE_KEY = "probe-entry"
_SCHEMA_TEMPLATE: tuple[bytes, bytes] | None = None


@contextmanager
def _temp_instance():
    # 数据库连接在 `init_db()` 时读取模块级变量，因此将 2 处连接均指向临时目录，
    # 确保用例绝不访问仓库实例的数据库。
    with TemporaryDirectory(prefix="akari-data-") as raw:
        root = Path(raw)
        (root / "database").mkdir(parents=True, exist_ok=True)
        with (
            patch.object(db_link_module, "db_link", f"sqlite://{(root / 'database' / 'save.db').as_posix()}"),
            patch.object(db_local_module, "DB_LINK", f"sqlite://{(root / 'database' / 'local.db').as_posix()}"),
        ):
            yield root


def _run(args: list[str]) -> tuple[int, object]:
    stdout = io.StringIO()
    with redirect_stdout(stdout):
        code = data.main(args)
    text = stdout.getvalue().strip()
    return code, json.loads(text) if text else None


async def _call(*args: str) -> tuple[int, object]:
    # 入口内部使用 `asyncio.run()`，而用例运行在事件循环中，因此交由无事件循环的线程执行。
    return await asyncio.to_thread(_run, list(args))


async def _create_schema() -> None:
    # 缓存首次生成的空数据库模板字节，后续用例直接写入文件，避免反复创建数据表。
    global _SCHEMA_TEMPLATE
    save_path = Path(db_link_module.db_link.removeprefix("sqlite://"))
    local_path = Path(db_local_module.DB_LINK.removeprefix("sqlite://"))
    if _SCHEMA_TEMPLATE is not None:
        save_bytes, local_bytes = _SCHEMA_TEMPLATE
        save_path.write_bytes(save_bytes)
        if local_bytes:
            local_path.write_bytes(local_bytes)
        return
    await init_db(generate_schemas=False)
    try:
        await Tortoise.get_connection("default").execute_script(
            "PRAGMA synchronous = OFF; PRAGMA journal_mode = MEMORY;"
        )
        await Tortoise.generate_schemas(safe=True)
    finally:
        await close_db()
    _SCHEMA_TEMPLATE = (
        save_path.read_bytes(),
        local_path.read_bytes() if local_path.is_file() else b"",
    )


def _error(payload: object) -> str:
    return str(payload.get("error") or "") if isinstance(payload, dict) else ""


async def _test_unknown_table_is_rejected():
    with _temp_instance():
        code, payload = await _call("rows", "no_such_table", "--limit", "1")
    return code == 2 and "no_such_table" in _error(payload)


async def _test_unknown_column_is_rejected():
    with _temp_instance():
        code, payload = await _call("set", TABLE, "--key", "dice", "--set", "no_such_column=1")
        order_code, order_payload = await _call("rows", TABLE, "--order-by", "no_such_column")
        filter_code, filter_payload = await _call("rows", TABLE, "--filter", "no_such_column=1")
    return (
        code == 2
        and "no_such_column" in _error(payload)
        and order_code == 2
        and "no_such_column" in _error(order_payload)
        and filter_code == 2
        and "no_such_column" in _error(filter_payload)
    )


async def _test_missing_required_field_is_rejected():
    with _temp_instance():
        code, payload = await _call("insert", TABLE, "--set", "load=true")
    return code == 2 and "module_name" in _error(payload)


async def _test_primary_key_cannot_be_changed():
    with _temp_instance():
        code, payload = await _call("set", TABLE, "--key", "dice", "--set", "module_name=other")
    return code == 2 and "module_name" in _error(payload)


async def _test_unparsable_value_is_rejected():
    with _temp_instance():
        code, payload = await _call("insert", TABLE, "--set", "module_name=x", "--set", "load=maybe")
    return code == 2 and "load" in _error(payload)


async def _test_negative_paging_is_rejected():
    with _temp_instance():
        limit_code, _ = await _call("rows", TABLE, "--limit", "-1")
        offset_code, _ = await _call("rows", TABLE, "--offset", "-5")
    return limit_code == 2 and offset_code == 2


async def _test_missing_key_is_rejected():
    with _temp_instance():
        await _create_schema()
        code, payload = await _call("set", TABLE, "--key", "absent", "--set", "load=true")
        delete_code, delete_payload = await _call("delete", TABLE, "--key", "absent")
    return code == 2 and delete_code == 2 and "absent" in _error(payload) and "absent" in _error(delete_payload)


async def _test_multi_column_set_is_one_update():
    with _temp_instance():
        await _create_schema()
        await _call(
            "insert",
            WIDE_TABLE,
            "--set",
            f"api_link={PROBE_KEY}",
            "--set",
            "bot_account=old",
            "--set",
            "bot_password=secret",
        )
        code, updated = await _call(
            "set", WIDE_TABLE, "--key", PROBE_KEY, "--set", "bot_account=new", "--set", "bot_password=rotated"
        )
        _, page = await _call("rows", WIDE_TABLE, "--filter", f"api_link={PROBE_KEY}")
        rows = page.get("rows") if isinstance(page, dict) else None
    return (
        code == 0
        and updated.get("updated") == 1
        and updated.get("columns") == ["bot_account", "bot_password"]
        and rows == [{"api_link": PROBE_KEY, "bot_account": "new", "bot_password": "rotated"}]
    )


async def _test_multi_column_set_rejects_before_writing():
    # 多列中存在无效取值时整行保持不变，
    # 仅当类型转换全部通过后才提交 UPDATE，避免残留部分修改的记录。
    with _temp_instance():
        await _create_schema()
        await _call(
            "insert",
            WIDE_TABLE,
            "--set",
            f"api_link={PROBE_KEY}",
            "--set",
            "bot_account=old",
            "--set",
            "bot_password=secret",
        )
        code, payload = await _call(
            "set", WIDE_TABLE, "--key", PROBE_KEY, "--set", "bot_account=changed", "--set", "no_such_column=1"
        )
        _, page = await _call("rows", WIDE_TABLE, "--filter", f"api_link={PROBE_KEY}")
        rows = page.get("rows") if isinstance(page, dict) else None
    return (
        code == 2
        and "no_such_column" in _error(payload)
        and rows == [{"api_link": PROBE_KEY, "bot_account": "old", "bot_password": "secret"}]
    )


async def _test_set_without_assignment_is_rejected():
    with _temp_instance():
        code, payload = await _call("set", TABLE, "--key", "dice")
    return code == 2 and "set" in _error(payload)


async def _test_sqlite_round_trip():
    with _temp_instance():
        await _create_schema()
        insert_code, inserted = await _call("insert", TABLE, "--set", f"module_name={PROBE_KEY}", "--set", "load=yes")
        read_code, page = await _call("rows", TABLE, "--filter", f"module_name={PROBE_KEY}")
        set_code, updated = await _call("set", TABLE, "--key", PROBE_KEY, "--set", "load=false")
        _, after = await _call("rows", TABLE, "--filter", f"module_name={PROBE_KEY}")
        delete_code, deleted = await _call("delete", TABLE, "--key", PROBE_KEY)
        repeat_code, _ = await _call("delete", TABLE, "--key", PROBE_KEY)
    return (
        insert_code == 0
        and inserted.get("inserted") == 1
        and inserted.get("key") == PROBE_KEY
        and read_code == 0
        and page.get("total") == 1
        and page.get("rows") == [{"module_name": PROBE_KEY, "load": True}]
        and set_code == 0
        and updated.get("updated") == 1
        and after.get("rows") == [{"module_name": PROBE_KEY, "load": False}]
        and delete_code == 0
        and deleted.get("deleted") == 1
        and repeat_code == 2
    )


async def _seed_rows(names: list[str]) -> None:
    # 分页与筛选功能需要可控的测试数据，因此直接创建测试数据行，避免逐次发起子进程调用。
    await init_db(generate_schemas=False)
    try:
        await Tortoise.get_connection("default").execute_script(
            "PRAGMA synchronous = OFF; PRAGMA journal_mode = MEMORY;"
        )
        from akaribot.core.database.models import ModuleStatus

        await ModuleStatus.bulk_create([ModuleStatus(module_name=name, load=name.endswith("0")) for name in names])
    finally:
        await close_db()


async def _test_filters_narrow_and_page():
    # 条件与分页均在 core 中统一处理，界面仅传递条件，条数按筛选后计算，`offset` 仅影响当前页。
    with _temp_instance():
        await _create_schema()
        await _seed_rows([f"mod-{index:03d}" for index in range(120)])
        _, all_rows = await _call("rows", TABLE, "--limit", "5", "--order-by", "module_name:asc")
        _, filtered = await _call(
            "rows", TABLE, "--filter", "load=true", "--limit", "5", "--order-by", "module_name:asc"
        )
        _, paged = await _call("rows", TABLE, "--limit", "5", "--offset", "100", "--order-by", "module_name:asc")
    names = [row["module_name"] for row in all_rows["rows"]]
    filtered_names = [row["module_name"] for row in filtered["rows"]]
    paged_names = [row["module_name"] for row in paged["rows"]]
    return (
        all_rows["total"] == 120
        and names == ["mod-000", "mod-001", "mod-002", "mod-003", "mod-004"]
        and all_rows["offset"] == 0
        and all_rows["limit"] == 5
        and filtered["total"] == 12
        and filtered_names == ["mod-000", "mod-010", "mod-020", "mod-030", "mod-040"]
        and paged["offset"] == 100
        and len(paged_names) == 5
        and paged_names[0] == "mod-100"
    )


async def _test_no_count_skips_total():
    # 在大型数据表上 COUNT 会触发全表扫描，因此翻页可以仅获取当前页，`total` 返回 `null`，由调用方沿用上一次的条数。
    with _temp_instance():
        await _create_schema()
        await _seed_rows([f"mod-{index:03d}" for index in range(30)])
        _, counted = await _call("rows", TABLE, "--limit", "5")
        _, uncounted = await _call("rows", TABLE, "--limit", "5", "--offset", "5", "--no-count")
    return (
        counted["total"] == 30
        and counted["counted"] is True
        and uncounted["total"] is None
        and uncounted["counted"] is False
        and len(uncounted["rows"]) == 5
        and uncounted["offset"] == 5
    )


async def _test_condition_operators():
    with _temp_instance():
        await _create_schema()
        await _seed_rows([f"mod-{index:03d}" for index in range(20)])
        _, exact = await _call("rows", TABLE, "--filter", "module_name=mod-005")
        _, prefix = await _call("rows", TABLE, "--filter", "module_name^mod-01", "--limit", "50")
        _, suffix = await _call("rows", TABLE, "--filter", "module_name$5", "--order-by", "module_name:asc")
        _, contains = await _call("rows", TABLE, "--filter", "module_name~005")
        _, negated = await _call("rows", TABLE, "--filter", "module_name!~mod-", "--limit", "50")
        _, empty = await _call("rows", TABLE, "--filter", "module_name=null")
        _, not_empty = await _call("rows", TABLE, "--filter", "module_name")
        _, combined = await _call("rows", TABLE, "--filter", "load=true", "--filter", "module_name~mod-01")
    return (
        exact["total"] == 1
        and prefix["total"] == 10
        and suffix["total"] == 2
        and [row["module_name"] for row in suffix["rows"]] == ["mod-005", "mod-015"]
        and contains["total"] == 1
        and negated["total"] == 0
        and empty["total"] == 0
        and not_empty["total"] == 20
        # 测试数据中仅以 0 结尾的记录 `load` 为 `true`，因此同时满足 `load=true` 与包含 `mod-01` 的记录仅有 `mod-010`。
        and combined["total"] == 1
    )


async def _test_search_scans_text_columns():
    with _temp_instance():
        await _create_schema()
        await _seed_rows(["dice", "wiki", "wikilog"])
        _, found = await _call("rows", TABLE, "--search", "wiki", "--limit", "50")
        _, case_insensitive = await _call("rows", TABLE, "--search", "DICE")
        _, mixed = await _call("rows", TABLE, "--search", "wiki", "--filter", "load=false")
    names = sorted(row["module_name"] for row in found["rows"])
    # 被搜索的 3 行 `load` 均为 `false`，因此与 `load=false` 取交集的条数保持不变。
    return (
        found["total"] == 2 and names == ["wiki", "wikilog"] and case_insensitive["total"] == 1 and mixed["total"] == 2
    )


async def _test_bad_conditions_are_rejected():
    with _temp_instance():
        await _create_schema()
        unknown_code, unknown = await _call("rows", TABLE, "--filter", "no_such=1")
        text_code, text_op = await _call("rows", TABLE, "--filter", "load~true")
        empty_code, empty = await _call("rows", TABLE, "--filter", "   ")
        # 空白搜索词按照“未提供”处理，界面清空搜索框后无需区分空字符串与默认值。
        blank_code, blank = await _call("rows", TABLE, "--search", "   ")
    return (
        unknown_code == 2
        and "不存在列" in _error(unknown)
        and text_code == 2
        and "不支持包含" in _error(text_op)
        and empty_code == 2
        and "不能为空" in _error(empty)
        and blank_code == 0
        and blank.get("search") == "   "
    )


async def _test_tables_payload_shape():
    with _temp_instance():
        # 尚未创建数据表时同样返回清单，其中行数为 `None`。
        empty_code, empty_payload = await _call("tables", "--json")
        await _create_schema()
        code, payload = await _call("tables", "--json")
    if code != 0 or not isinstance(payload, list) or not isinstance(empty_payload, list):
        return False
    missing = next((item for item in empty_payload if item.get("table") == TABLE), None)
    found = next((item for item in payload if item.get("table") == TABLE), None)
    if not isinstance(found, dict) or not isinstance(missing, dict):
        return False
    columns = {column["name"]: column for column in found.get("columns") or []}
    return (
        empty_code == 0
        and missing.get("rows") is None
        and found.get("model") == "ModuleStatus"
        and found.get("rows") == 0
        and columns["module_name"]["pk"] is True
        and columns["load"]["pk"] is False
        and columns["load"]["null"] is False
        and columns["load"]["type"] == "BooleanField"
    )


async def _test_values_are_json_safe():
    with _temp_instance():
        await _create_schema()
        code, _ = await _call(
            "insert",
            "analytics_data",
            "--set",
            "module_name=probe",
            "--set",
            "module_type=entry",
            "--set",
            "target_id=target",
            "--set",
            "command=probe",
            "--set",
            "timestamp=2026-01-02T03:04:05",
        )
        _, page = await _call("rows", "analytics_data", "--filter", "module_name=probe")
    rows = page.get("rows") or []
    if code != 0 or len(rows) != 1:
        return False
    timestamp = rows[0].get("timestamp")
    return isinstance(timestamp, str) and timestamp.startswith("2026-01-02T03:04:05")


async def _test_plain_output_is_json():
    with _temp_instance():
        await _create_schema()
        await _call("insert", TABLE, "--set", f"module_name={PROBE_KEY}", "--set", "load=true")
        plain_code, plain = await _call("rows", TABLE, "--filter", f"module_name={PROBE_KEY}")
        json_code, as_json = await _call("rows", TABLE, "--filter", f"module_name={PROBE_KEY}", "--json")
        await _call("delete", TABLE, "--key", PROBE_KEY)
    return plain_code == 0 and json_code == 0 and plain == as_json


async def _test_worker_multi_round_crud_and_error_recovery():
    with _temp_instance():
        await _create_schema()
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        reader_in = os.fdopen(in_r, "r", encoding="utf-8")
        writer_in = os.fdopen(in_w, "w", encoding="utf-8")
        reader_out = os.fdopen(out_r, "r", encoding="utf-8")
        writer_out = os.fdopen(out_w, "w", encoding="utf-8")

        async def _readline() -> dict:
            raw = await asyncio.to_thread(reader_out.readline)
            return json.loads(raw)

        async def _send(line: str) -> dict:
            writer_in.write(line + "\n")
            writer_in.flush()
            return await _readline()

        worker_task = asyncio.create_task(data._run_worker(idle_timeout=5.0, stdin=reader_in, stdout=writer_out))
        try:
            ready = await _readline()
            ping = await _send(json.dumps({"id": "1", "op": "ping"}))
            tables = await _send(json.dumps({"id": "2", "op": "tables"}))
            inserted = await _send(
                json.dumps(
                    {
                        "id": "3",
                        "op": "insert",
                        "args": {"table": TABLE, "assignments": [f"module_name={PROBE_KEY}", "load=yes"]},
                    }
                )
            )
            page = await _send(
                json.dumps(
                    {
                        "id": "4",
                        "op": "rows",
                        "args": {"table": TABLE, "filters": [f"module_name={PROBE_KEY}"], "count": True},
                    }
                )
            )
            updated = await _send(
                json.dumps(
                    {
                        "id": "5",
                        "op": "set",
                        "args": {"table": TABLE, "key": PROBE_KEY, "values": {"load": "false"}},
                    }
                )
            )
            after = await _send(
                json.dumps(
                    {
                        "id": "6",
                        "op": "rows",
                        "args": {"table": TABLE, "filters": [f"module_name={PROBE_KEY}"], "count": False},
                    }
                )
            )
            bad_json = await _send("{not-json")
            bad_table = await _send(json.dumps({"id": "7", "op": "rows", "args": {"table": "no_such_table"}}))
            bad_op = await _send(json.dumps({"id": "8", "op": "unknown_op"}))
            deleted = await _send(json.dumps({"id": "9", "op": "delete", "args": {"table": TABLE, "key": PROBE_KEY}}))
            alive = await _send(json.dumps({"id": "10", "op": "ping"}))
            shut = await _send(json.dumps({"id": "11", "op": "shutdown"}))
            await asyncio.wait_for(worker_task, timeout=5.0)
        finally:
            if not worker_task.done():
                worker_task.cancel()
            for handle in (writer_in, reader_in, writer_out, reader_out):
                handle.close()

    return (
        ready == {"type": "ready"}
        and ping == {"id": "1", "ok": True, "data": {"pong": True}}
        and tables["ok"] is True
        and any(item.get("table") == TABLE for item in tables["data"])
        and inserted == {"id": "3", "ok": True, "data": {"table": TABLE, "inserted": 1, "key": PROBE_KEY}}
        and page["ok"] is True
        and page["data"]["total"] == 1
        and page["data"]["rows"] == [{"module_name": PROBE_KEY, "load": True}]
        and updated["ok"] is True
        and updated["data"]["updated"] == 1
        and after["ok"] is True
        and after["data"]["total"] is None
        and after["data"]["rows"] == [{"module_name": PROBE_KEY, "load": False}]
        and bad_json["ok"] is False
        and bad_json["code"] == 2
        and bad_table["id"] == "7"
        and bad_table["ok"] is False
        and "no_such_table" in bad_table["error"]
        and bad_op["id"] == "8"
        and bad_op["ok"] is False
        and deleted == {"id": "9", "ok": True, "data": {"table": TABLE, "key": PROBE_KEY, "deleted": 1}}
        and alive == {"id": "10", "ok": True, "data": {"pong": True}}
        and shut == {"id": "11", "ok": True, "data": {"shutdown": True}}
    )


async def _test_worker_exits_on_eof_and_idle_timeout():
    with _temp_instance():
        await _create_schema()

        # 验证输入流到达末尾（EOF）时正常退出。
        eof_out = io.StringIO()
        await asyncio.wait_for(
            data._run_worker(idle_timeout=5.0, stdin=io.StringIO('{"id":"1","op":"ping"}\n'), stdout=eof_out),
            timeout=5.0,
        )
        eof_lines = [json.loads(line) for line in eof_out.getvalue().splitlines() if line.strip()]

        # 验证闲置超时自动退出且不阻塞。
        in_r, in_w = os.pipe()
        reader_in = os.fdopen(in_r, "r", encoding="utf-8")
        writer_in = os.fdopen(in_w, "w", encoding="utf-8")
        idle_out = io.StringIO()
        t0 = time.perf_counter()
        try:
            await asyncio.wait_for(
                data._run_worker(idle_timeout=0.05, stdin=reader_in, stdout=idle_out),
                timeout=3.0,
            )
            idle_elapsed = time.perf_counter() - t0
        finally:
            writer_in.close()
            reader_in.close()
        idle_lines = [json.loads(line) for line in idle_out.getvalue().splitlines() if line.strip()]

        neg_code, neg_payload = await _call("worker", "--idle-timeout", "-1")

    return (
        eof_lines == [{"type": "ready"}, {"id": "1", "ok": True, "data": {"pong": True}}]
        and idle_lines == [{"type": "ready"}]
        and idle_elapsed < 2.0
        and neg_code == 2
        and "idle_timeout" in _error(neg_payload)
    )


@func_case
async def test_data_entrypoint(tester: Tester):
    """core.entrypoints.data 数据浏览与写入入口测试"""
    await tester.test(_test_unknown_table_is_rejected, "未知表名被拒绝")
    await tester.test(_test_unknown_column_is_rejected, "未知列名被拒绝")
    await tester.test(_test_missing_required_field_is_rejected, "缺少必填字段被拒绝")
    await tester.test(_test_primary_key_cannot_be_changed, "主键列不可修改")
    await tester.test(_test_unparsable_value_is_rejected, "值无法按列类型解析时被拒绝")
    await tester.test(_test_negative_paging_is_rejected, "负分页参数被拒绝")
    await tester.test(_test_missing_key_is_rejected, "主键不存在时被拒绝")
    await tester.test(_test_multi_column_set_is_one_update, "单次修改多列并读取校验")
    await tester.test(_test_multi_column_set_rejects_before_writing, "任一取值无效时整行保持原样")
    await tester.test(_test_set_without_assignment_is_rejected, "缺少列赋值被拒绝")
    await tester.test(_test_sqlite_round_trip, "SQLite 基本读写流程")
    await tester.test(_test_filters_narrow_and_page, "筛选与分页按条件重新统计总数")
    await tester.test(_test_no_count_skips_total, "指定 --no-count 时总数返回 null")
    await tester.test(_test_condition_operators, "筛选运算符覆盖等值、前后缀、包含、取反与空值检查")
    await tester.test(_test_search_scans_text_columns, "全表搜索扫描文本列且不区分大小写")
    await tester.test(_test_bad_conditions_are_rejected, "无效条件在入口层被拒绝")
    await tester.test(_test_tables_payload_shape, "表清单返回数据结构")
    await tester.test(_test_values_are_json_safe, "时间值以 ISO 文本返回")
    await tester.test(_test_plain_output_is_json, "默认输出与 --json 一致")
    await tester.test(_test_worker_multi_round_crud_and_error_recovery, "工作进程多轮读写复用与异常恢复")
    await tester.test(_test_worker_exits_on_eof_and_idle_timeout, "工作进程遇 EOF 与闲置超时正常退出")
    return tester
