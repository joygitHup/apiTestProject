"""JSON AST 用例运行时：把编排步骤解释为 requests 调用，并接入 Allure。"""
from __future__ import annotations

import json
import random
import re
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import requests
from jsonpath_ng.ext import parse as parse_jsonpath

try:  # allure 为执行引擎依赖，缺失时降级为无附件模式
    import allure
except ImportError:  # pragma: no cover
    allure = None

TEMPLATE_RE = re.compile(r"\{\{\s*(\$?[\w.\-]+)\s*\}\}|\$\{\s*([\w.\-]+)\s*\}")

DYNAMIC_VARIABLES = {"$timestamp", "$uuid", "$randomInt", "$randomString"}


@dataclass
class EnvContext:
    """执行环境上下文（由平台注入，密钥在运行时解密）。"""

    base_url: str = ""
    timeout: float = 30
    verify_ssl: bool = True
    headers: dict = field(default_factory=dict)
    variables: dict = field(default_factory=dict)
    auth: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "EnvContext":
        return cls(
            base_url=data.get("base_url") or "",
            timeout=data.get("timeout") or 30,
            verify_ssl=bool(data.get("verify_ssl", True)),
            headers=data.get("headers") or {},
            variables=data.get("variables") or {},
            auth=data.get("auth") or {},
        )


def dynamic_value(name: str) -> str:
    """内置动态变量：时间戳、UUID、随机数与随机字符串。"""
    if name == "$timestamp":
        return str(int(time.time() * 1000))
    if name == "$uuid":
        return str(uuid.uuid4())
    if name == "$randomInt":
        return str(random.randint(0, 1_000_000))
    if name == "$randomString":
        return uuid.uuid4().hex[:10]
    raise AssertionError(f"未知动态变量: {name}")


def render(value: Any, context: dict, row: dict | None = None) -> Any:
    """渲染 {{var}} / ${var} 变量占位符，支持嵌套 dict/list。

    - {{$timestamp}} / {{$uuid}} / {{$randomInt}} / {{$randomString}} 为内置动态值
    - {{row.xxx}} 读取当前数据驱动行
    """
    if isinstance(value, str):
        def replace(match: re.Match) -> str:
            key = match.group(1) or match.group(2)
            if key.startswith("$"):
                return dynamic_value(key)
            if key.startswith("row."):
                row_key = key[4:]
                if row and row_key in row:
                    return str(row[row_key])
                raise AssertionError(f"数据行字段未定义: {row_key}")
            if key in context:
                return str(context[key])
            raise AssertionError(f"变量未定义: {key}")

        return TEMPLATE_RE.sub(replace, value)
    if isinstance(value, dict):
        return {key: render(item, context, row) for key, item in value.items()}
    if isinstance(value, list):
        return [render(item, context, row) for item in value]
    return value


def jsonpath_value(payload: Any, expression: str) -> Any:
    try:
        matches = parse_jsonpath(expression).find(payload)
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"JSONPath 表达式非法: {expression} ({exc})") from exc
    return matches[0].value if matches else None


def _compare(actual: Any, operator: str, expected: Any) -> bool:
    operator = (operator or "eq").lower()
    if operator == "eq":
        return actual == expected
    if operator == "ne":
        return actual != expected
    if operator == "in":
        return actual in (expected or [])
    if operator == "not_in":
        return actual not in (expected or [])
    if operator == "contains":
        return expected in actual if actual is not None else False
    if operator == "gt":
        return actual is not None and actual > expected
    if operator == "gte":
        return actual is not None and actual >= expected
    if operator == "lt":
        return actual is not None and actual < expected
    if operator == "lte":
        return actual is not None and actual <= expected
    raise AssertionError(f"不支持的比较符: {operator}")


def _response_json(response: requests.Response):
    try:
        return response.json()
    except ValueError:
        return None


def _json_schema_error(payload: Any, schema: Any) -> str | None:
    """轻量 JSON Schema 校验，覆盖执行引擎常用的 type/required/properties/items/enum。"""
    if not isinstance(schema, dict):
        return None
    expected_type = schema.get("type")
    if expected_type and expected_type != "any":
        if expected_type == "object":
            ok = isinstance(payload, dict)
        elif expected_type == "array":
            ok = isinstance(payload, list)
        elif expected_type == "string":
            ok = isinstance(payload, str)
        elif expected_type == "integer":
            ok = isinstance(payload, int) and not isinstance(payload, bool)
        elif expected_type == "number":
            ok = isinstance(payload, (int, float)) and not isinstance(payload, bool)
        elif expected_type == "boolean":
            ok = isinstance(payload, bool)
        elif expected_type == "null":
            ok = payload is None
        else:
            ok = True
        if not ok:
            return f"类型应为 {expected_type}，实际为 {type(payload).__name__}"
    if "enum" in schema and payload not in (schema.get("enum") or []):
        return f"取值 {payload!r} 不在枚举 {schema.get('enum')} 内"
    if isinstance(payload, dict):
        for name in schema.get("required") or []:
            if name not in payload:
                return f"缺少必需字段 {name}"
        for name, sub_schema in (schema.get("properties") or {}).items():
            if name in payload:
                error = _json_schema_error(payload[name], sub_schema)
                if error:
                    return f"{name}: {error}"
    if isinstance(payload, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(payload):
            error = _json_schema_error(item, schema["items"])
            if error:
                return f"[{index}]: {error}"
    return None


def xpath_value(text: str, expression: str) -> Any:
    """从 XML 响应中取第一个匹配节点文本；表达式非法时抛断言异常。"""
    try:
        root = ET.fromstring(text or "")
    except ET.ParseError as exc:
        raise AssertionError(f"响应内容不是合法 XML: {exc}") from exc
    try:
        matches = root.findall(expression)
    except SyntaxError as exc:
        raise AssertionError(f"XPath 表达式非法: {expression} ({exc})") from exc
    if not matches:
        return None
    node = matches[0]
    return node.text if node.text is not None else node


def evaluate_assertion(
    assertion: dict,
    response: requests.Response,
    elapsed_ms: int,
    context: dict | None = None,
    row: dict | None = None,
) -> tuple[bool, str]:
    """返回 (是否通过, 失败描述)；断言字段支持数据行占位符。

    `skip_if_empty=True` 的断言用于「正向/异常行共用同一组断言」的场景：
    占位符在当前数据行没有值（或变量未定义）时跳过该校验。
    """
    merged_context = {**(context or {}), **(row or {})}
    if assertion.get("skip_if_empty"):
        try:
            guard = render(
                assertion.get("expected", assertion.get("expect")), merged_context, row
            )
        except AssertionError:  # 变量或数据行字段未定义，视为该行不需要校验
            return True, ""
        if guard is None or str(guard).strip() == "":
            return True, ""
    if merged_context:
        assertion = render(assertion, merged_context, row)
    assertion_type = assertion.get("type")
    operator = assertion.get("op") or "eq"
    expected = assertion.get("expected", assertion.get("expect"))
    expression = assertion.get("expr") or assertion.get("jsonpath")

    if assertion_type == "status_code":
        actual = response.status_code
        expected = int(expected) if expected is not None else 200
        label = "状态码"
    elif assertion_type == "jsonpath":
        body = _response_json(response)
        actual = jsonpath_value(body, expression) if body is not None else None
        label = f"JSONPath {expression}"
    elif assertion_type == "header":
        header_name = assertion.get("name") or expression
        actual = response.headers.get(header_name)
        label = f"响应头 {header_name}"
    elif assertion_type == "response_time":
        actual = elapsed_ms
        expected = int(expected) if expected is not None else 3000
        label = "响应时间(ms)"
    elif assertion_type == "contains":
        actual = response.text
        label = "响应内容"
    elif assertion_type == "json_schema":
        schema = assertion.get("schema") or expected or {}
        error = _json_schema_error(_response_json(response), schema)
        if error:
            return False, f"JSON Schema 校验失败: {error}"
        return True, ""
    elif assertion_type == "regex":
        pattern = assertion.get("pattern") or expression or str(expected or "")
        matched = bool(re.search(pattern, response.text or ""))
        if operator == "ne":
            return (
                (not matched),
                "" if not matched else f"响应内容不应匹配正则 {pattern}",
            )
        return (matched, "" if matched else f"响应内容未匹配正则 {pattern}")
    elif assertion_type == "xpath":
        actual = xpath_value(response.text, expression)
        label = f"XPath {expression}"
    else:
        return False, f"不支持的断言类型: {assertion_type}"

    if _compare(actual, operator, expected):
        return True, ""
    return False, f"{label} 期望 {operator} {expected!r}，实际 {actual!r}"


_OAUTH_TOKENS: dict[str, tuple[str, float]] = {}


def _oauth2_token(auth: dict, context: dict) -> str:
    """OAuth2 client_credentials 获取访问令牌，进程内按有效期缓存。"""
    token_url = auth.get("token_url") or ""
    if not token_url:
        return ""
    cache_key = f"{token_url}|{auth.get('client_id') or ''}"
    cached = _OAUTH_TOKENS.get(cache_key)
    if cached and cached[1] > time.time():
        return cached[0]
    form = {"grant_type": "client_credentials"}
    if auth.get("scope"):
        form["scope"] = render(auth["scope"], context)
    try:
        response = requests.post(
            render(token_url, context),
            data=form,
            auth=(
                render(auth.get("client_id") or "", context),
                render(auth.get("client_secret") or "", context),
            ),
            timeout=float(auth.get("timeout") or 15),
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise AssertionError(f"OAuth2 获取令牌失败: {exc}") from exc
    token = payload.get("access_token")
    if not token:
        raise AssertionError("OAuth2 获取令牌失败: 响应缺少 access_token")
    expires_in = int(payload.get("expires_in") or 3600)
    _OAUTH_TOKENS[cache_key] = (token, time.time() + max(0, expires_in - 30))
    return token


def _resolve_auth(auth: dict, headers: dict, context: dict):
    auth = auth or {}
    auth_type = auth.get("type") or "none"
    if auth_type == "bearer" and auth.get("token"):
        headers.setdefault("Authorization", f"Bearer {render(auth['token'], context)}")
    elif auth_type == "api_key" and auth.get("api_key"):
        headers.setdefault(auth.get("header") or "X-API-Key", render(auth["api_key"], context))
    elif auth_type == "basic" and auth.get("username") is not None:
        return (
            render(auth.get("username") or "", context),
            render(auth.get("password") or "", context),
        )
    elif auth_type == "oauth2":
        token = auth.get("token") or _oauth2_token(auth, context)
        if token:
            headers.setdefault("Authorization", f"Bearer {token}")
    return None


def _attach_step(
    step_name: str,
    method: str,
    url: str,
    headers: dict,
    params: dict,
    body: Any,
    response: requests.Response,
    elapsed_ms: int,
) -> None:
    if allure is None:
        return
    attachment = {
        "request": {
            "method": method,
            "url": url,
            "headers": headers,
            "params": params,
            "body": body,
        },
        "response": {
            "status_code": response.status_code,
            "headers": dict(response.headers),
            "body": response.text[:5000],
        },
        "elapsed_ms": elapsed_ms,
    }
    allure.attach(
        json.dumps(attachment, ensure_ascii=False, indent=2, default=str),
        name=f"{step_name} 请求响应",
        attachment_type=allure.attachment_type.JSON,
    )


def _extract_value(response: requests.Response, rule: dict) -> Any:
    source = rule.get("source") or "body"
    expression = rule.get("expr") or rule.get("jsonpath") or ""
    if source == "header":
        value = response.headers.get(expression)
    elif source == "status_code":
        value = response.status_code
    else:
        value = jsonpath_value(_response_json(response), expression)
    if value is None:
        raise AssertionError(f"变量提取失败: {rule.get('name') or expression}")
    return value


def _strip_quotes(value: str) -> str:
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _evaluate_when(condition: Any, context: dict, row: dict | None = None) -> bool:
    """步骤条件表达式：支持 `变量 == 值` / `变量 != 值` 与真值判断。"""
    if condition is None or condition is True:
        return True
    if isinstance(condition, bool):
        return condition
    expression = str(condition).strip()
    if not expression:
        return True
    for operator in ("==", "!="):
        if operator in expression:
            left, right = expression.split(operator, 1)
            left_value = _strip_quotes(render(left.strip(), context, row))
            right_value = _strip_quotes(render(right.strip(), context, row))
            return (
                left_value == right_value
                if operator == "=="
                else left_value != right_value
            )
    value = _strip_quotes(render(expression, context, row)).strip().lower()
    return value not in ("", "0", "false", "none", "null", "no")


def _execute_step(
    step: dict,
    step_name: str,
    session: requests.Session,
    env: EnvContext,
    context: dict,
    row: dict | None = None,
) -> None:
    method = (step.get("method") or "GET").upper()
    path = step.get("path") or ""
    if not path:
        raise AssertionError(f"[{step_name}] 缺少请求路径")

    if path.startswith(("http://", "https://")):
        url = render(path, context, row)
    else:
        url = urljoin(
            env.base_url.rstrip("/") + "/",
            render(path, context, row).lstrip("/"),
        )

    headers = render({**env.headers, **(step.get("headers") or {})}, context, row)
    params = render(step.get("params") or step.get("query") or {}, context, row)
    json_body = step.get("json", step.get("body"))
    raw_data = step.get("data")
    timeout = step.get("timeout") or env.timeout
    auth = _resolve_auth(env.auth, headers, context)

    rendered_body = render(json_body, context, row) if json_body is not None else None
    started = time.perf_counter()
    try:
        response = session.request(
            method,
            url,
            headers=headers,
            params=params or None,
            json=rendered_body,
            data=render(raw_data, context, row) if raw_data is not None else None,
            timeout=timeout,
            verify=env.verify_ssl,
            auth=auth,
        )
    except requests.RequestException as exc:
        raise AssertionError(f"[{step_name}] 请求异常: {exc}") from exc
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    _attach_step(
        step_name,
        method,
        url,
        headers,
        params,
        rendered_body,
        response,
        elapsed_ms,
    )

    failures = []
    for assertion in step.get("assertions") or []:
        passed, detail = evaluate_assertion(
            assertion, response, elapsed_ms, context, row
        )
        if not passed:
            failures.append(detail)
    if failures:
        raise AssertionError(f"[{step_name}] " + "；".join(failures))

    for rule in step.get("extract") or []:
        name = rule.get("name")
        if not name:
            raise AssertionError(f"[{step_name}] 变量提取缺少 name")
        context[name] = _extract_value(response, render(rule, context, row))


def _run_steps(
    steps: list,
    session: requests.Session,
    env: EnvContext,
    context: dict,
    row: dict | None = None,
    phase: str = "",
) -> None:
    """按顺序执行步骤，支持 wait_before / retry / repeat / when 控制。"""
    for index, step in enumerate(steps or [], start=1):
        if not isinstance(step, dict):
            continue
        step_name = step.get("name") or f"{phase}步骤{index}"
        wait_before = step.get("wait_before")
        if wait_before:
            try:
                time.sleep(min(float(wait_before) / 1000.0, 30))
            except (TypeError, ValueError):
                pass
        try:
            should_run = _evaluate_when(step.get("when"), context, row)
        except AssertionError:
            # 条件中引用的变量尚未就绪时跳过该步骤
            should_run = False
        if not should_run:
            continue
        try:
            repeat = max(1, int(step.get("repeat") or 1))
            retry = max(0, int(step.get("retry") or 0))
        except (TypeError, ValueError):
            repeat, retry = 1, 0
        for _ in range(repeat):
            for attempt in range(retry + 1):
                try:
                    _execute_step(step, step_name, session, env, context, row)
                    break
                except AssertionError:
                    if attempt >= retry:
                        raise


def run_ast_case(case: dict, env: EnvContext, row: dict | None = None) -> dict:
    """执行一条 JSON AST 用例（含前置/后置步骤），返回最终上下文。"""
    steps = case.get("steps") or []
    setup_steps = case.get("setup_steps") or []
    teardown_steps = case.get("teardown_steps") or []
    if not steps and not setup_steps:
        raise AssertionError("用例未配置执行步骤")

    context: dict[str, Any] = dict(env.variables or {})
    context.update(case.get("variables") or {})
    if row:
        context.update(row)

    session = requests.Session()
    main_error: AssertionError | None = None
    try:
        _run_steps(setup_steps, session, env, context, row, phase="前置")
        _run_steps(steps, session, env, context, row)
    except AssertionError as exc:
        main_error = exc
        raise
    finally:
        if teardown_steps:
            try:
                _run_steps(teardown_steps, session, env, context, row, phase="后置")
            except AssertionError:
                if main_error is None:
                    raise

    return context
