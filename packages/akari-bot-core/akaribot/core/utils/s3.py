"""按 core 配置创建对象存储客户端，并保持既有导入路径。

实际客户端由可选依赖组 ``s3`` 提供的 :mod:`akaribot.s3` 实现。``S3StorageAPI``、``S3Storage``
与配置值相关名称均在访问时按需解析，缺失可选依赖组时抛出带有安装指引的异常。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from akaribot.core.config.s3 import S3Config, S3SecretConfig
from akaribot.core.constants.exceptions import OptionalDependencyMissing
from akaribot.core.i18n import t_core
from akaribot.core.logger import Logger

if TYPE_CHECKING:
    from akaribot.s3 import S3StorageAPI

    S3Storage: S3StorageAPI | None
    s3_access_key: str
    s3_secret_key: str
    endpoint_url: str
    bucket: str
    region: str


def _load_storage_api():
    try:
        from akaribot.s3 import S3StorageAPI
    except ImportError as error:
        raise OptionalDependencyMissing(t_core("error.s3.missing_dependency")) from error
    return S3StorageAPI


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
    storage_api = _load_storage_api()
    try:
        return storage_api(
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
    except ImportError as error:
        raise OptionalDependencyMissing(t_core("error.s3.missing_dependency")) from error


def get_default_storage() -> S3StorageAPI | None:
    """根据当前 S3 配置按需获取默认对象存储客户端，配置变更时重新构建。"""
    global _default_storage_cache
    spec = _current_storage_spec()
    if _default_storage_cache is not None and _default_storage_cache[0] == spec:
        return _default_storage_cache[1]
    instance = _build_default_storage(spec)
    _default_storage_cache = (spec, instance)
    return instance


def __getattr__(name: str):
    if name == "S3StorageAPI":
        return _load_storage_api()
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
