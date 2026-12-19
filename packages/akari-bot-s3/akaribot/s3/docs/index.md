# S3 对象存储

`akaribot.s3` 提供 S3 兼容对象存储客户端 `S3StorageAPI`，用于上传持久化与临时文件、维护临时文件配额以及生成预签名链接。

该包作为 `akari-bot-core` 的可选依赖组（extra）`s3` 分发，由核心包在配置完整时创建默认客户端并经 `akaribot.core.api.adapters` 导出。

## 导出接口

- `S3StorageAPI`：S3 兼容对象存储客户端，提供 `upload_persist()`、`upload_temp()`、`list_files()`、`delete_file()` 与 `get_presigned_url()` 等方法。
- `S3DependencyMissing`：缺少 `boto3` 时抛出的导入错误。

## 包依赖

<PackageDependencies package="akari-bot-s3" />
