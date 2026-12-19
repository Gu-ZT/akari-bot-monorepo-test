"""确认框的防连续触发校验测试。

每次弹出确认框前，页面均通过 :class:`akaribot.cli.tui._compat.PendingConfirm` 校验。
鼠标双击与键盘连续触发会在几十毫秒内发送同一操作的 2 次请求，防抖校验在防抖间隔内仅放行 1 次，避免叠加重复模态框。

切换目标时立即放行，切换页面、刷新或切换选中项时重置状态。用例通过模拟时钟推进时间，跳过真实等待。
"""

from akaribot.cli.tui import _compat as compat
from akaribot.testing import Tester, func_case

DEBOUNCE = compat.CONFIRM_DEBOUNCE_SECONDS


def _test_first_trigger_is_accepted():
    gate = compat.PendingConfirm()
    return gate.accept("recreate", now=100.0) is True


def _test_double_trigger_is_ignored():
    # 模拟鼠标双击与键盘连续触发，2 次请求间隔极短时，第 2 次不打开重复确认框。
    gate = compat.PendingConfirm()
    gate.accept("recreate", now=100.0)
    burst = [gate.accept("recreate", now=100.0 + offset) for offset in (0.01, 0.1, DEBOUNCE / 2)]
    return burst == [False, False, False]


def _test_trigger_after_the_window_is_accepted():
    gate = compat.PendingConfirm()
    gate.accept("recreate", now=100.0)
    return gate.accept("recreate", now=100.0 + DEBOUNCE + 0.01) is True


def _test_other_target_is_accepted():
    # 切换目标视为独立操作，忽略上一个目标的防抖间隔并立即放行。
    gate = compat.PendingConfirm()
    gate.accept("recreate", now=100.0)
    return gate.accept("release", now=100.01) is True


def _test_reset_accepts_immediately():
    # 切换页面、刷新或切换选中项会重置状态，重置后同一目标立即放行。
    gate = compat.PendingConfirm()
    gate.accept("recreate", now=100.0)
    gate.reset()
    return gate.accept("recreate", now=100.01) is True


@func_case
async def test_tui_pending(tester: Tester):
    """cli.tui._compat 确认框防连续触发检查测试"""
    await tester.test(_test_first_trigger_is_accepted, "首次触发放行")
    await tester.test(_test_double_trigger_is_ignored, "双击与连续触发被忽略")
    await tester.test(_test_trigger_after_the_window_is_accepted, "超出防抖间隔后放行")
    await tester.test(_test_other_target_is_accepted, "切换目标后立即放行")
    await tester.test(_test_reset_accepts_immediately, "重置状态后立即放行")

    return tester
