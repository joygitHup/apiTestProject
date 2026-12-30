"""Playwright 代码片段解析：把录制的脚本行转换为平台 UI 步骤 AST。

只做「语句级」识别，覆盖常用动作（导航/点击/输入/选择/按键/断言/等待），
无法识别的语句跳过并给出提示，便于用户手工补步骤，而不是整体导入失败。
"""
from __future__ import annotations

import re

LOCATOR_METHODS = {
    "get_by_role": "role",
    "get_by_text": "text",
    "get_by_label": "label",
    "get_by_placeholder": "placeholder",
    "get_by_test_id": "testid",
    "get_by_title": "title",
    "get_by_alt_text": "alt",
    "locator": "css",
}

# 定位器链式调用，如 page.get_by_role("button", name="登录").first
LOCATOR_CALL_RE = re.compile(
    r"(?P<method>get_by_role|get_by_text|get_by_label|get_by_placeholder|"
    r"get_by_test_id|get_by_title|get_by_alt_text|locator)\((?P<args>[^()]*)\)"
)
# 动作调用，如 .click()、.fill("admin")、.press("Enter")
ACTION_CALL_RE = re.compile(r"\.(?P<name>[a-z_]+)\((?P<args>[^()]*)\)")
PAGE_METHOD_RE = re.compile(r"page\.(?P<name>[a-z_]+)\((?P<args>[^()]*)\)")
EXPECT_RE = re.compile(r"expect\((?P<inner>.+?)\)\.(?P<matcher>[a-z_]+)\((?P<args>[^()]*)\)")

STEP_ACTIONS = {
    "click": "click",
    "dblclick": "click",
    "fill": "fill",
    "type": "fill",
    "press": "press",
    "check": "check",
    "uncheck": "uncheck",
    "hover": "hover",
    "select_option": "select",
    "wait_for": "wait_for",
    "scroll_into_view_if_needed": "scroll",
    "set_input_files": "upload",
    "screenshot": "screenshot",
}

EXPECT_MATCHERS = {
    "to_be_visible": ("visible", None),
    "to_be_hidden": ("hidden", None),
    "to_be_attached": ("attached", None),
    "to_be_enabled": ("enabled", None),
    "to_be_disabled": ("disabled", None),
    "to_be_checked": ("checked", None),
    "to_have_text": ("text_equals", "expected"),
    "to_contain_text": ("text_contains", "expected"),
    "to_have_value": ("value", "expected"),
    "to_have_attribute": ("attribute", "expected"),
    "to_have_count": ("count", "expected"),
    "to_have_url": ("url", "expected"),
    "to_have_title": ("title", "expected"),
}


def _parse_args(text: str) -> tuple[list[str], dict[str, str]]:
    """解析调用参数：位置参数与关键字参数（只处理字符串/数字/布尔字面量）。"""
    positional: list[str] = []
    keyword: dict[str, str] = {}
    for raw in _split_args(text or ""):
        item = raw.strip()
        if not item:
            continue
        match = re.match(r"^(?:\.\.\.)?([a-zA-Z_][\w]*)\s*[:=]\s*(.+)$", item)
        if match:
            keyword[match.group(1)] = _literal(match.group(2))
        else:
            positional.append(_literal(item))
    return positional, keyword


def _split_args(text: str) -> list[str]:
    """按顶层逗号切分参数，忽略字符串与括号内的逗号。"""
    parts: list[str] = []
    buffer: list[str] = []
    depth = 0
    quote = ""
    for char in text:
        if quote:
            buffer.append(char)
            if char == quote:
                quote = ""
            continue
        if char in "\"'`":
            quote = char
            buffer.append(char)
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if char == "," and depth == 0:
            parts.append("".join(buffer))
            buffer = []
            continue
        buffer.append(char)
    parts.append("".join(buffer))
    return parts


def _literal(raw: str) -> str:
    """去掉引号与对象外壳，保留可读字面量。"""
    text = (raw or "").strip()
    if text.startswith("{") and text.endswith("}"):
        text = text[1:-1].strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'`":
        return text[1:-1]
    return text


def _build_locator(method: str, args: str) -> dict | None:
    """把定位器调用转换为候选项：{"type","value","name"?}。"""
    positional, keyword = _parse_args(args)
    if not positional:
        return None
    value = positional[0]
    locator_type = LOCATOR_METHODS.get(method, "css")
    if locator_type == "css":
        if value.startswith("//"):
            locator_type = "xpath"
        elif value.startswith("xpath="):
            return {"type": "xpath", "value": value[len("xpath=") :]}
    entry: dict = {"type": locator_type, "value": value}
    if keyword.get("name"):
        entry["name"] = keyword["name"]
    if keyword.get("exact", "").lower() == "true":
        entry["exact"] = True
    return entry


def _extract_chained_locator(statement: str) -> tuple[dict | None, int]:
    """取语句中最后一个定位器调用（链式调用取最内层最靠近动作的那个）。"""
    locator: dict | None = None
    end = 0
    for match in LOCATOR_CALL_RE.finditer(statement):
        candidate = _build_locator(match.group("method"), match.group("args"))
        if candidate:
            # 链式 .locator() 视为更精确的候选，覆盖前一个
            locator = candidate
        end = match.end()
    return locator, end


def _step_common(step: dict, keyword: dict[str, str]) -> dict:
    """把代码里的 timeout / state 等参数映射到步骤字段。"""
    if keyword.get("timeout", "").isdigit():
        step["timeout"] = int(keyword["timeout"])
    if keyword.get("state"):
        step["state"] = keyword["state"]
    return step


def _parse_statement(statement: str) -> tuple[dict | None, str]:
    """解析单条语句，返回 (步骤, 提示)。"""
    line = statement.strip().rstrip(";")
    if not line or line.startswith("//") or line.startswith("#"):
        return None, ""
    if line.startswith("await "):
        line = line[len("await ") :].strip()
    if line.startswith("test(") or line.startswith("test.describe"):
        return None, ""
    if re.match(r"^(const|let|var)\s", line):
        # 变量到常量表达式里的定位器语句仍可识别，先去掉声明部分
        line = line.split("=", 1)[-1].strip()

    # 断言：expect(...).to_xxx(...)
    expect_match = EXPECT_RE.search(line)
    if expect_match:
        matcher = expect_match.group("matcher")
        positional, keyword = _parse_args(expect_match.group("args"))
        inner = expect_match.group("inner").strip()
        if matcher not in EXPECT_MATCHERS:
            return None, f"暂不支持的断言：{matcher}"
        expect_type, expected_key = EXPECT_MATCHERS[matcher]
        step: dict = {"action": "expect", "assert": {"type": expect_type}}
        if expected_key and positional:
            step["assert"]["expected"] = positional[0]
            if expect_type == "attribute":
                step["assert"]["name"] = positional[0]
                step["assert"]["expected"] = positional[1] if len(positional) > 1 else ""
        if inner.strip() == "page":
            if expect_type not in ("url", "title"):
                return None, f"页面级断言类型不匹配：{matcher}"
        else:
            locator, _ = _extract_chained_locator(inner)
            if locator is None:
                return None, "断言目标元素无法识别"
            step["target"] = {"locators": [locator]}
        return _step_common(step, keyword), ""

    # 页面级动作
    page_match = PAGE_METHOD_RE.search(line)
    if page_match:
        name = page_match.group("name")
        positional, keyword = _parse_args(page_match.group("args"))
        if name == "goto" and positional:
            return {"action": "goto", "url": positional[0]}, ""
        if name == "reload":
            return {"action": "reload"}, ""
        if name == "go_back":
            return {"action": "back"}, ""
        if name == "go_forward":
            return {"action": "forward"}, ""
        if name == "wait_for_timeout" and positional:
            ms = positional[0]
            return ({"action": "wait", "ms": int(ms)} if ms.isdigit() else None), ""
        if name == "wait_for_load_state":
            return {"action": "wait", "ms": 1000}, ""
        if name == "screenshot":
            return {"action": "screenshot"}, ""
        if name == "press" and positional:
            return {"action": "press", "key": positional[0]}, ""
        if name == "title" or name == "url":
            return None, f"变量赋值语句：page.{name}()"

    # 元素动作：定位器链 + 动作调用
    locator, locator_end = _extract_chained_locator(line)
    if locator is not None:
        action_match = None
        for match in ACTION_CALL_RE.finditer(line, locator_end):
            if match.group("name") in STEP_ACTIONS:
                action_match = match
        if action_match is None:
            return None, "定位器语句未包含可识别的动作"
        action_name = action_match.group("name")
        positional, keyword = _parse_args(action_match.group("args"))
        step = {
            "action": STEP_ACTIONS[action_name],
            "target": {"locators": [locator]},
        }
        if step["action"] == "fill":
            step["value"] = positional[0] if positional else ""
        elif step["action"] == "press":
            step["key"] = positional[0] if positional else "Enter"
        elif step["action"] == "select":
            step["value"] = positional[0] if positional else ""
        elif step["action"] == "upload":
            step["files"] = [positional[0]] if positional else []
            if not step["files"]:
                return None, "上传动作缺少文件路径"
        elif step["action"] == "screenshot":
            step.pop("target", None)
        return _step_common(step, keyword), ""

    return None, ""


def parse_playwright_code(code: str) -> dict:
    """把 Playwright 代码片段解析为 UI 步骤列表。"""
    steps: list[dict] = []
    warnings: list[str] = []
    for raw_line in (code or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        statement = line
        # 一行多条语句时按 .then 之外的分号切分（简单场景）
        for part in _split_statements(statement):
            step, warning = _parse_statement(part)
            if step:
                steps.append(step)
            elif warning:
                warnings.append(warning)
            elif part.strip() and not part.strip().startswith(("//", "#", "import ")):
                text = part.strip()
                if len(text) > 80:
                    text = text[:80] + "..."
                warnings.append(f"未识别语句：{text}")
    return {
        "steps": steps,
        "warnings": warnings,
        "total": len(steps),
    }


def _split_statements(line: str) -> list[str]:
    """按顶层分号切分同一行里的多条语句。"""
    if ";" not in line:
        return [line]
    parts: list[str] = []
    buffer: list[str] = []
    quote = ""
    depth = 0
    for char in line:
        if quote:
            buffer.append(char)
            if char == quote:
                quote = ""
            continue
        if char in "\"'`":
            quote = char
            buffer.append(char)
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if char == ";" and depth == 0:
            parts.append("".join(buffer))
            buffer = []
            continue
        buffer.append(char)
    parts.append("".join(buffer))
    return [part for part in parts if part.strip()]
