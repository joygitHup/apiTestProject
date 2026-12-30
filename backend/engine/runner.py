"""pytest 执行器：构建工作区、子进程执行、解析 JUnit、归档 Allure。"""
from __future__ import annotations

import json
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
UI_CASE_RE = re.compile(r"ui(?:_code)?_case_(\d+)")
# UI 用例参数化节点名形如 test_ui_case_5[chromium-row0]，用于还原浏览器维度结果
UI_BROWSER_RE = re.compile(r"\[(chromium|firefox|webkit)")


def _resolve_ui_target(target):
    """把元素库引用（element_id）展开为候选定位器，支持多候选回退。"""
    if not isinstance(target, dict):
        return target
    resolved = dict(target)
    # 保留 element_id，运行时用于统计候选命中率（元素库治理）
    element_id = resolved.get("element_id")
    if not element_id:
        return resolved
    from apps.uiauto.models import UiElement

    element = UiElement.objects.filter(id=element_id).first()
    if element is None:
        resolved.setdefault("locators", [])
        resolved["element_missing"] = True
    else:
        resolved.setdefault("locators", element.locators or [])
        resolved["element_name"] = element.name
    return resolved


def resolve_ui_steps(raw_steps: list) -> list:
    """解析 UI 步骤中的目标元素引用（element_id → 候选定位器）。"""
    steps = []
    for raw_step in raw_steps or []:
        step = dict(raw_step)
        if "target" in step:
            step["target"] = _resolve_ui_target(step.get("target"))
        steps.append(step)
    return steps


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
    """把数据库用例转换为执行载荷，并解析接口/元素引用。"""
    data_rows = []
    if case.data_driven and case.data_set_id:
        data_rows = [row.data for row in case.data_set.rows.all()]

    is_ui = case.kind == case.Kind.UI
    steps = resolve_ui_steps(case.steps) if is_ui else _resolve_steps(case.steps)
    setup_steps = (
        resolve_ui_steps(case.setup_steps) if is_ui else _resolve_steps(case.setup_steps)
    )
    teardown_steps = (
        resolve_ui_steps(case.teardown_steps)
        if is_ui
        else _resolve_steps(case.teardown_steps)
    )

    return {
        "id": case.id,
        "name": case.name,
        "module": case.module,
        "priority": case.priority,
        "kind": case.kind,
        "mode": case.mode,
        "ui_config": case.ui_config or {},
        "variables": case.variables or {},
        "steps": steps,
        "setup_steps": setup_steps,
        "teardown_steps": teardown_steps,
        "code": case.code or "",
        "data_rows": data_rows,
    }


def ui_environment_defaults(project_id: int | None = None) -> dict:
    """UI 执行默认参数：随执行上下文下发到 pytest 工作区。"""
    state_dir = ""
    if project_id:
        # 登录态按项目分目录，同一项目内用例可共享 session_state.json
        path = settings.UI_SESSION_DIR / f"project_{project_id}"
        try:
            path.mkdir(parents=True, exist_ok=True)
            state_dir = str(path)
        except OSError:
            logger.warning("创建 UI 登录态目录失败: %s", path)
    return {
        "browsers": list(settings.UI_BROWSERS),
        "headless": settings.UI_HEADLESS,
        "step_timeout": settings.UI_STEP_TIMEOUT,
        "navigation_timeout": settings.UI_NAVIGATION_TIMEOUT,
        "trace": settings.UI_TRACE,
        "video": settings.UI_VIDEO,
        "storage_state": settings.UI_STORAGE_STATE,
        "state_dir": state_dir,
    }


def _resolve_ui_browsers(value) -> list[str]:
    """解析运行选项里临时裁剪的浏览器矩阵，非法值忽略。"""
    from engine.ui_runtime import BROWSERS

    if not isinstance(value, (list, tuple)):
        return []
    selected = {str(item).strip().lower() for item in value}
    return [name for name in BROWSERS if name in selected]


def _trim_case_browsers(configured, run_browsers: list[str]) -> list[str]:
    """用例浏览器矩阵与运行选项取交集，交集为空时退回运行选项。"""
    if not run_browsers:
        return list(configured or [])
    current = [str(item).lower() for item in configured or []]
    kept = [name for name in current if name in run_browsers]
    return kept or list(run_browsers)


def _worker_count(max_parallel: int, total: int, cap: int | None = None) -> int:
    workers = min(max_parallel, total) if total else 0
    if cap:
        workers = min(workers, cap)
    return max(workers, 0)


def _split_groups(targets: list, payloads: dict[int, dict], max_parallel: int) -> list[tuple]:
    """按用例类型拆组：UI 用例单独限流，避免浏览器把接口并发挤占。"""
    api_targets: list = []
    ui_targets: list = []
    for item in targets:
        payload = payloads.get(item.case_id) or {}
        if payload.get("kind") == "ui":
            ui_targets.append(item)
        else:
            api_targets.append(item)
    return [
        ("api", api_targets, _worker_count(max_parallel, len(api_targets))),
        (
            "ui",
            ui_targets,
            _worker_count(max_parallel, len(ui_targets), settings.UI_MAX_WORKERS),
        ),
    ]


def _run_pytest_group(
    *,
    run,
    group_name: str,
    cases: list[dict],
    environment_context: dict,
    attempt_dir: Path,
    workers: int,
    allure_dirs: list[Path],
) -> tuple[dict, str | None]:
    """在独立工作区跑一组用例，返回 (JUnit 解析结果, pytest 异常输出)。

    超时由调用方处理（subprocess.TimeoutExpired 不在此捕获），
    便于正式执行标记超时、flaky 重跑直接放弃。
    """
    group_dir = attempt_dir / group_name
    write_workspace(group_dir, cases, environment_context)
    junit_path = group_dir / "junit.xml"
    allure_dir = group_dir / "allure-results"
    allure_dirs.append(allure_dir)

    process, elapsed = _run_pytest(group_dir, junit_path, allure_dir, workers)
    logger.info(
        "run=%s group=%s workers=%s exit=%s elapsed=%.1fs",
        run.id,
        group_name,
        workers,
        process.returncode,
        elapsed,
    )
    fatal_error = None
    if process.returncode not in (0, 1, 5):
        fatal_error = (process.stderr or process.stdout or "")[-4000:]
        logger.warning("pytest 异常退出: %s", fatal_error)
    return parse_junit(junit_path), fatal_error


def _execute_group(
    *,
    run,
    group_name: str,
    targets: list,
    payloads: dict[int, dict],
    environment_context: dict,
    attempt_dir: Path,
    workers: int,
    allure_dirs: list[Path],
    flaky_retry: int = 0,
) -> str | None:
    """执行一组用例（api / ui），返回致命错误信息（如有）。"""
    cases = [payloads[item.case_id] for item in targets if item.case_id in payloads]
    if not cases:
        return None
    try:
        results, fatal_error = _run_pytest_group(
            run=run,
            group_name=group_name,
            cases=cases,
            environment_context=environment_context,
            attempt_dir=attempt_dir,
            workers=workers,
            allure_dirs=allure_dirs,
        )
    except subprocess.TimeoutExpired:
        fatal_error = f"执行超时（>{settings.ENGINE_TIMEOUT}s）"
        for case_result in targets:
            _apply_result(case_result, "error", fatal_error)
        return fatal_error

    if not results:
        message = fatal_error or "未生成测试结果，请检查用例配置或执行环境"
        for case_result in targets:
            _apply_result(case_result, "error", message)
        return fatal_error

    for case_result in targets:
        entry = results.get(case_result.case_id)
        if entry is None:
            _apply_result(case_result, "skipped", "未执行（可能因失败即停）")
            continue
        _apply_result(
            case_result,
            entry["status"],
            entry["message"],
            entry["duration_ms"],
            entry.get("browsers"),
            steps=_load_case_steps(run.id, case_result.case_id),
        )

    # UI 偶发失败重跑：重跑通过则标记 flaky，不计入失败，降低浏览器抖动噪声
    if flaky_retry > 0 and group_name == "ui":
        _retry_flaky(
            run, targets, payloads, environment_context, attempt_dir, allure_dirs, flaky_retry
        )
    return fatal_error


def _retry_flaky(
    run,
    targets: list,
    payloads: dict[int, dict],
    environment_context: dict,
    attempt_dir: Path,
    allure_dirs: list[Path],
    flaky_retry: int,
) -> None:
    """对失败的 UI 用例单独重跑，命中通过则标记偶发失败（flaky）。"""
    retry_targets = [
        item
        for item in targets
        if item.status in (CaseResult.Status.FAILED, CaseResult.Status.ERROR)
    ]
    for round_index in range(flaky_retry):
        if not retry_targets:
            return
        cases = [
            payloads[item.case_id] for item in retry_targets if item.case_id in payloads
        ]
        if not cases:
            return
        try:
            results, _fatal_error = _run_pytest_group(
                run=run,
                group_name=f"ui_flaky_{round_index + 1}",
                cases=cases,
                environment_context=environment_context,
                attempt_dir=attempt_dir,
                workers=1,
                allure_dirs=allure_dirs,
            )
        except subprocess.TimeoutExpired:
            logger.warning("run=%s flaky 重跑超时", run.id)
            return
        still_failed = []
        for case_result in retry_targets:
            entry = results.get(case_result.case_id)
            if entry and entry["status"] == "passed":
                _apply_result(
                    case_result,
                    "passed",
                    "偶发失败，重跑通过",
                    entry["duration_ms"],
                    entry.get("browsers"),
                    flaky=True,
                    steps=_load_case_steps(run.id, case_result.case_id),
                )
            else:
                still_failed.append(case_result)
        retry_targets = still_failed


def _case_id_from_node(name: str, classname: str) -> int | None:
    match = NODE_CASE_RE.search(name or "")
    if match:
        return int(match.group(1))
    # UI 用例先于接口代码用例匹配，避免 ui_code_case_1 被 code_case_1 误判
    match = UI_CASE_RE.search(name or "") or UI_CASE_RE.search(classname or "")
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
            {"statuses": [], "message": "", "duration_ms": 0, "browser_statuses": {}},
        )
        entry["statuses"].append(status)
        entry["duration_ms"] += duration
        if message:
            entry["message"] = (entry["message"] + "\n" + message).strip()[:4000]
        browser_match = UI_BROWSER_RE.search(node.get("name") or "")
        if browser_match:
            entry["browser_statuses"].setdefault(browser_match.group(1), []).append(status)

    for entry in results.values():
        entry["status"] = _collapse_status(entry["statuses"])
        entry["browsers"] = {
            name: _collapse_status(statuses)
            for name, statuses in entry.pop("browser_statuses", {}).items()
        }
    return results


def _collapse_status(statuses: list[str]) -> str:
    """多行/多浏览器结果合并：error > failed > skipped > passed。"""
    if "error" in statuses:
        return "error"
    if "failed" in statuses:
        return "failed"
    if statuses and all(item == "skipped" for item in statuses):
        return "skipped"
    return "passed"


def infer_failure_type(message: str) -> str:
    """根据错误信息给出失败分类，便于报告归类与责任方判断。"""
    text = (message or "").lower()
    if not text.strip():
        return CaseResult.FailureType.UNKNOWN
    # UI 定位类：候选定位器全部未命中，通常是页面改版
    if "定位元素失败" in message or "定位器均未命中" in message or "未配置定位器" in message:
        return CaseResult.FailureType.LOCATOR_FAILED
    # 元素级超时：元素存在但状态不满足（可见/可点击）
    if any(
        key in text
        for key in (
            "waiting for locator",
            "element is not visible",
            "element is not enabled",
            "not attached",
            "intercepts pointer events",
        )
    ):
        return CaseResult.FailureType.ELEMENT_TIMEOUT
    # 页面脚本异常：前端报错导致流程中断
    if "pageerror" in text or "页面脚本异常" in message or "javascript error" in text:
        return CaseResult.FailureType.PAGE_ERROR
    if any(
        key in text
        for key in (
            "timeout",
            "timed out",
            "connection",
            "max retries",
            "newconnectionerror",
            "net::err",
            "econnrefused",
            "navigation",
        )
    ):
        return CaseResult.FailureType.ENV_ISSUE
    if "断言失败" in message or re.search(
        r"expect\(|to_be_|to_have_|assertion", text
    ):
        return CaseResult.FailureType.ASSERT_MISMATCH
    if "变量未定义" in message or "keyerror" in text or "jsonpath" in text:
        return CaseResult.FailureType.DATA_ISSUE
    if "404" in text or "not found" in text:
        return CaseResult.FailureType.API_CHANGE
    return CaseResult.FailureType.UNKNOWN


def _load_case_steps(run_id: int, case_id: int) -> list[dict]:
    """读取执行期间逐步结果（按浏览器分组），写入 CaseResult.steps 供报告展示。"""
    from engine.ui_runtime import ARTIFACT_FILENAMES

    root = settings.UI_ARTIFACT_DIR / f"run_{run_id}" / str(case_id)
    if not root.is_dir():
        return []
    items: list[dict] = []
    for file in sorted(root.glob(f"*/{ARTIFACT_FILENAMES['steps']}")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, list):
            items.append({"browser": file.parent.name, "steps": data})
    return items


def _apply_result(
    case_result: CaseResult,
    status: str,
    message: str = "",
    duration_ms: int = 0,
    browser_results: dict | None = None,
    flaky: bool = False,
    steps: list | None = None,
) -> None:
    case_result.status = status
    case_result.error_message = (message or "")[:4000]
    case_result.failure_type = (
        infer_failure_type(message) if status in ("failed", "error") else ""
    )
    if duration_ms:
        case_result.duration_ms = duration_ms
    if browser_results:
        case_result.browser_results = browser_results
    if steps:
        case_result.steps = steps
    case_result.flaky = flaky
    case_result.save(
        update_fields=[
            "status",
            "error_message",
            "failure_type",
            "duration_ms",
            "browser_results",
            "steps",
            "flaky",
        ]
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
    max_parallel = max(1, int(options.get("max_parallel") or 1)) if is_parallel else 1
    stop_on_failure = bool(options.get("stop_on_failure"))
    # 运行选项可临时裁剪浏览器矩阵，减少浏览器资源占用
    run_browsers = _resolve_ui_browsers(options.get("ui_browsers"))
    artifact_root = settings.UI_ARTIFACT_DIR / f"run_{run.id}"
    shutil.rmtree(artifact_root, ignore_errors=True)

    # UI 用例需要在执行上下文中携带浏览器/超时/产物目录等参数
    ui_payloads = [item for item in payloads.values() if item.get("kind") == "ui"]
    if ui_payloads:
        ui_defaults = ui_environment_defaults(run.project_id)
        if run_browsers:
            ui_defaults["browsers"] = list(run_browsers)
        # 执行选项可临时关闭登录态复用（会话过期时无需改动用例配置）
        if "ui_storage_state" in options:
            ui_defaults["storage_state"] = str(options.get("ui_storage_state") or "")
        ui_defaults["artifacts_dir"] = str(artifact_root)
        environment_context = {**environment_context, "ui": ui_defaults}
        for payload in ui_payloads:
            payload["ui_config"] = {
                **(payload.get("ui_config") or {}),
                "browsers": _trim_case_browsers(
                    (payload.get("ui_config") or {}).get("browsers"), run_browsers
                ),
            }

    workspace = settings.ENGINE_WORKSPACE_DIR / f"run_{run.id}_{int(time.time())}"
    shutil.rmtree(workspace, ignore_errors=True)
    workspace.mkdir(parents=True, exist_ok=True)
    allure_dirs: list[Path] = []
    fatal_error: str | None = None
    # 分组执行口径：哪一组、多少用例、并发几路、耗时多久，写入 run 选项供报告展示
    group_stats: list[dict] = []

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
            aborted = False
            for group_name, group_targets, group_workers in _split_groups(
                targets, payloads, max_parallel
            ):
                if not group_targets:
                    continue
                if is_cancel_requested(run.id):
                    for case_result in group_targets:
                        _apply_result(case_result, "skipped", "任务被取消")
                    continue
                started_at = time.perf_counter()
                group_error = _execute_group(
                    run=run,
                    group_name=group_name,
                    targets=group_targets,
                    payloads=payloads,
                    environment_context=environment_context,
                    attempt_dir=attempt_dir,
                    workers=group_workers,
                    allure_dirs=allure_dirs,
                    flaky_retry=settings.UI_FLAKY_RETRY if group_name == "ui" else 0,
                )
                group_stats.append(
                    {
                        "name": group_name,
                        "cases": len(group_targets),
                        "workers": group_workers,
                        "elapsed_ms": int((time.perf_counter() - started_at) * 1000),
                    }
                )
                if group_error:
                    fatal_error = group_error
                    aborted = True
                    break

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
                    for case_result in group_targets
                ):
                    for case_result in active:
                        if case_result.status == CaseResult.Status.PENDING:
                            _apply_result(case_result, "skipped", "失败即停")
                    aborted = True
                    break
            if aborted:
                break

        _archive_allure(run, allure_dirs)
        if group_stats:
            options["groups"] = group_stats
            run.options = options
            run.save(update_fields=["options"])
        if ui_payloads:
            try:
                from apps.executions.services import (
                    collect_locator_hits,
                    collect_ui_artifacts,
                )

                collect_locator_hits(run)
                collect_ui_artifacts(run)
            except Exception:  # noqa: BLE001 - 产物登记失败不影响执行结果
                logger.exception("登记 UI 产物失败")
    finally:
        shutil.rmtree(workspace, ignore_errors=True)

    if not ui_payloads:
        shutil.rmtree(artifact_root, ignore_errors=True)
    return fatal_error
