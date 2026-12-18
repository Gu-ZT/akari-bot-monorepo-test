"""实例数据浏览与按主键写入入口。

供 CLI 的 ``db`` 子命令与 TUI 的数据库页以子进程调用，通过读取 ``AKARI_INSTANCE_DIR`` 确定实例。
表与列仅接受 Tortoise 已注册模型声明的标识，拒绝原始 SQL 或任意表名。
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys
import threading
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

DEFAULT_LIMIT = 20
MAX_LIMIT = 200
DEFAULT_IDLE_TIMEOUT = 60.0

_INT_FIELDS = frozenset({"IntField", "BigIntField", "SmallIntField"})
_TRUE_WORDS = frozenset({"true", "1", "yes", "y", "on"})
_FALSE_WORDS = frozenset({"false", "0", "no", "n", "off"})
# 仅文本列支持包含匹配与前后缀匹配，其余类型仅支持等值与大小比较。
_TEXT_FIELDS = frozenset({"CharField", "TextField"})
_NULL_WORDS = frozenset({"null", "none"})
# 运算符按长度降序排列，确保双字符运算符优先匹配，避免不等号与取反包含符被拆分为单字符运算符。
_CONDITION_OPERATORS = ("!=", ">=", "<=", "!~", "~", "^", "$", "=", ">", "<")
_COMPARISON_LOOKUPS = {"=": "exact", "!=": "exact", ">": "gt", ">=": "gte", "<": "lt", "<=": "lte"}
_TEXT_LOOKUPS = {"~": "icontains", "!~": "icontains", "^": "istartswith", "$": "iendswith"}


class DataError(RuntimeError):
    """输入参数错误，包括未知表或列、缺少必填字段、主键不存在或值无法按列类型转换。"""


def _q_expr():
    from tortoise.expressions import Q

    return Q


def _db_lifecycle():
    from akaribot.core.database import close_db, init_db

    return init_db, close_db


def _registered_tables() -> list[tuple[str, Any]]:
    from tortoise import Tortoise

    found: dict[str, Any] = {}
    for models in Tortoise.apps.values():
        for model in models.values():
            found.setdefault(model._meta.db_table, model)
    return sorted(found.items())


def _fields(model: Any) -> dict[str, Any]:
    meta = model._meta
    return {name: meta.fields_map[name] for name in meta.fields_db_projection if name in meta.fields_map}


def _pk_name(model: Any) -> str:
    return str(model._meta.pk_attr)


def _table_or_fail(name: str) -> tuple[str, Any]:
    for table, model in _registered_tables():
        if table == name:
            return table, model
    raise DataError(f"未注册的表 {name!r}；请先执行 tables 查看可用表。")


def _column_or_fail(fields: Mapping[str, Any], table: str, name: str) -> Any:
    field = fields.get(name)
    if field is None:
        declared = ", ".join(fields) or "-"
        raise DataError(f"表 {table} 没有列 {name!r}；该表声明的列为：{declared}。")
    return field


def _table_owners() -> dict[str, str]:
    from akaribot.core.registry import PackageRegistry

    try:
        PackageRegistry.discover()
        entries = list(PackageRegistry.modules().values()) + list(PackageRegistry.adapters().values())
    except Exception:  # noqa: BLE001 - 清单读取失败仅使 package 一栏为空，继续保留浏览功能。
        return {}
    owners: dict[str, str] = {}
    for entry in entries:
        dist = entry.dist_name or f"akari-bot-{entry.kind}-{entry.name}"
        for table in entry.manifest.owned_tables:
            owners.setdefault(str(table), dist)
    return owners


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, bytes | bytearray | memoryview):
        return bytes(value).hex()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [_json_safe(item) for item in value]
    return str(value)


def _default_text(value: Any) -> Any:
    # 可调用默认值（uuid4、list 等）的生成结果必须在运行时确定，此处使用 null 表示由模型自行生成。
    return None if callable(value) else _json_safe(value)


def _is_required(field: Any) -> bool:
    if field.null or field.generated or field.default is not None:
        return False
    return not (getattr(field, "auto_now", False) or getattr(field, "auto_now_add", False))


def _coerce_bool(text: str) -> bool:
    lowered = text.strip().casefold()
    if lowered in _TRUE_WORDS:
        return True
    if lowered in _FALSE_WORDS:
        return False
    raise ValueError(f"布尔取值应为 true 或 false，实际为 {text!r}")


def _coerce(field: Any, text: str, *, table: str, column: str) -> Any:
    kind = type(field).__name__
    try:
        if kind in _INT_FIELDS:
            return int(text)
        if kind == "FloatField":
            return float(text)
        if kind == "DecimalField":
            return Decimal(text)
        if kind == "BooleanField":
            return _coerce_bool(text)
        if kind == "DatetimeField":
            return dt.datetime.fromisoformat(text)
        if kind == "DateField":
            return dt.date.fromisoformat(text)
        if kind == "TimeField":
            return dt.time.fromisoformat(text)
        if kind == "UUIDField":
            return UUID(text)
        if kind == "JSONField":
            return json.loads(text)
        if kind == "BinaryField":
            return bytes.fromhex(text)
    except (ValueError, TypeError, InvalidOperation) as exc:
        raise DataError(f"表 {table} 的列 {column} 无法按 {kind} 解析 {text!r}：{exc}") from exc
    return text


def _parse_assignment(raw: str, *, table: str) -> tuple[str, str]:
    column, separator, value = raw.partition("=")
    column = column.strip()
    if not separator or not column:
        raise DataError(f"表 {table} 的赋值 {raw!r} 不是 <列>=<值> 形式。")
    return column, value


def _split_condition(raw: str, *, table: str) -> tuple[str, str, str]:
    text = raw.strip()
    if not text:
        raise DataError(f"表 {table} 的筛选条件不能为空。")
    for operator in _CONDITION_OPERATORS:
        column, found, value = text.partition(operator)
        if found:
            column = column.strip()
            if not column:
                raise DataError(f"表 {table} 的筛选条件 {raw!r} 缺少列名。")
            return column, operator, value
    # 仅提供列名时按“该列非空”解析，比默认视为等值空字符串更符合预期。
    return text, "!=", "null"


def _condition_query(fields: Mapping[str, Any], table: str, raw: str) -> Any:
    q_expr = _q_expr()

    column, operator, value = _split_condition(raw, table=table)
    field = _column_or_fail(fields, table, column)
    kind = type(field).__name__
    if operator in _COMPARISON_LOOKUPS and value.strip().casefold() in _NULL_WORDS:
        empty = q_expr(**{f"{column}__isnull": True})
        return empty if operator == "=" else ~empty
    if operator in _TEXT_LOOKUPS and kind not in _TEXT_FIELDS:
        raise DataError(f"表 {table} 的列 {column} 是 {kind}，不支持包含或前后缀匹配；改用 =、!= 或大小比较。")
    coerced = _coerce(field, value, table=table, column=column)
    # Tortoise 的等值筛选直接使用列名，跳过拼接 `__exact` 后缀。
    lookup = _COMPARISON_LOOKUPS[operator] if operator in _COMPARISON_LOOKUPS else _TEXT_LOOKUPS[operator]
    key = column if lookup == "exact" else f"{column}__{lookup}"
    condition = q_expr(**{key: coerced})
    return ~condition if operator.startswith("!") else condition


def _search_query(fields: Mapping[str, Any], table: str, keyword: str) -> Any:
    q_expr = _q_expr()

    text = keyword.strip()
    if not text:
        raise DataError("搜索关键词不能为空。")
    names = [name for name, field in fields.items() if type(field).__name__ in _TEXT_FIELDS]
    if not names:
        raise DataError(f"表 {table} 没有可搜索的文本列；请改用 --filter 指定条件。")
    combined = q_expr(**{f"{names[0]}__icontains": text})
    for name in names[1:]:
        combined |= q_expr(**{f"{name}__icontains": text})
    return combined


def _order_terms(fields: Mapping[str, Any], table: str, pk_name: str, order_by: str | None) -> list[str]:
    if not order_by:
        return [f"-{pk_name}"]
    column, _, direction = order_by.partition(":")
    column = column.strip()
    _column_or_fail(fields, table, column)
    keyword = direction.strip().casefold()
    if keyword in ("", "asc"):
        term = column
    elif keyword in ("desc", "d"):
        term = f"-{column}"
    else:
        raise DataError(f"排序方向 {direction!r} 不是 asc 或 desc。")
    # 将主键作为次级排序键，确保分页时同值行顺序稳定，避免翻页出现重复或遗漏。
    return [term] if column == pk_name else [term, f"-{pk_name}"]


def _row_payload(fields: Mapping[str, Any], row: Mapping[str, Any]) -> dict[str, Any]:
    return {name: _json_safe(row.get(name)) for name in fields}


async def _write(coro: Any, table: str) -> Any:
    # 唯一约束与外键约束异常由数据库触发，属于调用方传入了无效值，因此转换为输入参数错误。
    from tortoise.exceptions import IntegrityError

    try:
        return await coro
    except IntegrityError as exc:
        raise DataError(f"表 {table} 的写入被数据库拒绝：{exc}") from exc


async def _table_rows(model: Any) -> int | None:
    # 包已安装但实例尚未创建该表时无法读取条数，此时保留表并如实返回未知，避免单个数据表导致整份清单异常。
    try:
        return await model.all().count()
    except Exception:  # noqa: BLE001 - 不同后端缺少数据表的异常类型不同，统一按未知处理。
        return None


async def _tables() -> list[dict[str, Any]]:
    owners = _table_owners()
    payload: list[dict[str, Any]] = []
    for table, model in _registered_tables():
        fields = _fields(model)
        payload.append(
            {
                "table": table,
                "model": model.__name__,
                "rows": await _table_rows(model),
                "package": owners.get(table, ""),
                "columns": [
                    {
                        "name": name,
                        "type": type(field).__name__,
                        "null": bool(field.null),
                        "pk": bool(field.pk),
                        "default": _default_text(field.default),
                    }
                    for name, field in fields.items()
                ],
            }
        )
    return payload


async def _rows(
    table_name: str,
    *,
    limit: int,
    offset: int,
    order_by: str | None,
    filters: Sequence[str],
    search: str = "",
    count: bool = True,
) -> dict[str, Any]:
    table, model = _table_or_fail(table_name)
    fields = _fields(model)
    # 访问数据库前先校验输入参数，避免未知列或无效取值触发数据库异常。
    terms = _order_terms(fields, table, _pk_name(model), order_by)
    conditions = [_condition_query(fields, table, raw) for raw in filters]
    if search.strip():
        conditions.append(_search_query(fields, table, search))
    query = model.filter(*conditions)
    # 大表执行 COUNT 会触发全表扫描，分页时可跳过总数统计。此时 total 返回 null，由调用方保留上次结果。
    total = await query.count() if count else None
    rows = await query.order_by(*terms).limit(limit).offset(offset).values(*fields)
    return {
        "table": table,
        "total": total,
        "rows": [_row_payload(fields, row) for row in rows],
        # 回显分页与筛选状态，便于调用方直接显示“第几页 / 共几条 / 当前条件”。
        "limit": limit,
        "offset": offset,
        "order_by": order_by or f"-{_pk_name(model)}",
        "counted": count,
        "filters": list(filters),
        "search": search,
    }


async def _set(table_name: str, *, key: str, assignments: Sequence[str]) -> dict[str, Any]:
    # 更新单行多列时，先完成全部取值转换并在同一次 UPDATE 中提交，避免记录处于部分修改状态。
    table, model = _table_or_fail(table_name)
    fields = _fields(model)
    pk_name = _pk_name(model)
    if not assignments:
        raise DataError("至少要给出一处 --set <列>=<值>。")
    values: dict[str, Any] = {}
    for raw in assignments:
        column, value = _parse_assignment(raw, table=table)
        if column == pk_name:
            raise DataError(f"列 {column!r} 是表 {table} 的主键，主键不可修改；如需更换请删除后新建。")
        field = _column_or_fail(fields, table, column)
        if column in values:
            raise DataError(f"表 {table} 的列 {column!r} 被重复赋值。")
        values[column] = _coerce(field, value, table=table, column=column)
    converted_key = _coerce(_column_or_fail(fields, table, pk_name), key, table=table, column=pk_name)
    from tortoise.transactions import in_transaction

    # 连接名称必须明确指定。实例同时挂载 default 与 local 2 个数据库，省略连接名称会被 Tortoise 拒绝。
    async with in_transaction("default"):
        updated = await _write(model.filter(**{pk_name: converted_key}).update(**values), table)
    if not updated:
        raise DataError(f"表 {table} 中不存在主键 {pk_name}={key!r} 的数据项。")
    return {"table": table, "key": key, "columns": sorted(values), "updated": updated}


async def _insert(table_name: str, assignments: Sequence[str]) -> dict[str, Any]:
    table, model = _table_or_fail(table_name)
    fields = _fields(model)
    values: dict[str, Any] = {}
    for raw in assignments:
        column, value = _parse_assignment(raw, table=table)
        field = _column_or_fail(fields, table, column)
        if column in values:
            raise DataError(f"表 {table} 的列 {column!r} 被重复赋值。")
        values[column] = _coerce(field, value, table=table, column=column)
    missing = [name for name, field in fields.items() if _is_required(field) and name not in values]
    if missing:
        raise DataError(f"表 {table} 缺少必填字段：{', '.join(missing)}。")
    created = await _write(model.create(**values), table)
    pk_name = _pk_name(model)
    return {"table": table, "inserted": 1, "key": _json_safe(getattr(created, pk_name, None))}


async def _delete(table_name: str, *, key: str) -> dict[str, Any]:
    table, model = _table_or_fail(table_name)
    fields = _fields(model)
    pk_name = _pk_name(model)
    converted_key = _coerce(_column_or_fail(fields, table, pk_name), key, table=table, column=pk_name)
    deleted = await model.filter(**{pk_name: converted_key}).delete()
    if not deleted:
        raise DataError(f"表 {table} 中不存在主键 {pk_name}={key!r} 的数据项。")
    return {"table": table, "key": key, "deleted": deleted}


def _worker_assignments(req_args: Mapping[str, Any], *, table: str) -> tuple[str, ...]:
    raw = req_args.get("assignments")
    if raw is None:
        raw = req_args.get("set")
    if raw is not None:
        if isinstance(raw, str) or not isinstance(raw, Sequence):
            raise DataError(f"表 {table} 的赋值列表必须是字符串数组。")
        return tuple(str(item) for item in raw)
    values = req_args.get("values")
    if values is not None:
        if not isinstance(values, Mapping):
            raise DataError(f"表 {table} 的 values 必须是列名到取值的对象。")
        return tuple(f"{column}={value}" for column, value in values.items())
    return ()


def _require_str(req_args: Mapping[str, Any], name: str) -> str:
    value = req_args.get(name)
    if not isinstance(value, str) or not value:
        raise DataError(f"参数 {name!r} 必须是非空字符串。")
    return value


def _parse_int_arg(req_args: Mapping[str, Any], name: str, default: int) -> int:
    value = req_args.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise DataError(f"参数 {name!r} 必须是整数。")
    return value


async def _handle_worker_op(op: Any, req_args: Mapping[str, Any]) -> Any:
    if op == "ping":
        return {"pong": True}
    if op == "tables":
        return await _tables()
    if op == "rows":
        table = _require_str(req_args, "table")
        limit = _parse_int_arg(req_args, "limit", DEFAULT_LIMIT)
        offset = _parse_int_arg(req_args, "offset", 0)
        if limit < 0 or offset < 0:
            raise DataError("limit 与 offset 不可为负数。")
        raw_filters = req_args.get("filters", ())
        if isinstance(raw_filters, str) or not isinstance(raw_filters, Sequence):
            raise DataError("参数 'filters' 必须是字符串数组。")
        order_by = req_args.get("order_by")
        if order_by is not None and not isinstance(order_by, str):
            raise DataError("参数 'order_by' 必须是字符串或 null。")
        search = req_args.get("search", "")
        if not isinstance(search, str):
            raise DataError("参数 'search' 必须是字符串。")
        count = bool(req_args["count"]) if "count" in req_args else not bool(req_args.get("no_count", False))
        return await _rows(
            table,
            limit=min(limit, MAX_LIMIT),
            offset=offset,
            order_by=order_by,
            filters=tuple(str(item) for item in raw_filters),
            search=search,
            count=count,
        )
    if op == "set":
        table = _require_str(req_args, "table")
        key = req_args.get("key")
        if key is None or str(key) == "":
            raise DataError("参数 'key' 不能为空。")
        assignments = _worker_assignments(req_args, table=table)
        return await _set(table, key=str(key), assignments=assignments)
    if op == "insert":
        table = _require_str(req_args, "table")
        assignments = _worker_assignments(req_args, table=table)
        return await _insert(table, assignments)
    if op == "delete":
        table = _require_str(req_args, "table")
        key = req_args.get("key")
        if key is None or str(key) == "":
            raise DataError("参数 'key' 不能为空。")
        return await _delete(table, key=str(key))
    raise DataError(f"不支持的操作 {op!r}。")


def _start_stdin_reader(stream: Any, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue[str | None]) -> None:
    def _push(item: str | None) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:
            pass

    def _reader() -> None:
        try:
            while True:
                line = stream.readline()
                if not line:
                    _push(None)
                    return
                _push(line)
        except Exception:  # noqa: BLE001 - 输入流异常视为输入结束并触发正常退出。
            _push(None)

    # 守护线程避免进程在闲置超时退出时阻塞于标准输入读取。
    thread = threading.Thread(target=_reader, name="data-worker-stdin", daemon=True)
    thread.start()


async def _run_worker(*, idle_timeout: float, stdin: Any = None, stdout: Any = None) -> None:
    if idle_timeout < 0:
        raise DataError("idle_timeout 不可为负数。")
    init_db, close_db = _db_lifecycle()

    in_stream = sys.stdin if stdin is None else stdin
    out_stream = sys.stdout if stdout is None else stdout

    def _write_line(payload: Any) -> None:
        json.dump(payload, out_stream, ensure_ascii=False)
        out_stream.write("\n")
        out_stream.flush()

    await init_db(generate_schemas=False)
    try:
        # 启动阶段预热数据表所属包缓存，避免首次查询额外扫描包清单。
        _table_owners()
        _write_line({"type": "ready"})
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        _start_stdin_reader(in_stream, loop, queue)
        timeout = idle_timeout if idle_timeout > 0 else None
        while True:
            try:
                line = await asyncio.wait_for(queue.get(), timeout=timeout)
            except TimeoutError:
                break
            if line is None:
                break
            text = line.strip()
            if not text:
                continue
            try:
                request = json.loads(text)
            except json.JSONDecodeError as exc:
                _write_line({"id": None, "ok": False, "error": f"无效的请求 JSON：{exc}", "code": 2})
                continue
            if not isinstance(request, Mapping):
                _write_line({"id": None, "ok": False, "error": "请求必须是 JSON 对象。", "code": 2})
                continue
            req_id = request.get("id")
            op = request.get("op")
            req_args = request.get("args")
            if req_args is None:
                req_args = {}
            if not isinstance(req_args, Mapping):
                _write_line({"id": req_id, "ok": False, "error": "args 必须是 JSON 对象。", "code": 2})
                continue
            if op == "shutdown":
                _write_line({"id": req_id, "ok": True, "data": {"shutdown": True}})
                break
            try:
                data_payload = await _handle_worker_op(op, req_args)
            except DataError as exc:
                _write_line({"id": req_id, "ok": False, "error": str(exc), "code": 2})
            except Exception as exc:  # noqa: BLE001 - 单条请求异常不中断常驻进程。
                _write_line({"id": req_id, "ok": False, "error": f"{type(exc).__name__}: {exc}", "code": 1})
            else:
                _write_line({"id": req_id, "ok": True, "data": data_payload})
    finally:
        await close_db()


async def _dispatch(args: argparse.Namespace) -> Any:
    init_db, close_db = _db_lifecycle()

    await init_db(generate_schemas=False)
    try:
        if args.command == "tables":
            return await _tables()
        if args.command == "rows":
            if args.limit < 0 or args.offset < 0:
                raise DataError("limit 与 offset 不可为负数。")
            return await _rows(
                args.table,
                limit=min(args.limit, MAX_LIMIT),
                offset=args.offset,
                order_by=args.order_by,
                filters=tuple(args.filter or ()),
                search=args.search or "",
                count=not args.no_count,
            )
        if args.command == "set":
            return await _set(args.table, key=args.key, assignments=tuple(args.set or ()))
        if args.command == "insert":
            return await _insert(args.table, tuple(args.set or ()))
        return await _delete(args.table, key=args.key)
    finally:
        await close_db()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m akaribot.core.entrypoints.data",
        description="浏览实例数据库的表与数据项，并按主键写入。",
    )
    # 该入口始终输出 JSON，保留 `--json` 选项以与其他入口的命令行形式保持一致。
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="兼容开关，输出恒为 JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("tables", parents=[common], help="列出已注册模型对应的表与列")

    rows = sub.add_parser("rows", parents=[common], help="按表名分页读取数据项")
    rows.add_argument("table", help="表标识，取自 tables 的 table 字段")
    rows.add_argument(
        "--limit", type=int, default=DEFAULT_LIMIT, help=f"每页条数，默认 {DEFAULT_LIMIT}，上限 {MAX_LIMIT}"
    )
    rows.add_argument("--offset", type=int, default=0, help="起始偏移，默认 0")
    rows.add_argument("--order-by", default=None, help="排序列，可带 :asc 或 :desc 后缀。默认按主键倒序")
    rows.add_argument(
        "--filter",
        action="append",
        default=[],
        help=(
            "筛选条件，形如 <列><运算符><值>，可重复（多条之间是 AND）："
            "= 等值、!= 不等、> >= < <= 比较、~ 包含、!~ 不包含、^ 前缀、$ 后缀；"
            "值写 null 表示判空，只写列名表示该列非空"
        ),
    )
    rows.add_argument(
        "--no-count",
        action="store_true",
        help="不统计满足条件的总条数（total 回 null）：翻页时省掉一次全表扫描，调用方沿用上次的条数",
    )
    rows.add_argument(
        "--search",
        default="",
        help="在所有文本列上做包含匹配（不区分大小写），与 --filter 同时给出时取 AND；大表上会全表扫描",
    )

    setter = sub.add_parser("set", parents=[common], help="按主键改写一行的若干列，一次 UPDATE 下发")
    setter.add_argument("table", help="表标识")
    setter.add_argument("--key", required=True, help="主键值")
    setter.add_argument("--set", action="append", default=[], help="列赋值，形如 <列>=<值>，可重复")

    insert = sub.add_parser("insert", parents=[common], help="新建一条数据项")
    insert.add_argument("table", help="表标识")
    insert.add_argument("--set", action="append", default=[], help="列赋值，形如 <列>=<值>，可重复")

    delete = sub.add_parser("delete", parents=[common], help="按主键删除数据项")
    delete.add_argument("table", help="表标识")
    delete.add_argument("--key", required=True, help="主键值")

    worker = sub.add_parser("worker", parents=[common], help="启动短驻 NDJSON 工作进程复用数据库连接")
    worker.add_argument(
        "--idle-timeout",
        type=float,
        default=DEFAULT_IDLE_TIMEOUT,
        help=f"闲置超时秒数，默认 {DEFAULT_IDLE_TIMEOUT:g}，设为 0 表示不限制",
    )
    return parser


def _emit(payload: Any) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    sys.stdout.flush()


def _fail(message: str, code: int) -> int:
    # 调用方（CLI 与界面）仅解析标准输出，失败原因必须同步写入标准输出的 JSON，避免丢失结构化原因。
    _emit({"error": message})
    print(f"数据操作失败：{message}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    """入口。

    :param argv: 命令行参数，默认使用 ``sys.argv[1:]``。
    :return: 进程退出码，0 表示成功，1 表示运行时失败，2 表示输入参数错误。
    """
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "worker":
        try:
            asyncio.run(_run_worker(idle_timeout=args.idle_timeout))
        except DataError as exc:
            return _fail(str(exc), 2)
        except Exception as exc:  # noqa: BLE001 - 入口层捕获全部异常，错误信息面向调用方展示。
            return _fail(f"{type(exc).__name__}: {exc}", 1)
        return 0
    try:
        payload = asyncio.run(_dispatch(args))
    except DataError as exc:
        return _fail(str(exc), 2)
    except Exception as exc:  # noqa: BLE001 - 入口层捕获全部异常，错误信息面向调用方展示。
        return _fail(f"{type(exc).__name__}: {exc}", 1)
    _emit(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
