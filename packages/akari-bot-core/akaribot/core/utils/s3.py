from __future__ import annotations

import asyncio
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import partial
from inspect import isawaitable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse, urlunparse

import orjson

from akaribot.core.constants.exceptions import OptionalDependencyMissing
from akaribot.core.logger import Logger
from akaribot.core.config.s3 import S3Config, S3SecretConfig

if TYPE_CHECKING:
    # botocore 属于可选依赖（extra `s3`），仅在类型标注中引用。
    from botocore.exceptions import ClientError

    S3Storage: S3StorageAPI | None
    s3_access_key: str
    s3_secret_key: str
    endpoint_url: str
    bucket: str
    region: str

# 可选依赖缺失时的修复指引。boto3 与 botocore 同属 extra `s3`，未安装时仅在构建实例时抛出异常。
_S3_DEPENDENCY_HINT = (
    "S3 存储需要可选依赖 boto3，当前环境未安装。请安装 akari-bot-core 的 s3 extra："
    'pip install "akari-bot-core[s3]"（或单独安装 boto3）后重试。'
)


def _load_sdk() -> tuple[Any, Any, type[Exception]]:
    # 默认不需要安装 boto3（extra `s3`），因此导入阶段不引入。仅在实际创建客户端时才需要导入。
    try:
        import boto3
        from botocore.config import Config as botocore_config
        from botocore.exceptions import ClientError as botocore_client_error
    except ImportError as error:
        raise OptionalDependencyMissing(_S3_DEPENDENCY_HINT) from error
    return boto3, botocore_config, botocore_client_error


def _client_error() -> type[Exception]:
    # 仅在异常传递至处理分支时求值，届时客户端已创建完成，botocore 必然可以导入。
    return _load_sdk()[2]


class S3StorageAPI:
    """S3 兼容对象存储客户端，提供持久化文件和临时文件的上传、列出、删除以及预签名链接生成。"""

    PERSIST_PREFIX = "persist"
    TEMP_PREFIX = "temp"
    DEFAULT_TEMP_MAX_COUNT = 20
    HASH_LENGTH = 12  # first N hex chars of SHA256 embedded in filename

    def __init__(
        self,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        region: str = "us-east-1",
        public_endpoint: str | None = None,
        internal_endpoint: str | None = None,
        temp_max_count: int = DEFAULT_TEMP_MAX_COUNT,
        connect_timeout: float = 5,
        read_timeout: float = 15,
        operation_timeout: float = 40,
        max_attempts: int = 2,
        max_workers: int = 4,
    ):
        # 先解析 SDK，确保依赖缺失时在分配线程池之前抛出带有修复指引的异常。
        boto3, boto_config, _ = _load_sdk()

        self._endpoint = endpoint_url.rstrip("/")
        self.bucket = bucket
        self._public_endpoint = (public_endpoint or endpoint_url).rstrip("/")
        self._internal_endpoint = (internal_endpoint or endpoint_url).rstrip("/")
        self.temp_max_count = temp_max_count
        self.operation_timeout = max(float(operation_timeout), 0.1)
        self._manifest_locks: dict[str, asyncio.Lock] = {}
        self._executor = ThreadPoolExecutor(max_workers=max(int(max_workers), 1), thread_name_prefix="akari-s3")

        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=boto_config(
                signature_version="s3v4",
                connect_timeout=max(float(connect_timeout), 0.1),
                read_timeout=max(float(read_timeout), 0.1),
                retries={"total_max_attempts": max(int(max_attempts), 1), "mode": "standard"},
                s3={"addressing_style": "path"},
            ),
        )
        Logger.info(f"[S3] Initialized storage client for bucket: {bucket}")

    async def _run_sync(self, func, *args, **kwargs):
        loop = asyncio.get_running_loop()
        future = loop.run_in_executor(self._executor, partial(func, *args, **kwargs))
        try:
            async with asyncio.timeout(self.operation_timeout):
                return await future
        except TimeoutError:
            name = getattr(func, "__name__", type(func).__name__)
            Logger.error(f"[S3] Operation {name} timed out after {self.operation_timeout:g}s.")
            raise

    async def upload_persist(self, file_path: str | Path, object_key: str | None = None, expires: int = 3600) -> dict:
        """上传文件至 persist 目录，并自动将文件 hash 嵌入文件名。

        若已存在同 hash 文件，则跳过上传并直接返回链接。

        :param file_path: 本机文件路径。
        :param object_key: 远端对象名称（不包含前缀），默认使用文件名。
        :param expires: 预签名链接有效期（单位为秒）。
        :return: 包含 key、internal_url、public_url 的字典。
        """
        file_hash = await self._run_sync(self._compute_hash, file_path)
        key = self._build_key(self.PERSIST_PREFIX, file_path, object_key, file_hash)
        if await self._key_exists(key):
            Logger.info(f"[S3] Deduplicated persist (hash {file_hash}): {key}")
            return await self._build_result(key, expires)

        await self._run_sync(self._client.upload_file, str(file_path), self.bucket, key)
        await self._update_manifest(
            self.PERSIST_PREFIX,
            lambda files: files.append(
                {
                    "key": key,
                    "size": Path(file_path).stat().st_size,
                    "last_modified": datetime.now(timezone.utc).isoformat(),
                }
            ),
        )
        Logger.info(f"[S3] Uploaded persist: {key}")
        return await self._build_result(key, expires)

    async def upload_temp(self, file_path: str | Path, object_key: str | None = None, expires: int = 3600) -> dict:
        """上传文件至 temp 目录，上传前会清理超出配额的文件。

        自动将文件 hash 嵌入文件名。若已存在同 hash 文件，则跳过上传并直接返回链接。

        :param file_path: 本机文件路径。
        :param object_key: 远端对象名称（不包含前缀），默认使用文件名。
        :param expires: 预签名链接有效期（单位为秒）。
        :return: 包含 key、internal_url、public_url 的字典。
        """
        file_hash = await self._run_sync(self._compute_hash, file_path)
        key = self._build_key(self.TEMP_PREFIX, file_path, object_key, file_hash)
        if await self._key_exists(key):
            Logger.info(f"[S3] Deduplicated temp (hash {file_hash}): {key}")
            return await self._build_result(key, expires)

        await self._run_sync(self._client.upload_file, str(file_path), self.bucket, key)

        async def _bg():
            await self._ensure_temp_quota()

            async def _append(files):
                files.append(
                    {
                        "key": key,
                        "size": Path(file_path).stat().st_size,
                        "last_modified": datetime.now(timezone.utc).isoformat(),
                    }
                )

            await self._update_manifest(self.TEMP_PREFIX, _append)

        task = asyncio.create_task(_bg(), name=f"s3-temp-manifest-{file_hash}")
        task.add_done_callback(self._log_background_failure)
        Logger.info(f"[S3] Uploaded temp: {key}")
        return await self._build_result(key, expires)

    async def list_files(self, prefix: str = "") -> list[dict]:
        """列出指定目录下的所有文件（仅从 manifest 读取，跳过 list_objects API 调用）。

        :param prefix: 目录前缀，例如 "persist" 或 "temp"。
        :return: 文件信息列表，每项包含 key、size、last_modified。
        """
        p = prefix.rstrip("/") if prefix else self.TEMP_PREFIX
        return await self._read_manifest(p)

    @staticmethod
    def _manifest_key(prefix: str) -> str:
        return f"{prefix}/.manifest.json"

    def _read_manifest_sync(self, prefix: str) -> list[dict]:
        try:
            resp = self._client.get_object(Bucket=self.bucket, Key=self._manifest_key(prefix))
            body = resp["Body"].read()
            return orjson.loads(body)
        except _client_error() as e:
            if self._is_not_found_error(e):
                return []
            raise

    async def _read_manifest(self, prefix: str) -> list[dict]:
        return await self._run_sync(self._read_manifest_sync, prefix)

    def _write_manifest_sync(self, prefix: str, files: list[dict]):
        body = orjson.dumps(files)
        self._client.put_object(Bucket=self.bucket, Key=self._manifest_key(prefix), Body=body)

    async def _write_manifest(self, prefix: str, files: list[dict]):
        await self._run_sync(self._write_manifest_sync, prefix, files)

    async def _update_manifest(self, prefix: str, updater):
        # updater 可以是同步或异步函数。返回新列表时写入新列表，返回 None 时保留原地修改后的列表。
        lock = self._manifest_locks.setdefault(prefix, asyncio.Lock())
        async with lock:
            files = await self._read_manifest(prefix)
            result = updater(files)
            if isawaitable(result):
                result = await result
            if result is not None:
                files = result
            await self._write_manifest(prefix, files)

    async def get_presigned_url(self, object_key: str, expires: int = 3600, internal: bool = True) -> str:
        """为指定文件生成预签名链接。

        :param object_key: 对象在桶中的完整 key。
        :param expires: 链接有效期（秒）。
        :param internal: True 返回内网链接，False 返回公网链接。
        """
        url = await self._run_sync(
            self._client.generate_presigned_url,
            "get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires,
        )
        target = self._internal_endpoint if internal else self._public_endpoint
        return self._replace_endpoint(url, target)

    async def delete_persist(self, filename: str) -> bool:
        """删除 persist 目录下的指定文件。

        :param filename: 文件名（不包含 persist/ 前缀）。
        """
        key = f"{self.PERSIST_PREFIX}/{filename.lstrip('/')}"
        success = await self.delete_file(key)
        if success:
            await self._update_manifest(
                self.PERSIST_PREFIX,
                lambda files: [f for f in files if f["key"] != key],
            )
        return success

    async def delete_temp(self, filename: str) -> bool:
        """删除 temp 目录下的指定文件。

        :param filename: 文件名（不包含 temp/ 前缀）。
        """
        key = f"{self.TEMP_PREFIX}/{filename.lstrip('/')}"
        success = await self.delete_file(key)
        if success:
            await self._update_manifest(
                self.TEMP_PREFIX,
                lambda files: [f for f in files if f["key"] != key],
            )
        return success

    async def delete_file(self, object_key: str) -> bool:
        """删除桶中的指定对象。

        :param object_key: 对象在桶中的完整 key。
        :return: 成功返回 True，失败返回 False。
        """
        try:
            await self._run_sync(self._client.delete_object, Bucket=self.bucket, Key=object_key)
            Logger.info(f"[S3] Deleted: {object_key}")
            return True
        except _client_error() as e:
            Logger.error(f"[S3] Failed to delete {object_key}: {e}")
            return False

    async def generate_temp_presigned_url(self, filename: str, expires: int = 3600) -> str:
        """为 temp 目录下的指定文件生成公网预签名链接。

        :param filename: 文件名（不包含 temp/ 前缀）。
        :param expires: 链接有效期（单位为秒）。
        """
        return await self.get_presigned_url(f"{self.TEMP_PREFIX}/{filename}", expires, internal=False)

    @staticmethod
    def _log_background_failure(task: asyncio.Task):
        if task.cancelled():
            return
        try:
            task.result()
        except Exception:
            Logger.exception("[S3] Failed to update temporary-file manifest: ")

    async def _key_exists(self, key: str) -> bool:
        try:
            await self._run_sync(self._client.head_object, Bucket=self.bucket, Key=key)
            return True
        except _client_error() as e:
            if self._is_not_found_error(e):
                return False
            raise

    @staticmethod
    def _is_not_found_error(error: ClientError) -> bool:
        response = error.response
        code = str(response.get("Error", {}).get("Code", ""))
        status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        return code in {"404", "NoSuchKey", "NotFound"} or status == 404

    @staticmethod
    def _compute_hash(file_path: str | Path) -> str:
        sha = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(8192):
                sha.update(chunk)
        return sha.hexdigest()[: S3StorageAPI.HASH_LENGTH]

    async def _ensure_temp_quota(self):
        async def _cleanup(files):
            while len(files) >= self.temp_max_count:
                oldest = files.pop(0)
                await self.delete_file(oldest["key"])

        await self._update_manifest(self.TEMP_PREFIX, _cleanup)

    async def _build_result(self, key: str, expires: int) -> dict:
        internal_url, public_url = await asyncio.gather(
            self.get_presigned_url(key, expires, internal=True),
            self.get_presigned_url(key, expires, internal=False),
        )
        return {
            "key": key,
            "internal_url": internal_url,
            "public_url": public_url,
        }

    @staticmethod
    def _build_key(prefix: str, file_path: str | Path, object_key: str | None, file_hash: str) -> str:
        name = (object_key or Path(file_path).name).lstrip("/")
        stem, sep, ext = name.rpartition(".")
        if sep and stem:
            name = f"{stem}_{file_hash}.{ext}"
        else:
            name = f"{name}_{file_hash}"
        return f"{prefix}/{name}"

    def _replace_endpoint(self, url: str, target_endpoint: str) -> str:
        if self._endpoint == target_endpoint:
            return url
        parsed = urlparse(url)
        target_netloc = urlparse(target_endpoint).netloc
        return urlunparse(parsed._replace(netloc=target_netloc))


_default_storage_cache: tuple[tuple[Any, ...], S3StorageAPI | None] | None = None


def _current_storage_spec() -> tuple[Any, ...]:
    return (
        S3Config.s3_endpoint_url,
        S3SecretConfig.s3_access_key,
        S3SecretConfig.s3_secret_key,
        S3Config.s3_bucket,
        S3Config.s3_region,
        S3Config.s3_public_endpoint,
        S3Config.s3_internal_endpoint,
        S3Config.s3_temp_max_count,
        S3Config.s3_connect_timeout,
        S3Config.s3_read_timeout,
        S3Config.s3_operation_timeout,
        S3Config.s3_max_attempts,
        S3Config.s3_max_workers,
    )


def _build_default_storage(spec: tuple[Any, ...] | None = None) -> S3StorageAPI | None:
    (
        current_endpoint_url,
        current_access_key,
        current_secret_key,
        current_bucket,
        current_region,
        public_endpoint,
        internal_endpoint,
        temp_max_count,
        connect_timeout,
        read_timeout,
        operation_timeout,
        max_attempts,
        max_workers,
    ) = _current_storage_spec() if spec is None else spec
    if not (current_access_key and current_secret_key and current_endpoint_url and current_bucket and current_region):
        Logger.warning("[S3] S3 configuration is incomplete. S3Storage will not be initialized.")
        return None
    return S3StorageAPI(
        endpoint_url=current_endpoint_url,
        access_key=current_access_key,
        secret_key=current_secret_key,
        bucket=current_bucket,
        region=current_region,
        public_endpoint=public_endpoint,
        internal_endpoint=internal_endpoint,
        temp_max_count=temp_max_count,
        connect_timeout=connect_timeout,
        read_timeout=read_timeout,
        operation_timeout=operation_timeout,
        max_attempts=max_attempts,
        max_workers=max_workers,
    )


def get_default_storage() -> S3StorageAPI | None:
    """按当前 S3 配置按需获取默认对象存储客户端，配置变更时重新构建。"""
    global _default_storage_cache
    spec = _current_storage_spec()
    if _default_storage_cache is not None and _default_storage_cache[0] == spec:
        return _default_storage_cache[1]
    instance = _build_default_storage(spec)
    _default_storage_cache = (spec, instance)
    return instance


def __getattr__(name: str):
    if name == "S3Storage":
        return get_default_storage()
    if name == "s3_access_key":
        return S3SecretConfig.s3_access_key
    if name == "s3_secret_key":
        return S3SecretConfig.s3_secret_key
    if name == "endpoint_url":
        return S3Config.s3_endpoint_url
    if name == "bucket":
        return S3Config.s3_bucket
    if name == "region":
        return S3Config.s3_region
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["S3Storage", "S3StorageAPI", "get_default_storage"]
