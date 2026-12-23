"""pytest 执行器：构建工作区、子进程执行、解析 JUnit、归档 Allure。"""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from django.conf import settings

from apps.apis.models import ApiDefinition
from apps.executions.models import CaseResult
from apps.executions.status import is_cancel_requested
from engine.generator import write_workspace

logger = logging.getLogger(__name__)

NODE_CASE_RE = re.compile(r"test_case_(\d+)")
CODE_CASE_RE = re.compile(r"code_case_(\d+)")


def _resolve_steps(raw_steps: list) -> list:
    """解析步骤中的 api_id 引用，并合并接口默认请求头/参数/请求体。"""
    steps = []
    for raw_step in raw_steps or []:
        step = dict(raw_step)
        api_id = step.pop("api_id", None)
        if api_id:
            api = ApiDefinition.objects.filter(id=api_id).first()
            if api:
                step.setdefault("method", api.method)
                step.setdefault("path", api.path)
                headers = dict(api.headers or {})
                headers.update(step.get("headers") or {})
                if headers:
                    step["headers"] = headers
                if not step.get("params") and api.query_params:
                    step["params"] = api.query_params
                if (
                    step.get("json") is None
                    and step.get("body") is None
                    and api.body_template
                ):
                    step["json"] = api.body_template
        steps.append(step)
    return steps


def build_case_payload(case) -> dict:
    """把数据库用例转换为执行载荷，并解析 api_id 引用。"""
    data_rows = []
    if case.data_driven and case.data_set_id:
        data_rows = [row.data for row in case.data_set.rows.all()]

    return {
        "id": case.id,
        "name": case.name,
        "module": case.module,
        "priority": case.priority,
        "mode": case.mode,
        "variables": case.variables or {},
        "steps": _resolve_steps(case.steps),
        "setup_steps": _resolve_steps(case.setup_steps),
        "teardown_steps": _resolve_steps(case.teardown_steps),
        "code": case.code or "",
        "data_rows": data_rows,
    }


def _case_id_from_node(name: str, classname: str) -> int | None:
    match = NODE_CASE_RE.search(name or "")
    if match:
        return int(match.group(1))
    match = CODE_CASE_RE.search(classname or "") or CODE_CASE_RE.search(name or "")
    return int(match.group(1)) if match else None


def parse_junit(path: Path) -> dict[int, dict]:
    """解析 JUnit XML，按用例聚合（数据驱动多行结果合并）。"""
    if not path.exists():
        return {}
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        logger.warning("JUnit 解析失败: %s", exc)
        return {}

    results: dict[int, dict] = {}
    for node in root.iter("testcase"):
        case_id = _case_id_from_node(node.get("name") or "", node.get("classname") or "")
        if case_id is None:
            continue
        status = "passed"
        message = ""
        for child in node:
            tag = child.tag.lower()
            if tag in ("failure", "error"):
                status = "failed" if tag == "failure" else "error"
                message = f"{child.get('message') or ''}\n{child.text or ''}".strip()
            elif tag == "skipped":
                status = "skipped"
        duration = int(float(node.get("time") or 0) * 1000)
        entry = results.setdefault(
            case_id,
            {"statuses": [], "message": "", "duration_ms": 0},
        )
        entry["statuses"].append(status)
        entry["duration_ms"] += duration
        if message:
            entry["message"] = (entry["message"] + "\n" + message).strip()[:4000]

    for entry in results.values():
        statuses = entry["statuses"]
        if "error" in statuses:
            entry["status"] = "error"
        elif "failed" in statuses:
            entry["status"] = "failed"
        elif statuses and all(item == "skipped" for item in statuses):
            entry["status"] = "skipped"
        else:
            entry["status"] = "passed"
    return results


def infer_failure_type(message: str) -> str:
    """根据错误信息给出失败分类，便于报告归类。"""
    text = (message or "").lower()
    if any(
        key in text
        for key in ("timeout", "timed out", "connection", "max retries", "newconnectionerror")
    ):
        return CaseResult.FailureType.ENV_ISSUE
    if "assertion" in text or "断言失败" in message:
        return CaseResult.FailureType.CODE_DEFECT
    if "变量未定义" in message or "keyerror" in text or "jsonpath" in text:
        return CaseResult.FailureType.DATA_ISSUE
    if "404" in text or "not found" in text:
        return CaseResult.FailureType.API_CHANGE
    return CaseResult.FailureType.UNKNOWN


def _apply_result(
    case_result: CaseResult,
    status: str,
    message: str = "",
    duration_ms: int = 0,
) -> None:
    case_result.status = status
    case_result.error_message = (message or "")[:4000]
    case_result.failure_type = (
        infer_failure_type(message) if status in ("failed", "error") else ""
    )
    if duration_ms:
        case_result.duration_ms = duration_ms
    case_result.save(
        update_fields=["status", "error_message", "failure_type", "duration_ms"]
    )


def _run_pytest(
    workspace: Path, junit_path: Path, allure_dir: Path, workers: int
) -> tuple[subprocess.CompletedProcess, float]:
    command = [
        settings.ENGINE_PYTHON,
        "-m",
        "pytest",
        str(workspace),
        "-q",
        "--junitxml",
        str(junit_path),
        "--alluredir",
        str(allure_dir),
        "--rootdir",
        str(workspace),
        "-p",
        "no:cacheprovider",
    ]
    if workers > 1:
        command.extend(["-n", str(workers)])

    env = os.environ.copy()
    python_path = [str(settings.BASE_DIR)]
    if env.get("PYTHONPATH"):
        python_path.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(python_path)
    env["PYTHONIOENCODING"] = "utf-8"

    started = time.perf_counter()
    process = subprocess.run(
        command,
        cwd=str(settings.BASE_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=settings.ENGINE_TIMEOUT,
    )
    return process, time.perf_counter() - started


def _archive_allure(run, allure_dirs: list[Path]) -> None:
    valid = [path for path in allure_dirs if path.exists() and any(path.iterdir())]
    if not valid:
        return
    merged = settings.ENGINE_WORKSPACE_DIR / f"run_{run.id}_allure"
    shutil.rmtree(merged, ignore_errors=True)
    merged.mkdir(parents=True, exist_ok=True)
    for path in valid:
        shutil.copytree(path, merged, dirs_exist_ok=True)
    try:
        from apps.reports.services import archive_report, generate_allure_html

        archive_report(run, merged)
        generate_allure_html(run, merged)
    finally:
        shutil.rmtree(merged, ignore_errors=True)


def execute_run(run, progress_callback=None) -> str | None:
    """执行一次 TestRun：失败重跑、并行、报告归档。返回致命错误信息（如有）。"""
    from apps.environments.services import build_environment_context

    if run.environment_id is None:
        raise ValueError("执行环境已被删除，无法执行")

    environment_context = build_environment_context(run.environment)
    case_results = list(
        run.case_results.select_related("case", "case__data_set").order_by("order", "id")
    )
    payloads: dict[int, dict] = {}
    active: list[CaseResult] = []
    for case_result in case_results:
        if case_result.case is None:
            _apply_result(case_result, "skipped", "用例已删除")
            continue
        active.append(case_result)
        payloads[case_result.case_id] = build_case_payload(case_result.case)

    if not active:
        return "没有可执行的用例"

    options = run.options or {}
    rerun_times = max(0, int(options.get("rerun_failures") or 0))
    is_parallel = bool(options.get("is_parallel", True))
    workers = min(int(options.get("max_parallel") or 1), len(active)) if is_parallel else 0
    stop_on_failure = bool(options.get("stop_on_failure"))

    workspace = settings.ENGINE_WORKSPACE_DIR / f"run_{run.id}_{int(time.time())}"
    shutil.rmtree(workspace, ignore_errors=True)
    workspace.mkdir(parents=True, exist_ok=True)
    allure_dirs: list[Path] = []
    fatal_error: str | None = None

    try:
        for attempt in range(rerun_times + 1):
            if is_cancel_requested(run.id):
                for case_result in active:
                    if case_result.status == CaseResult.Status.PENDING:
                        _apply_result(case_result, "skipped", "任务被取消")
                break

            targets = [
                case_result
                for case_result in active
                if case_result.status
                in (
                    CaseResult.Status.PENDING,
                    CaseResult.Status.FAILED,
                    CaseResult.Status.ERROR,
                )
            ]
            if not targets:
                break

            attempt_dir = workspace / f"attempt_{attempt}"
            cases = [
                payloads[case_result.case_id]
                for case_result in targets
                if case_result.case_id in payloads
            ]
            write_workspace(attempt_dir, cases, environment_context)
            junit_path = attempt_dir / "junit.xml"
            allure_dir = attempt_dir / "allure-results"
            allure_dirs.append(allure_dir)

            try:
                process, elapsed = _run_pytest(
                    attempt_dir, junit_path, allure_dir, workers
                )
            except subprocess.TimeoutExpired:
                fatal_error = f"执行超时（>{settings.ENGINE_TIMEOUT}s）"
                for case_result in targets:
                    _apply_result(case_result, "error", fatal_error)
                break

            logger.info(
                "run=%s attempt=%s exit=%s elapsed=%.1fs",
                run.id,
                attempt,
                process.returncode,
                elapsed,
            )
            if process.returncode not in (0, 1, 5):
                fatal_error = (process.stderr or process.stdout or "")[-4000:]
                logger.warning("pytest 异常退出: %s", fatal_error)

            results = parse_junit(junit_path)
            if not results:
                message = fatal_error or "未生成测试结果，请检查用例配置或执行环境"
                for case_result in targets:
                    _apply_result(case_result, "error", message)
                if fatal_error:
                    break
            else:
                for case_result in targets:
                    entry = results.get(case_result.case_id)
                    if entry is None:
                        _apply_result(
                            case_result, "skipped", "未执行（可能因失败即停）"
                        )
                        continue
                    _apply_result(
                        case_result,
                        entry["status"],
                        entry["message"],
                        entry["duration_ms"],
                    )

            if progress_callback:
                executed = sum(
                    1
                    for case_result in active
                    if case_result.status != CaseResult.Status.PENDING
                )
                progress_callback(executed, len(active))

            if stop_on_failure and any(
                case_result.status
                in (CaseResult.Status.FAILED, CaseResult.Status.ERROR)
                for case_result in targets
            ):
                for case_result in active:
                    if case_result.status == CaseResult.Status.PENDING:
                        _apply_result(case_result, "skipped", "失败即停")
                break

        _archive_allure(run, allure_dirs)
    finally:
        shutil.rmtree(workspace, ignore_errors=True)

    return fatal_error
