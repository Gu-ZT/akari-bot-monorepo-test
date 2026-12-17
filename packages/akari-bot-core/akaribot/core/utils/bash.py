import asyncio
import locale


async def run_sys_command(command: list[str], timeout: float = 10) -> tuple[int, str, str]:
    """执行系统命令并返回执行结果。

    :param command: 命令与参数列表，禁止直接传入未经校验的外部输入。
    :param timeout: 命令的最长执行时间（单位为秒），默认为 10。
    :return: 由退出码、标准输出和标准错误组成的 ``(returncode, stdout, stderr)`` 三元组。
    """
    process = await asyncio.create_subprocess_exec(
        *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
        encoding = locale.getpreferredencoding(False)
        # communicate() 返回后进程已结束。默认值仅用于满足返回类型约定。
        return (
            process.returncode if process.returncode is not None else -1,
            stdout.decode(encoding, errors="ignore").strip(),
            stderr.decode(encoding, errors="ignore").strip(),
        )
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        return -1, "", "Process timeout"
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
