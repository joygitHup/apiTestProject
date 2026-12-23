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
def env_context():
    path = os.path.join(os.path.dirname(__file__), "env_context.json")
    with open(path, encoding="utf-8") as fp:
        return EnvContext.from_dict(json.load(fp))
'''

SEVERITY = {"P0": "blocker", "P1": "critical", "P2": "normal", "P3": "minor"}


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
        '"""由 APITest 平台自动生成，请勿手工修改。"""',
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


def write_workspace(workspace: Path, cases: list[dict], env_context: dict) -> Path:
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "conftest.py").write_text(CONFTEST_TEMPLATE, encoding="utf-8")
    (workspace / "env_context.json").write_text(
        json.dumps(env_context, ensure_ascii=False, default=str, indent=2), encoding="utf-8"
    )

    ast_cases = [case for case in cases if case.get("mode") != "code"]
    if ast_cases:
        (workspace / "test_generated.py").write_text(
            build_ast_module(ast_cases), encoding="utf-8"
        )

    for case in cases:
        if case.get("mode") == "code" and (case.get("code") or "").strip():
            (workspace / f'code_case_{case["id"]}.py').write_text(
                case["code"], encoding="utf-8"
            )
    return workspace
