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

from akaribot.core.i18n import t_core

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
    raise DataError(t_core("entrypoint.data.error.unregistered_table", table=repr(name)))


def _column_or_fail(fields: Mapping[str, Any], table: str, name: str) -> Any:
    field = fields.get(name)
    if field is None:
        declared = ", ".join(fields) or "-"
        raise DataError(
            t_core("entrypoint.data.error.unknown_column", table=table, column=repr(name), declared=declared)
        )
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
    # 可调用默认值（`uuid4`、`list` 等）的生成结果必须在运行时确定，此处使用 `null` 表示由模型自行生成。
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
    raise ValueError(t_core("entrypoint.data.error.invalid_bool", value=repr(text)))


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
        raise DataError(
            t_core(
                "entrypoint.data.error.parse_value_failed",
                table=table,
                column=column,
                kind=kind,
                value=repr(text),
                error=exc,
            )
        ) from exc
    return text


def _parse_assignment(raw: str, *, table: str) -> tuple[str, str]:
    column, separator, value = raw.partition("=")
    column = column.strip()
    if not separator or not column:
        raise DataError(t_core("entrypoint.data.error.invalid_assignment", table=table, raw=repr(raw)))
    return column, value


def _split_condition(raw: str, *, table: str) -> tuple[str, str, str]:
    text = raw.strip()
    if not text:
        raise DataError(t_core("entrypoint.data.error.empty_filter", table=table))
    for operator in _CONDITION_OPERATORS:
        column, found, value = text.partition(operator)
        if found:
            column = column.strip()
            if not column:
                raise DataError(t_core("entrypoint.data.error.filter_missing_column", table=table, raw=repr(raw)))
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
        raise DataError(t_core("entrypoint.data.error.text_op_unsupported", table=table, column=column, kind=kind))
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
        raise DataError(t_core("entrypoint.data.error.empty_search"))
    names = [name for name, field in fields.items() if type(field).__name__ in _TEXT_FIELDS]
    if not names:
        raise DataError(t_core("entrypoint.data.error.no_text_columns", table=table))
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
        raise DataError(t_core("entrypoint.data.error.invalid_order_direction", direction=repr(direction)))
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
        raise DataError(t_core("entrypoint.data.error.write_rejected", table=table, error=exc)) from exc


async def _table_rows(model: Any) -> int | None:
    # 包已安装但实例尚未创建该数据表时无法读取行数，此时保留该表并返回未知，避免单个数据表导致整份清单异常。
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
    # 大表执行 `COUNT` 会触发全表扫描，分页时可跳过总数统计，此时 `total` 返回 `null` 并由调用方保留上次结果。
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
        raise DataError(t_core("entrypoint.data.error.set_required"))
    values: dict[str, Any] = {}
    for raw in assignments:
        column, value = _parse_assignment(raw, table=table)
        if column == pk_name:
            raise DataError(t_core("entrypoint.data.error.pk_immutable", column=repr(column), table=table))
        field = _column_or_fail(fields, table, column)
        if column in values:
            raise DataError(t_core("entrypoint.data.error.duplicate_column", table=table, column=repr(column)))
        values[column] = _coerce(field, value, table=table, column=column)
    converted_key = _coerce(_column_or_fail(fields, table, pk_name), key, table=table, column=pk_name)
    from tortoise.transactions import in_transaction

    # 连接名称必须明确指定，实例同时挂载 `default` 与 `local` 2 个数据库，省略连接名称会被 Tortoise 拒绝。
    async with in_transaction("default"):
        updated = await _write(model.filter(**{pk_name: converted_key}).update(**values), table)
    if not updated:
        raise DataError(t_core("entrypoint.data.error.row_not_found", table=table, pk=pk_name, pk_value=repr(key)))
    return {"table": table, "key": key, "columns": sorted(values), "updated": updated}


async def _insert(table_name: str, assignments: Sequence[str]) -> dict[str, Any]:
    table, model = _table_or_fail(table_name)
    fields = _fields(model)
    values: dict[str, Any] = {}
    for raw in assignments:
        column, value = _parse_assignment(raw, table=table)
        field = _column_or_fail(fields, table, column)
        if column in values:
            raise DataError(t_core("entrypoint.data.error.duplicate_column", table=table, column=repr(column)))
        values[column] = _coerce(field, value, table=table, column=column)
    missing = [name for name, field in fields.items() if _is_required(field) and name not in values]
    if missing:
        raise DataError(t_core("entrypoint.data.error.missing_required_fields", table=table, fields=", ".join(missing)))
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
        raise DataError(t_core("entrypoint.data.error.row_not_found", table=table, pk=pk_name, pk_value=repr(key)))
    return {"table": table, "key": key, "deleted": deleted}


def _worker_assignments(req_args: Mapping[str, Any], *, table: str) -> tuple[str, ...]:
    raw = req_args.get("assignments")
    if raw is None:
        raw = req_args.get("set")
    if raw is not None:
        if isinstance(raw, str) or not isinstance(raw, Sequence):
            raise DataError(t_core("entrypoint.data.error.assignments_must_be_array", table=table))
        return tuple(str(item) for item in raw)
    values = req_args.get("values")
    if values is not None:
        if not isinstance(values, Mapping):
            raise DataError(t_core("entrypoint.data.error.values_must_be_object", table=table))
        return tuple(f"{column}={value}" for column, value in values.items())
    return ()


def _require_str(req_args: Mapping[str, Any], name: str) -> str:
    value = req_args.get(name)
    if not isinstance(value, str) or not value:
        raise DataError(t_core("entrypoint.data.error.arg_non_empty_str", name=repr(name)))
    return value


def _parse_int_arg(req_args: Mapping[str, Any], name: str, default: int) -> int:
    value = req_args.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise DataError(t_core("entrypoint.data.error.arg_int", name=repr(name)))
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
            raise DataError(t_core("entrypoint.data.error.negative_paging"))
        raw_filters = req_args.get("filters", ())
        if isinstance(raw_filters, str) or not isinstance(raw_filters, Sequence):
            raise DataError(t_core("entrypoint.data.error.arg_filters_array"))
        order_by = req_args.get("order_by")
        if order_by is not None and not isinstance(order_by, str):
            raise DataError(t_core("entrypoint.data.error.arg_order_by_type"))
        search = req_args.get("search", "")
        if not isinstance(search, str):
            raise DataError(t_core("entrypoint.data.error.arg_search_type"))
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
            raise DataError(t_core("entrypoint.data.error.arg_key_empty"))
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
            raise DataError(t_core("entrypoint.data.error.arg_key_empty"))
        return await _delete(table, key=str(key))
    raise DataError(t_core("entrypoint.data.error.unsupported_op", op=repr(op)))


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
        raise DataError(t_core("entrypoint.data.error.negative_idle_timeout"))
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
                _write_line(
                    {
                        "id": None,
                        "ok": False,
                        "error": t_core("entrypoint.data.error.invalid_request_json", error=exc),
                        "code": 2,
                    }
                )
                continue
            if not isinstance(request, Mapping):
                _write_line(
                    {
                        "id": None,
                        "ok": False,
                        "error": t_core("entrypoint.data.error.request_must_be_object"),
                        "code": 2,
                    }
                )
                continue
            req_id = request.get("id")
            op = request.get("op")
            req_args = request.get("args")
            if req_args is None:
                req_args = {}
            if not isinstance(req_args, Mapping):
                _write_line(
                    {
                        "id": req_id,
                        "ok": False,
                        "error": t_core("entrypoint.data.error.args_must_be_object"),
                        "code": 2,
                    }
                )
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
                raise DataError(t_core("entrypoint.data.error.negative_paging"))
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
        description=t_core("entrypoint.data.help.desc"),
    )
    # 该入口始终输出 JSON，保留 `--json` 选项以与其他入口的命令行形式保持一致。
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help=t_core("entrypoint.data.help.json"))
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("tables", parents=[common], help=t_core("entrypoint.data.help.tables"))

    rows = sub.add_parser("rows", parents=[common], help=t_core("entrypoint.data.help.rows"))
    rows.add_argument("table", help=t_core("entrypoint.data.help.rows_table"))
    rows.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=t_core("entrypoint.data.help.rows_limit", default=DEFAULT_LIMIT, max=MAX_LIMIT),
    )
    rows.add_argument("--offset", type=int, default=0, help=t_core("entrypoint.data.help.rows_offset"))
    rows.add_argument("--order-by", default=None, help=t_core("entrypoint.data.help.rows_order_by"))
    rows.add_argument(
        "--filter",
        action="append",
        default=[],
        help=t_core("entrypoint.data.help.rows_filter"),
    )
    rows.add_argument(
        "--no-count",
        action="store_true",
        help=t_core("entrypoint.data.help.rows_no_count"),
    )
    rows.add_argument(
        "--search",
        default="",
        help=t_core("entrypoint.data.help.rows_search"),
    )

    setter = sub.add_parser("set", parents=[common], help=t_core("entrypoint.data.help.set"))
    setter.add_argument("table", help=t_core("entrypoint.data.help.table_arg"))
    setter.add_argument("--key", required=True, help=t_core("entrypoint.data.help.key_arg"))
    setter.add_argument("--set", action="append", default=[], help=t_core("entrypoint.data.help.set_arg"))

    insert = sub.add_parser("insert", parents=[common], help=t_core("entrypoint.data.help.insert"))
    insert.add_argument("table", help=t_core("entrypoint.data.help.table_arg"))
    insert.add_argument("--set", action="append", default=[], help=t_core("entrypoint.data.help.set_arg"))

    delete = sub.add_parser("delete", parents=[common], help=t_core("entrypoint.data.help.delete"))
    delete.add_argument("table", help=t_core("entrypoint.data.help.table_arg"))
    delete.add_argument("--key", required=True, help=t_core("entrypoint.data.help.key_arg"))

    worker = sub.add_parser("worker", parents=[common], help=t_core("entrypoint.data.help.worker"))
    worker.add_argument(
        "--idle-timeout",
        type=float,
        default=DEFAULT_IDLE_TIMEOUT,
        help=t_core("entrypoint.data.help.worker_idle_timeout", default=f"{DEFAULT_IDLE_TIMEOUT:g}"),
    )
    return parser


def _emit(payload: Any) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    sys.stdout.flush()


def _fail(message: str, code: int) -> int:
    # 调用方（CLI 与界面）仅解析标准输出，失败原因必须同步写入标准输出的 JSON，避免丢失结构化原因。
    _emit({"error": message})
    print(t_core("entrypoint.data.error.operation_failed", message=message), file=sys.stderr)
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
