"""UI 用例运行时：把 UI 步骤 AST 解释为 Playwright 操作。

定位策略：目标元素可引用元素库（element_id，由平台在构建执行载荷时展开为候选定位器），
也可直接内联写 locator/locators；多个候选按顺序尝试，首个命中者生效，
避免页面改版导致的单一定位器失效。
"""
from __future__ import annotations

import base64
import contextlib
import json
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from engine.runtime import _compare, _evaluate_when, render

try:  # allure 为执行引擎依赖，缺失时降级为无附件模式
    import allure
except ImportError:  # pragma: no cover
    allure = None

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import expect as expect_api
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - 未安装 playwright 时给出可读错误
    sync_playwright = None
    expect_api = None

    class PlaywrightError(Exception):
        """占位异常，保证未安装依赖时模块可导入。"""

    class PlaywrightTimeoutError(PlaywrightError):
        """占位超时异常。"""


BROWSERS = ("chromium", "firefox", "webkit")
DEFAULT_VIEWPORT = {"width": 1440, "height": 900}
# 产物文件名：引擎写入、平台登记、前端预览共用同一套约定，避免多处硬编码漂移
ARTIFACT_FILENAMES = {
    "screenshot": "failure.png",
    "trace": "trace.zip",
    "video": "video.webm",
    "locator_hits": "locator_hits.json",
    "steps": "steps.json",
}


@dataclass
class UiOptions:
    """UI 执行参数：环境级默认值 + 用例 ui_config 覆盖。"""

    browsers: tuple[str, ...] = BROWSERS
    headless: bool = True
    step_timeout: int = 10000
    navigation_timeout: int = 30000
    trace: bool = True
    video: bool = False
    slow_mo: int = 0
    viewport: dict = field(default_factory=dict)
    base_url: str = ""
    # 登录态复用：""=不复用，"auto"=读 state_dir 下的默认文件，其他=显式文件路径
    storage_state: str = ""
    # 登录态目录，由执行器按项目下发；save_state 动作写入这里
    state_dir: str = ""
    # 定位器命中记录，执行期间累积，供元素库统计主/备候选命中率
    locator_hits: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict | None) -> "UiOptions":
        data = data or {}
        browsers = tuple(
            str(item).lower() for item in (data.get("browsers") or BROWSERS)
            if str(item).lower() in BROWSERS
        ) or BROWSERS
        return cls(
            browsers=browsers,
            headless=bool(data.get("headless", True)),
            step_timeout=int(data.get("step_timeout") or 10000),
            navigation_timeout=int(data.get("navigation_timeout") or 30000),
            trace=bool(data.get("trace", True)),
            video=bool(data.get("video", False)),
            slow_mo=int(data.get("slow_mo") or 0),
            viewport=dict(data.get("viewport") or {}),
            base_url=str(data.get("base_url") or ""),
            storage_state=str(data.get("storage_state") or ""),
            state_dir=str(data.get("state_dir") or ""),
        )

    def viewport_size(self) -> dict:
        viewport = dict(DEFAULT_VIEWPORT)
        for key in ("width", "height"):
            if self.viewport.get(key):
                viewport[key] = int(self.viewport[key])
        return viewport

    def storage_state_path(self) -> str:
        """解析登录态文件路径，文件不存在时返回空字符串（按未登录执行）。"""
        raw = str(self.storage_state or "").strip()
        if not raw:
            return ""
        if raw.lower() == "auto":
            if not self.state_dir:
                return ""
            raw = str(Path(self.state_dir) / "session_state.json")
        return raw if Path(raw).is_file() else ""

    def default_state_file(self) -> str:
        """save_state 未指定 path 时的落盘位置。"""
        if not self.state_dir:
            return ""
        return str(Path(self.state_dir) / "session_state.json")


class UiBrowserPool:
    """按浏览器复用 Playwright 与 Browser 实例，降低 UI 用例的固定启动开销。

    pytest 同一进程内（含 xdist worker）共用一个池：browser 复用，
    browser context 仍按用例新建，用例间 Cookie/存储隔离不变。
    """

    def __init__(self) -> None:
        self._playwright = None
        self._browsers: dict[tuple, Any] = {}

    def _runtime(self):
        if self._playwright is None:
            if sync_playwright is None:
                raise AssertionError(
                    "未安装 playwright，请执行 pip install playwright && playwright install"
                )
            self._playwright = sync_playwright().start()
        return self._playwright

    def browser(self, name: str, options: UiOptions):
        """取（必要时启动）指定浏览器实例。"""
        key = (name, bool(options.headless), int(options.slow_mo or 0))
        cached = self._browsers.get(key)
        if cached is not None:
            try:
                if cached.is_connected():
                    return cached
            except PlaywrightError:
                pass
        runtime = self._runtime()
        browser_type = getattr(runtime, name, None)
        if browser_type is None:
            raise AssertionError(f"不支持的浏览器: {name}")
        launch_kwargs: dict[str, Any] = {"headless": options.headless}
        if options.slow_mo:
            launch_kwargs["slow_mo"] = options.slow_mo
        if name == "chromium":
            # 容器内以 root 运行时 Chromium 需要关闭沙箱
            launch_kwargs["args"] = ["--no-sandbox"]
        browser = browser_type.launch(**launch_kwargs)
        self._browsers[key] = browser
        return browser

    def close(self) -> None:
        for browser in list(self._browsers.values()):
            with contextlib.suppress(Exception):
                browser.close()
        self._browsers.clear()
        if self._playwright is not None:
            with contextlib.suppress(Exception):
                self._playwright.stop()
            self._playwright = None


def _launch_browser(runtime, browser_name: str, options: UiOptions):
    """独立启动一次浏览器（不复用时使用）。"""
    browser_type = getattr(runtime, browser_name, None)
    if browser_type is None:
        raise AssertionError(f"不支持的浏览器: {browser_name}")
    launch_kwargs: dict[str, Any] = {"headless": options.headless}
    if options.slow_mo:
        launch_kwargs["slow_mo"] = options.slow_mo
    if browser_name == "chromium":
        # 容器内以 root 运行时 Chromium 需要关闭沙箱
        launch_kwargs["args"] = ["--no-sandbox"]
    return browser_type.launch(**launch_kwargs)


def describe_locator(candidate: dict) -> str:
    locator_type = candidate.get("type") or "css"
    value = candidate.get("value") or ""
    name = candidate.get("name") or ""
    return f"{locator_type}={value}" + (f"[name={name}]" if name else "")


def build_locator(page, candidate: dict):
    """按定位器类型构造 Playwright Locator。"""
    locator_type = str(candidate.get("type") or "css").strip().lower()
    value = str(candidate.get("value") or "")
    exact = bool(candidate.get("exact"))
    if locator_type == "css":
        return page.locator(value)
    if locator_type == "xpath":
        return page.locator(f"xpath={value}")
    if locator_type == "text":
        return page.get_by_text(value, exact=exact)
    if locator_type == "role":
        name = candidate.get("name")
        return page.get_by_role(value, name=name or None, exact=exact)
    if locator_type == "placeholder":
        return page.get_by_placeholder(value, exact=exact)
    if locator_type == "label":
        return page.get_by_label(value, exact=exact)
    if locator_type == "testid":
        return page.get_by_test_id(value)
    if locator_type == "title":
        return page.get_by_title(value, exact=exact)
    if locator_type == "alt":
        return page.get_by_alt_text(value, exact=exact)
    raise AssertionError(f"不支持的定位器类型: {locator_type}")


def _target_candidates(target: dict | None) -> list[dict]:
    target = target or {}
    candidates = target.get("locators") or target.get("locator") or []
    if isinstance(candidates, dict):
        candidates = [candidates]
    return [item for item in candidates if isinstance(item, dict)]


def resolve_target(page, target: dict | None, options: UiOptions, require_present: bool = True):
    """依次尝试候选定位器，返回 (locator, 命中的候选定位器)。"""
    candidates = _target_candidates(target)
    if not candidates:
        raise AssertionError(
            "目标元素未配置定位器（可能引用的元素已被删除），请检查用例步骤"
        )
    failures: list[str] = []
    for index, candidate in enumerate(candidates):
        try:
            locator = build_locator(page, candidate)
        except (PlaywrightError, AssertionError) as exc:
            failures.append(f"{describe_locator(candidate)}: {exc}")
            continue
        if not require_present:
            _record_hit(options, target, index, candidates, candidate)
            return locator, candidate
        try:
            locator.first.wait_for(
                state="attached", timeout=min(options.step_timeout, 3000)
            )
        except PlaywrightTimeoutError:
            failures.append(f"{describe_locator(candidate)}: 未匹配到元素")
            continue
        _record_hit(options, target, index, candidates, candidate)
        return locator, candidate
    raise AssertionError(
        "定位元素失败，候选定位器均未命中：" + "；".join(failures)
    )


def _record_hit(options: UiOptions, target: dict, index: int, candidates: list, candidate: dict) -> None:
    """记录元素库候选命中情况，供命中率统计判断主定位器是否失效。"""
    element_id = (target or {}).get("element_id")
    if not element_id:
        return
    try:
        options.locator_hits.append(
            {
                "element_id": int(element_id),
                "element_name": (target or {}).get("element_name") or "",
                "index": index,
                "total": len(candidates),
                "locator": describe_locator(candidate),
                "fallback": index > 0,
            }
        )
    except (TypeError, ValueError):
        return


@contextlib.contextmanager
def _step_span(name: str):
    if allure is None:
        yield
    else:
        with allure.step(name):
            yield


def _attach(name: str, content, attachment_type=None) -> None:
    if allure is None:
        return
    try:
        allure.attach(
            content,
            name=name,
            attachment_type=attachment_type or allure.attachment_type.TEXT,
        )
    except Exception:  # noqa: BLE001 - 附件失败不影响用例结果
        return


def _attach_step_detail(action: str, step: dict) -> None:
    detail = {
        "action": action,
        "name": step.get("name") or "",
        "target": step.get("target") or {},
        "value": step.get("value"),
    }
    _attach(
        f"{action} 步骤快照",
        json.dumps(detail, ensure_ascii=False, indent=2, default=str),
        allure.attachment_type.JSON if allure else None,
    )


def _capture_screenshot(page) -> bytes | None:
    try:
        return page.screenshot(full_page=False)
    except (PlaywrightError, AssertionError):
        return None


def _save_bytes(path: Path, content: bytes) -> bool:
    """把 UI 产物写入本地目录，供平台内直接预览。"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return True
    except OSError:
        return False


def _attach_text(name: str, text: str) -> None:
    if not text:
        return
    _attach(name, text[:8000])


def _absolute_url(raw: str, base_url: str) -> str:
    if not raw:
        return base_url
    if raw.startswith(("http://", "https://", "file://", "about:")):
        return raw
    return urljoin((base_url or "").rstrip("/") + "/", raw.lstrip("/"))


def _run_steps(
    steps: list,
    page,
    options: UiOptions,
    context: dict,
    row: dict | None,
    base_url: str,
    phase: str = "",
    browser_context=None,
    on_step_done=None,
) -> None:
    """按顺序执行 UI 步骤，支持 wait_before / retry / repeat / when 控制。

    on_step_done(step, error, duration_ms) 用于步骤试运行收集逐步结果。
    """
    for index, step in enumerate(steps or [], start=1):
        if not isinstance(step, dict):
            continue
        if on_step_done is None:
            _run_one_step(
                step, index, page, options, context, row, base_url, phase, browser_context
            )
            continue
        started = time.perf_counter()
        try:
            _run_one_step(
                step, index, page, options, context, row, base_url, phase, browser_context
            )
        except AssertionError as exc:
            on_step_done(step, exc, int((time.perf_counter() - started) * 1000))
            raise
        on_step_done(step, None, int((time.perf_counter() - started) * 1000))


def _run_one_step(
    step: dict,
    index: int,
    page,
    options: UiOptions,
    context: dict,
    row: dict | None,
    base_url: str,
    phase: str = "",
    browser_context=None,
) -> None:
    """执行单个步骤，处理等待、条件、重复与重试。"""
    action = str(step.get("action") or "").strip().lower()
    step_name = step.get("name") or f"{phase}{action or '步骤'}{index}"
    wait_before = step.get("wait_before")
    if wait_before:
        try:
            page.wait_for_timeout(min(int(wait_before), 30000))
        except (TypeError, ValueError):
            pass
    try:
        should_run = _evaluate_when(step.get("when"), context, row)
    except AssertionError:
        should_run = False
    if not should_run:
        return
    try:
        repeat = max(1, int(step.get("repeat") or 1))
        retry = max(0, int(step.get("retry") or 0))
    except (TypeError, ValueError):
        repeat, retry = 1, 0
    for _ in range(repeat):
        for attempt in range(retry + 1):
            try:
                with _step_span(step_name):
                    _execute_step(
                        page,
                        action,
                        step,
                        options,
                        context,
                        row,
                        base_url,
                        browser_context,
                    )
                break
            except AssertionError:
                if attempt >= retry:
                    raise
            except PlaywrightError as exc:
                # 浏览器层异常统一转为断言失败，便于报告归类
                if attempt >= retry:
                    raise AssertionError(f"[{step_name}] 浏览器操作失败: {exc}") from exc


def _execute_step(
    page,
    action: str,
    step: dict,
    options: UiOptions,
    context: dict,
    row: dict | None,
    base_url: str,
    browser_context=None,
) -> None:
    timeout = int(step.get("timeout") or options.step_timeout)
    navigation_timeout = int(step.get("timeout") or options.navigation_timeout)
    target = step.get("target") or {}
    raw_value = step.get("value")
    value = render(raw_value, context, row) if raw_value is not None else None

    if action == "goto":
        url = _absolute_url(render(step.get("url") or step.get("path") or "", context, row), base_url)
        page.goto(url, wait_until=step.get("wait_until") or "load", timeout=navigation_timeout)
        return
    if action == "reload":
        page.reload(wait_until=step.get("wait_until") or "load", timeout=navigation_timeout)
        return
    if action == "back":
        page.go_back(timeout=navigation_timeout)
        return
    if action == "forward":
        page.go_forward(timeout=navigation_timeout)
        return
    if action == "wait":
        page.wait_for_timeout(min(int(step.get("ms") or 0), 30000))
        return
    if action == "screenshot":
        shot = page.screenshot(full_page=bool(step.get("full_page")))
        if allure is not None:
            _attach(step.get("name") or "用例截图", shot, allure.attachment_type.PNG)
        return
    if action == "save_state":
        # 保存登录态：后续用例按 ui_config.storage_state 自动注入，省去重复登录
        if browser_context is None:
            raise AssertionError(f"[{step.get('name') or action}] 当前执行环境不支持保存登录态")
        raw_path = str(render(step.get("path") or "", context, row) or "").strip()
        if not raw_path:
            raw_path = options.default_state_file()
            if not raw_path:
                raise AssertionError(
                    f"[{step.get('name') or action}] 未配置登录态目录（state_dir），无法保存"
                )
        elif not Path(raw_path).is_absolute():
            raw_path = str(Path(options.state_dir or ".") / raw_path)
        state_file = Path(raw_path)
        state_file.parent.mkdir(parents=True, exist_ok=True)
        browser_context.storage_state(path=str(state_file))
        context["ui_state_file"] = str(state_file)
        return
    if action == "press" and not target:
        page.keyboard.press(str(render(step.get("key") or "", context, row)))
        return
    if action == "expect":
        _expect(page, step, options, context, row, timeout)
        return
    if action == "extract":
        _extract(page, step, options, context, row, timeout)
        return
    if action == "scroll" and not target:
        page.evaluate("(y) => window.scrollBy(0, y)", int(step.get("y") or 0))
        return

    locator, candidate = resolve_target(page, target, options)
    _attach_step_detail(action, {**step, "matched_locator": describe_locator(candidate)})

    if action == "click":
        locator.first.click(timeout=timeout)
    elif action == "fill":
        locator.first.fill("" if value is None else str(value), timeout=timeout)
    elif action == "select":
        if step.get("label") is not None:
            locator.first.select_option(
                label=str(render(step["label"], context, row)), timeout=timeout
            )
        elif step.get("index") is not None:
            locator.first.select_option(index=int(step["index"]), timeout=timeout)
        else:
            locator.first.select_option(value=str(value), timeout=timeout)
    elif action == "check":
        locator.first.check(timeout=timeout)
    elif action == "uncheck":
        locator.first.uncheck(timeout=timeout)
    elif action == "hover":
        locator.first.hover(timeout=timeout)
    elif action == "press":
        locator.first.press(
            str(render(step.get("key") or "", context, row)), timeout=timeout
        )
    elif action == "wait_for":
        locator.first.wait_for(state=step.get("state") or "visible", timeout=timeout)
    elif action == "scroll":
        locator.first.scroll_into_view_if_needed(timeout=timeout)
    elif action == "upload":
        files = render(step.get("files") or [], context, row)
        if isinstance(files, str):
            files = [files]
        locator.first.set_input_files(files, timeout=timeout)
    else:
        raise AssertionError(f"[{step.get('name') or action}] 不支持的 UI 动作: {action}")


def _expect(
    page,
    step: dict,
    options: UiOptions,
    context: dict,
    row: dict | None,
    timeout: int,
) -> None:
    assertion = step.get("assert") or {}
    expect_type = str(assertion.get("type") or "").strip().lower()
    operator = str(assertion.get("op") or "eq").strip().lower()
    expected = (
        render(assertion.get("expected"), context, row)
        if assertion.get("expected") is not None
        else None
    )
    label = step.get("name") or f"断言 {expect_type}"

    if expect_type in ("url", "title"):
        text = str(expected)
        exact = operator in ("eq", "ne")
        pattern = text if exact else re.compile(r".*" + re.escape(text) + r".*")
        negate = operator in ("ne", "not_contains")
        if expect_type == "url":
            matcher = (
                expect_api(page).not_to_have_url if negate else expect_api(page).to_have_url
            )
        else:
            matcher = (
                expect_api(page).not_to_have_title
                if negate
                else expect_api(page).to_have_title
            )
        matcher(pattern, timeout=timeout)
        return

    locator, _candidate = resolve_target(
        page,
        step.get("target"),
        options,
        require_present=expect_type not in ("hidden", "count"),
    )
    target = locator.first

    if expect_type == "visible":
        expect_api(target).to_be_visible(timeout=timeout)
    elif expect_type == "hidden":
        expect_api(target).to_be_hidden(timeout=timeout)
    elif expect_type == "attached":
        expect_api(target).to_be_attached(timeout=timeout)
    elif expect_type == "enabled":
        expect_api(target).to_be_enabled(timeout=timeout)
    elif expect_type == "disabled":
        expect_api(target).to_be_disabled(timeout=timeout)
    elif expect_type == "checked":
        expect_api(target).to_be_checked(timeout=timeout)
    elif expect_type == "text_contains":
        expect_api(target).to_contain_text(str(expected), timeout=timeout)
    elif expect_type == "text_equals":
        expect_api(target).to_have_text(str(expected), timeout=timeout)
    elif expect_type == "value":
        expect_api(target).to_have_value(str(expected), timeout=timeout)
    elif expect_type == "value_contains":
        expect_api(target).to_have_value(
            re.compile(r".*" + re.escape(str(expected)) + r".*"), timeout=timeout
        )
    elif expect_type == "attribute":
        attribute = assertion.get("name") or "value"
        if operator in ("contains", "not_contains"):
            expect_api(target).to_have_attribute(
                attribute,
                re.compile(r".*" + re.escape(str(expected)) + r".*"),
                timeout=timeout,
            )
        else:
            expect_api(target).to_have_attribute(
                attribute, str(expected), timeout=timeout
            )
    elif expect_type == "count":
        expected_count = int(expected)
        if operator == "eq":
            expect_api(locator).to_have_count(expected_count, timeout=timeout)
        else:
            deadline = time.time() + timeout / 1000
            actual = 0
            while True:
                actual = locator.count()
                if _compare(actual, operator, expected_count):
                    return
                if time.time() >= deadline:
                    break
                page.wait_for_timeout(200)
            raise AssertionError(
                f"[{label}] 元素数量期望 {operator} {expected_count}，实际 {actual}"
            )
    else:
        raise AssertionError(f"[{label}] 不支持的断言类型: {expect_type}")


def _extract(
    page,
    step: dict,
    options: UiOptions,
    context: dict,
    row: dict | None,
    timeout: int,
) -> None:
    name = str(step.get("name") or "").strip()
    if not name:
        raise AssertionError("提取变量缺少 name")
    source = str(step.get("source") or "text").strip().lower()
    if source == "url":
        context[name] = page.url
        return
    if source == "title":
        context[name] = page.title()
        return

    locator, _candidate = resolve_target(page, step.get("target"), options)
    target = locator.first
    if source == "attribute":
        extracted = target.get_attribute(
            str(render(step.get("attribute") or "value", context, row)), timeout=timeout
        )
    elif source == "value":
        extracted = target.input_value(timeout=timeout)
    elif source == "html":
        extracted = target.inner_html(timeout=timeout)
    elif source == "count":
        extracted = locator.count()
    else:
        extracted = target.inner_text(timeout=timeout)
    if extracted is None:
        raise AssertionError(f"变量提取失败: {name}")
    context[name] = extracted


def _video_path(page) -> str | None:
    try:
        video = page.video
        return video.path() if video else None
    except (PlaywrightError, AttributeError):
        return None


def _dump_locator_hits(options: UiOptions, path: Path | None) -> None:
    """把本次执行命中的候选定位器写入产物目录，供元素库统计命中率。"""
    if path is None or not options.locator_hits:
        return
    try:
        _save_bytes(
            path,
            json.dumps(options.locator_hits, ensure_ascii=False, indent=2).encode("utf-8"),
        )
    except (TypeError, ValueError):
        return


def _dump_step_records(records: list[dict], path: Path | None) -> None:
    """把逐步执行结果写入产物目录，供报告展示「失败停在第几步」。"""
    if path is None or not records:
        return
    try:
        _save_bytes(
            path, json.dumps(records, ensure_ascii=False, indent=2).encode("utf-8")
        )
    except (TypeError, ValueError):
        return


def _login_state_hint(page, storage_state: str) -> str:
    """登录态会话过期时页面通常被重定向回登录页，给出可操作提示避免误判为元素失效。"""
    if not storage_state:
        return ""
    try:
        url = str(page.url or "")
    except PlaywrightError:
        return ""
    lowered = url.lower()
    if not any(key in lowered for key in ("login", "signin", "sign-in", "passport")):
        return ""
    return (
        f"\n[提示] 页面停留在登录页（{url}），登录态可能已过期："
        "可清理 var/ui-sessions 下的会话文件重新生成，或在执行选项中选择本次不复用登录态"
    )


def run_ui_case(
    case: dict,
    env_context: dict | None,
    row: dict | None = None,
    browser: str | None = None,
    pool: "UiBrowserPool | None" = None,
    on_step_done=None,
) -> dict:
    """执行一条 UI 用例（含前置/后置步骤），返回提取到的变量上下文。

    pool 传入时复用其中的浏览器实例（仅 context 按用例新建），否则独立启动浏览器；
    on_step_done 供步骤试运行收集逐步执行结果。
    """
    if sync_playwright is None:
        raise AssertionError(
            "未安装 playwright，请执行 pip install playwright && playwright install"
        )
    env = env_context or {}
    case_ui = case.get("ui_config") or {}
    options = UiOptions.from_dict({**(env.get("ui") or {}), **case_ui})
    browser_name = str(browser or options.browsers[0]).lower()
    if browser_name not in BROWSERS:
        raise AssertionError(f"不支持的浏览器: {browser_name}")

    steps = case.get("steps") or []
    setup_steps = case.get("setup_steps") or []
    teardown_steps = case.get("teardown_steps") or []
    if not steps and not setup_steps:
        raise AssertionError("用例未配置执行步骤")

    context: dict[str, Any] = dict(env.get("variables") or {})
    context.update(case.get("variables") or {})
    if row:
        context.update({str(key): value for key, value in row.items()})
    base_url = options.base_url or env.get("base_url") or ""

    # 平台侧产物目录：{artifacts_dir}/{case_id}/{browser}/，用于报告内预览
    artifacts_dir = str((env.get("ui") or {}).get("artifacts_dir") or "")

    def artifact_target(filename: str) -> Path | None:
        if not artifacts_dir:
            return None
        return Path(artifacts_dir) / str(case.get("id")) / browser_name / filename

    # 逐步结果：既落盘给报告展示，也继续回调外部（试运行需要实时拿到）
    step_records: list[dict] = []

    def record_step(step: dict, error, duration_ms: int) -> None:
        step_records.append(
            {
                "action": str(step.get("action") or ""),
                "name": step.get("name") or "",
                "status": "failed" if error is not None else "passed",
                "duration_ms": duration_ms,
                "message": str(error or "")[:1000],
            }
        )
        if on_step_done is not None:
            on_step_done(step, error, duration_ms)

    def run_in(browser_instance) -> None:
        """在给定浏览器实例上跑完前置/主体/后置步骤，并归档失败产物。"""
        viewport = options.viewport_size()
        failure: AssertionError | None = None
        trace_path: str | None = None
        trace_tmp_dir: Path | None = None
        video_dir: str | None = None
        console_errors: list[str] = []
        context_kwargs: dict[str, Any] = {
            "viewport": viewport,
            "ignore_https_errors": not bool(env.get("verify_ssl", True)),
        }
        # 登录态复用：文件存在才注入，避免首次执行时因缺文件报错
        storage_state = options.storage_state_path()
        if storage_state:
            context_kwargs["storage_state"] = storage_state
        if options.video:
            video_dir = tempfile.mkdtemp(prefix="ui_video_")
            context_kwargs["record_video_dir"] = video_dir
        browser_context = browser_instance.new_context(**context_kwargs)
        page = browser_context.new_page()
        page.set_default_timeout(options.step_timeout)
        page.set_default_navigation_timeout(options.navigation_timeout)
        page.on("pageerror", lambda exc: console_errors.append(str(exc)))
        if options.trace:
            browser_context.tracing.start(
                screenshots=True, snapshots=True, sources=False
            )
        try:
            try:
                _run_steps(
                    setup_steps,
                    page,
                    options,
                    context,
                    row,
                    base_url,
                    "前置",
                    browser_context,
                    record_step,
                )
                _run_steps(
                    steps,
                    page,
                    options,
                    context,
                    row,
                    base_url,
                    "",
                    browser_context,
                    record_step,
                )
            except AssertionError as exc:
                failure = exc
                shot = _capture_screenshot(page)
                if shot is not None:
                    if allure is not None:
                        _attach("失败截图", shot, allure.attachment_type.PNG)
                    target = artifact_target(ARTIFACT_FILENAMES["screenshot"])
                    if target is not None:
                        _save_bytes(target, shot)
                _attach_text("页面脚本异常", "\n".join(console_errors))
                hint = _login_state_hint(page, storage_state)
                if hint:
                    raise AssertionError(f"{exc}{hint}") from exc
                raise
            finally:
                if teardown_steps:
                    try:
                        _run_steps(
                            teardown_steps,
                            page,
                            options,
                            context,
                            row,
                            base_url,
                            "后置",
                            browser_context,
                        )
                    except AssertionError:
                        if failure is None:
                            raise
        finally:
            if options.trace:
                trace_tmp_dir = Path(tempfile.mkdtemp(prefix="ui_trace_"))
                trace_file = trace_tmp_dir / (
                    f"trace_{case.get('id')}_{browser_name}.zip"
                )
                try:
                    browser_context.tracing.stop(path=str(trace_file))
                    trace_path = str(trace_file)
                except PlaywrightError:
                    trace_path = None
            video_path = _video_path(page)
            browser_context.close()
            if failure is not None:
                if trace_path and Path(trace_path).exists():
                    content = Path(trace_path).read_bytes()
                    _attach(
                        f"trace-{browser_name}",
                        content,
                        allure.attachment_type.ZIP if allure else None,
                    )
                    target = artifact_target(ARTIFACT_FILENAMES["trace"])
                    if target is not None:
                        _save_bytes(target, content)
                if video_path and Path(video_path).exists():
                    content = Path(video_path).read_bytes()
                    _attach(
                        f"录屏-{browser_name}",
                        content,
                        getattr(allure.attachment_type, "WEBM", None) if allure else None,
                    )
                    target = artifact_target(ARTIFACT_FILENAMES["video"])
                    if target is not None:
                        _save_bytes(target, content)
            # 临时 trace / 录屏目录用完即删，避免长时间运行堆积磁盘
            for temp in (trace_tmp_dir, Path(video_dir) if video_dir else None):
                if temp is not None:
                    shutil.rmtree(temp, ignore_errors=True)

    try:
        if pool is not None:
            run_in(pool.browser(browser_name, options))
        else:
            with sync_playwright() as runtime:
                browser_instance = _launch_browser(runtime, browser_name, options)
                try:
                    run_in(browser_instance)
                finally:
                    browser_instance.close()
    finally:
        _dump_locator_hits(options, artifact_target(ARTIFACT_FILENAMES["locator_hits"]))
        _dump_step_records(step_records, artifact_target(ARTIFACT_FILENAMES["steps"]))

    return context


def dry_run_ui_steps(
    case: dict,
    env_context: dict | None,
    steps: list | None = None,
    row: dict | None = None,
    browser: str = "chromium",
) -> dict:
    """步骤试运行：同步执行选中步骤，逐步返回结果与失败截图（base64）。

    用于编排时快速验证单步/部分步骤，不落库、不产生正式执行记录。
    """
    selected = list(steps if steps is not None else (case.get("steps") or []))
    env = dict(env_context or {})
    ui_env = dict(env.get("ui") or {})
    tmp_dir = Path(tempfile.mkdtemp(prefix="ui_dryrun_"))
    ui_env["artifacts_dir"] = str(tmp_dir)
    ui_env["trace"] = False
    ui_env["video"] = False
    env["ui"] = ui_env
    case_id = case.get("id") or 0
    trial_case = {
        "id": case_id,
        "name": case.get("name") or "试运行",
        "variables": case.get("variables") or {},
        "ui_config": {**(case.get("ui_config") or {}), "trace": False, "video": False},
        "steps": selected,
        "setup_steps": case.get("setup_steps") or [],
        "teardown_steps": [],
    }
    results: list[dict] = []

    def record(step: dict, error, duration_ms: int) -> None:
        results.append(
            {
                "index": len(results) + 1,
                "action": str(step.get("action") or ""),
                "name": step.get("name") or "",
                "status": "failed" if error is not None else "passed",
                "duration_ms": duration_ms,
                "message": str(error or "")[:1000],
            }
        )

    started = time.perf_counter()
    failure = ""
    variables: dict = {}
    try:
        variables = run_ui_case(trial_case, env, row, browser, on_step_done=record)
    except AssertionError as exc:
        failure = str(exc)
    except PlaywrightError as exc:
        failure = str(exc)

    screenshot = ""
    shot_path = tmp_dir / str(case_id) / browser / ARTIFACT_FILENAMES["screenshot"]
    if shot_path.is_file():
        try:
            screenshot = "data:image/png;base64," + base64.b64encode(
                shot_path.read_bytes()
            ).decode("ascii")
        except (OSError, ValueError):
            screenshot = ""
    with contextlib.suppress(OSError):
        import shutil

        shutil.rmtree(tmp_dir, ignore_errors=True)
    return {
        "browser": browser,
        "passed": not failure and all(item["status"] == "passed" for item in results),
        "message": failure[:1000],
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "results": results,
        "screenshot": screenshot,
        "variables": {
            str(key): value
            for key, value in (variables or {}).items()
            if isinstance(value, (str, int, float, bool))
        },
    }


def probe_locators(
    url: str,
    locators: list[dict],
    browser: str = "chromium",
    timeout: int = 3000,
    pool: "UiBrowserPool | None" = None,
) -> dict:
    """试定位：在真实浏览器中逐候选验证定位器，用于保存元素前实时校验。

    返回每个候选的命中数量、可见性、标签名与文本，便于前端高亮可用定位器。
    批量巡检时传入 pool 可复用浏览器，避免每个元素都冷启动一次。
    """
    if sync_playwright is None:
        raise AssertionError(
            "未安装 playwright，请执行 pip install playwright && playwright install"
        )
    browser_name = str(browser or "chromium").lower()
    if browser_name not in BROWSERS:
        raise AssertionError(f"不支持的浏览器: {browser_name}")
    per_candidate_timeout = max(500, min(int(timeout or 3000), 15000))
    started = time.perf_counter()
    results: list[dict] = []
    navigation_error = ""
    final_url = url
    title = ""

    def inspect(browser_instance) -> None:
        """在给定浏览器实例上逐候选验证定位器。"""
        nonlocal navigation_error, final_url, title
        browser_context = browser_instance.new_context(
            viewport=dict(DEFAULT_VIEWPORT), ignore_https_errors=True
        )
        page = browser_context.new_page()
        page.set_default_timeout(per_candidate_timeout)
        page.set_default_navigation_timeout(max(per_candidate_timeout, 15000))
        try:
            page.goto(
                url, wait_until="load", timeout=max(per_candidate_timeout, 15000)
            )
        except PlaywrightError as exc:
            navigation_error = str(exc)
        final_url = page.url
        try:
            title = page.title()
        except PlaywrightError:
            title = ""

        for index, candidate in enumerate(locators, start=1):
            entry = {
                "index": index,
                "locator": candidate,
                "description": describe_locator(candidate),
                "matched": False,
                "count": 0,
                "visible": False,
                "tag": "",
                "text": "",
                "error": "",
            }
            try:
                locator = build_locator(page, candidate)
                count = locator.count()
                entry["count"] = count
                entry["matched"] = count > 0
                if count:
                    first = locator.first
                    try:
                        entry["visible"] = first.is_visible()
                        entry["tag"] = first.evaluate(
                            "el => el.tagName.toLowerCase()"
                        ) or ""
                        entry["text"] = (first.inner_text() or "")[:200]
                    except (PlaywrightError, AssertionError):
                        pass
            except (PlaywrightError, AssertionError) as exc:
                entry["error"] = str(exc)
            results.append(entry)
        browser_context.close()

    if pool is not None:
        probe_options = UiOptions(browsers=(browser_name,), headless=True)
        inspect(pool.browser(browser_name, probe_options))
    else:
        with sync_playwright() as runtime:
            browser_instance = _launch_browser(
                runtime, browser_name, UiOptions(browsers=(browser_name,), headless=True)
            )
            try:
                inspect(browser_instance)
            finally:
                browser_instance.close()

    return {
        "url": url,
        "final_url": final_url,
        "title": title,
        "browser": browser_name,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "navigation_error": navigation_error,
        "results": results,
    }
