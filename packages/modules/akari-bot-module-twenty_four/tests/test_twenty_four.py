"""twenty_four 模块测试，覆盖求解器校验、Markdown 乘号转义与游戏命令集成。"""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from akaribot.core.builtins.parser.args import ArgumentPattern
from akaribot.core.loader import ModulesManager
from akaribot.testing import All, Any, HasI18N, Tester, func_case
from akaribot.modules.twenty_four import calc, check_valid, contains_all_numbers, find_solution

# 需要借助分数除法与括号才能组合为 24 的典型输入，用于检验求解器对小数中间结果的处理。
TRICKY_NUMBERS = (3, 3, 8, 8)
# 4 个 1 最多计算得出 4，必定无解。
NO_SOLUTION_NUMBERS = (1, 1, 1, 1)


def _all_solutions_valid(numbers) -> bool:
    solutions = find_solution(numbers)
    if not solutions:
        return False
    for expr in solutions:
        if not check_valid(expr):
            return False
        result = calc(expr)
        if result is None or abs(result - 24) >= 1e-10:
            return False
        if not contains_all_numbers(expr, numbers):
            return False
    return True


async def _test_accepts_tuple():
    try:
        return _all_solutions_valid((1, 2, 3, 4))

    except Exception:
        return False


async def _test_solves_with_division():
    try:
        return _all_solutions_valid(TRICKY_NUMBERS)

    except Exception:
        return False


async def _test_no_solution_returns_none():
    try:
        return find_solution(NO_SOLUTION_NUMBERS) is None

    except Exception:
        return False


def _command_func(prefix: str):
    mod = ModulesManager.return_modules_list()["twenty-four"]
    for meta in mod.command_list.set:
        for template in meta.command_template:
            arg_names = [arg.name for arg in template.args if isinstance(arg, ArgumentPattern)]
            if (prefix == "" and not arg_names) or (prefix and arg_names and arg_names[0] == prefix):
                return meta.function
    raise AssertionError(f"Missing command {prefix!r}")


async def _test_markdown_escapes_asterisks():
    solve_cmd = _command_func("solve")
    play_cmd = _command_func("")

    class _Finished(Exception):
        pass

    for support_markdown in (True, False):
        sent_solve = []

        async def _finish_solve(payload=None):
            sent_solve.append(payload)
            raise _Finished

        solve_msg = SimpleNamespace(
            session_info=SimpleNamespace(support_markdown=support_markdown),
            check_super_user=lambda: True,
            finish=_finish_solve,
        )
        fake_state = SimpleNamespace(check=lambda: False)
        with patch("akaribot.modules.twenty_four.PlayState", return_value=fake_state):
            try:
                await solve_cmd(solve_msg, 1, 5, 5, 5)
            except _Finished:
                pass
        solve_texts = [item.text for item in sent_solve[-1][1:]]
        assert solve_texts and all("*" in text for text in solve_texts)
        if support_markdown:
            assert all("\\*" in text and "*" not in text.replace("\\*", "") for text in solve_texts)
        else:
            assert all("\\*" not in text for text in solve_texts)

        sent_play = []

        async def _finish_play(payload=None):
            sent_play.append(payload)
            raise _Finished

        answer = SimpleNamespace(as_display=lambda text_only=False: "无解", finish=_finish_play)
        play_msg = SimpleNamespace(
            session_info=SimpleNamespace(support_markdown=support_markdown),
            wait_next_message=AsyncMock(return_value=answer),
            finish=AsyncMock(),
        )
        checks = iter([False, True])
        play_state = SimpleNamespace(
            check=lambda: next(checks),
            running=lambda: nullcontext(),
            update=lambda **_: None,
            disable=lambda: None,
        )
        numbers = iter([1, 5, 5, 5])
        with (
            patch("akaribot.modules.twenty_four.PlayState", return_value=play_state),
            patch("akaribot.modules.twenty_four.Random.randint", side_effect=lambda _a, _b: next(numbers)),
            patch("akaribot.modules.twenty_four.lost_petal", new=AsyncMock(return_value=None)),
        ):
            try:
                await play_cmd(play_msg)
            except _Finished:
                pass
        solution = sent_play[-1][0].kwargs["solution"]
        assert "*" in solution
        if support_markdown:
            assert "\\*" in solution and "*" not in solution.replace("\\*", "")
        else:
            assert "\\*" not in solution
    return True


@func_case
async def test_twenty_four_solver(tester: Tester):
    """twenty_four 模块的求解器输入参数类型、解的正确性、无解判定与 Markdown 乘号转义测试。"""
    await tester.test(_test_accepts_tuple, "元组输入参数测试")
    await tester.test(_test_solves_with_division, "包含除法的组合求解测试")
    await tester.test(_test_no_solution_returns_none, "无解返回 None 测试")
    await tester.test(_test_markdown_escapes_asterisks, "Markdown 场景乘号转义测试")

    return tester


@func_case
async def test_twenty_four(tester: Tester):
    """twenty_four 模块测试，验证 24 点游戏。"""
    await tester.integrate(
        ["~twenty_four", "1+2+3+4"],
        All(HasI18N("twenty_four.message"), HasI18N("twenty_four.message.incorrect")),
        "twenty_four 应显示数字组合",
    )
    return tester


@func_case
async def test_twenty_four_no_solution(tester: Tester):
    """twenty_four 无解测试。"""
    await tester.integrate(
        ["~twenty_four", "无解"],
        All(
            HasI18N("twenty_four.message"),
            Any(HasI18N("twenty_four.message.correct"), HasI18N("twenty_four.message.incorrect.have_solution")),
        ),
        "twenty_four 提交无解时应返回回答反馈",
    )
    return tester


@func_case
async def test_twenty_four_stop(tester: Tester):
    """twenty_four stop 测试，验证停止未开始的游戏。"""
    await tester.integrate("~twenty_four stop", HasI18N("game.message.stop.none"), "twenty_four stop 应提示游戏状态")
    return tester
