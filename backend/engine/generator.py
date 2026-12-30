"""生成 pytest 工作区：conftest、AST 测试模块、代码模式用例文件。"""
from __future__ import annotations

import json
from pathlib import Path

CONFTEST_TEMPLATE = '''"""平台执行运行时配置（自动生成，请勿修改）。"""
import json
import os

import pytest

from engine.runtime import EnvContext


@pytest.fixture(scope="session")
def env_context_dict():
    path = os.path.join(os.path.dirname(__file__), "env_context.json")
    with open(path, encoding="utf-8") as fp:
        return json.load(fp)


@pytest.fixture(scope="session")
def env_context(env_context_dict):
    return EnvContext.from_dict(env_context_dict)


@pytest.fixture(scope="session")
def ui_browser_pool():
    """UI 用例共用浏览器池：browser 复用，context 仍按用例新建以保证隔离。"""
    from engine.ui_runtime import UiBrowserPool

    pool = UiBrowserPool()
    try:
        yield pool
    finally:
        pool.close()
'''

SEVERITY = {"P0": "blocker", "P1": "critical", "P2": "normal", "P3": "minor"}

# 代码模式用例文件名不带 test_ 前缀，需显式声明收集规则
PYTEST_INI = """[pytest]
python_files = test_*.py *_test.py code_case_*.py ui_code_case_*.py
"""


def _literal(value) -> str:
    """生成可安全嵌入 Python 的 JSON 字符串字面量。"""
    return repr(json.dumps(value, ensure_ascii=False, default=str))


def build_ast_module(cases: list[dict]) -> str:
    cases_map = {}
    rows_map = {}
    for case in cases:
        case_id = str(case["id"])
        cases_map[case_id] = {
            "name": case.get("name") or f"用例{case_id}",
            "module": case.get("module") or "",
            "priority": case.get("priority") or "P1",
            "variables": case.get("variables") or {},
            "steps": case.get("steps") or [],
            "setup_steps": case.get("setup_steps") or [],
            "teardown_steps": case.get("teardown_steps") or [],
        }
        rows_map[case_id] = case.get("data_rows") or []

    lines = [
        '"""由 TestHub 平台自动生成，请勿手工修改。"""',
        "import json",
        "",
        "import allure",
        "import pytest",
        "",
        "from engine.runtime import run_ast_case",
        "",
        f"CASES = json.loads({_literal(cases_map)})",
        f"DATA_ROWS = json.loads({_literal(rows_map)})",
        "",
    ]

    for case in cases:
        case_id = str(case["id"])
        severity = SEVERITY.get(case.get("priority") or "P1", "normal")
        lines.extend(
            [
                f'ROWS_{case_id} = DATA_ROWS.get("{case_id}") or []',
                (
                    f'@pytest.mark.parametrize("row", ROWS_{case_id} or [None], '
                    f'ids=[f"row{{i}}" for i in range(len(ROWS_{case_id}))] or ["row0"])'
                ),
                f"def test_case_{case_id}(env_context, row):",
                f'    case = CASES["{case_id}"]',
                '    allure.dynamic.title(case["name"])',
                '    allure.dynamic.feature(case.get("module") or "未分组")',
                f'    allure.dynamic.severity("{severity}")',
                '    allure.dynamic.tag("apitest")',
                "    run_ast_case(case, env_context, row)",
                "",
                "",
            ]
        )
    return "\n".join(lines)


def build_ui_module(cases: list[dict], use_pool: bool = True) -> str:
    """生成 UI 测试模块：按浏览器矩阵 × 数据行参数化。

    use_pool 控制是否复用浏览器池：同一次执行里若混有用户的 UI 代码模式用例
    （可能自行创建 playwright），常驻的池会让其 sync_playwright() 无法启动，
    此时退回「每个用例独立启动浏览器」。
    """
    cases_map = {}
    rows_map = {}
    browsers_map = {}
    for case in cases:
        case_id = str(case["id"])
        ui_config = case.get("ui_config") or {}
        browsers = [
            str(item).lower()
            for item in (ui_config.get("browsers") or ["chromium", "firefox", "webkit"])
            if str(item).lower() in ("chromium", "firefox", "webkit")
        ] or ["chromium"]
        cases_map[case_id] = {
            "id": case["id"],
            "name": case.get("name") or f"用例{case_id}",
            "module": case.get("module") or "",
            "priority": case.get("priority") or "P1",
            "variables": case.get("variables") or {},
            "steps": case.get("steps") or [],
            "setup_steps": case.get("setup_steps") or [],
            "teardown_steps": case.get("teardown_steps") or [],
            "ui_config": ui_config,
        }
        rows_map[case_id] = case.get("data_rows") or []
        browsers_map[case_id] = browsers

    lines = [
        '"""由 TestHub 平台自动生成，请勿手工修改。"""',
        "import json",
        "",
        "import allure",
        "import pytest",
        "",
        "from engine.ui_runtime import run_ui_case",
        "",
        f"UI_CASES = json.loads({_literal(cases_map)})",
        f"UI_DATA_ROWS = json.loads({_literal(rows_map)})",
        f"UI_BROWSERS = json.loads({_literal(browsers_map)})",
        "",
    ]

    for case in cases:
        case_id = str(case["id"])
        severity = SEVERITY.get(case.get("priority") or "P1", "normal")
        if use_pool:
            signature = (
                f"def test_ui_case_{case_id}"
                "(env_context_dict, ui_browser_pool, browser_name, row):"
            )
            runner_line = [
                "    run_ui_case(",
                "        case, env_context_dict, row, browser_name, pool=ui_browser_pool",
                "    )",
            ]
        else:
            signature = f"def test_ui_case_{case_id}(env_context_dict, browser_name, row):"
            runner_line = [
                "    run_ui_case(case, env_context_dict, row, browser_name)",
            ]
        lines.extend(
            [
                f'ROWS_{case_id} = UI_DATA_ROWS.get("{case_id}") or []',
                f'BROWSERS_{case_id} = UI_BROWSERS.get("{case_id}") or ["chromium"]',
                f'@pytest.mark.parametrize("browser_name", BROWSERS_{case_id})',
                (
                    f'@pytest.mark.parametrize("row", ROWS_{case_id} or [None], '
                    f'ids=[f"row{{i}}" for i in range(len(ROWS_{case_id}))] or ["row0"])'
                ),
                signature,
                f'    case = UI_CASES["{case_id}"]',
                '    allure.dynamic.title(case["name"] + " [" + browser_name + "]")',
                '    allure.dynamic.feature(case.get("module") or "未分组")',
                f'    allure.dynamic.severity("{severity}")',
                '    allure.dynamic.tag("apitest-ui")',
                '    allure.dynamic.tag("browser:" + browser_name)',
                '    allure.dynamic.parameter("browser", browser_name)',
                *runner_line,
                "",
                "",
            ]
        )
    return "\n".join(lines)


def write_workspace(workspace: Path, cases: list[dict], env_context: dict) -> Path:
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "conftest.py").write_text(CONFTEST_TEMPLATE, encoding="utf-8")
    (workspace / "pytest.ini").write_text(PYTEST_INI, encoding="utf-8")
    (workspace / "env_context.json").write_text(
        json.dumps(env_context, ensure_ascii=False, default=str, indent=2), encoding="utf-8"
    )

    ast_cases = [
        case
        for case in cases
        if case.get("mode") != "code" and case.get("kind") != "ui"
    ]
    if ast_cases:
        (workspace / "test_generated.py").write_text(
            build_ast_module(ast_cases), encoding="utf-8"
        )

    ui_cases = [
        case
        for case in cases
        if case.get("mode") != "code" and case.get("kind") == "ui"
    ]
    if ui_cases:
        # 同一执行里混有 UI 代码模式用例时，用户代码可能自建 playwright，禁用常驻池
        has_ui_code = any(
            case.get("kind") == "ui" and case.get("mode") == "code" for case in cases
        )
        (workspace / "test_ui_generated.py").write_text(
            build_ui_module(ui_cases, use_pool=not has_ui_code), encoding="utf-8"
        )

    for case in cases:
        if case.get("mode") == "code" and (case.get("code") or "").strip():
            prefix = "ui_code_case" if case.get("kind") == "ui" else "code_case"
            (workspace / f'{prefix}_{case["id"]}.py').write_text(
                case["code"], encoding="utf-8"
            )
    return workspace
