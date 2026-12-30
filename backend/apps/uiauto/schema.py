"""UI 用例的定位器与步骤 AST 结构约定（接口校验与执行引擎共享）。"""
from __future__ import annotations

LOCATOR_TYPES = {
    "css": "CSS 选择器",
    "xpath": "XPath",
    "text": "文本内容",
    "role": "ARIA 角色",
    "placeholder": "占位文本",
    "label": "表单标签",
    "testid": "测试 ID",
    "title": "标题属性",
    "alt": "图片替代文本",
}

UI_ACTIONS = {
    "goto": "打开页面",
    "reload": "刷新页面",
    "back": "后退",
    "forward": "前进",
    "click": "点击",
    "fill": "输入",
    "select": "下拉选择",
    "check": "勾选",
    "uncheck": "取消勾选",
    "hover": "悬停",
    "press": "按键",
    "wait": "等待",
    "wait_for": "等待元素状态",
    "scroll": "滚动",
    "screenshot": "截图",
    "upload": "上传文件",
    "save_state": "保存登录态",
    "expect": "断言",
    "extract": "提取变量",
}

TARGET_ACTIONS = {
    "click",
    "fill",
    "select",
    "check",
    "uncheck",
    "hover",
    "upload",
    "wait_for",
    "extract",
}

EXPECT_TYPES = {
    "visible": "元素可见",
    "hidden": "元素不可见",
    "attached": "元素存在",
    "enabled": "元素可用",
    "disabled": "元素禁用",
    "checked": "已勾选",
    "text_contains": "文本包含",
    "text_equals": "文本等于",
    "value": "输入值等于",
    "value_contains": "输入值包含",
    "attribute": "属性匹配",
    "count": "元素数量",
    "url": "页面地址",
    "title": "页面标题",
}

# 无需元素即可断言的类型
PAGE_EXPECT_TYPES = {"url", "title"}

OPERATORS = {"eq", "ne", "contains", "not_contains", "gt", "gte", "lt", "lte"}


def validate_locators(value) -> list[dict]:
    """校验定位器候选数组，返回规范化结果；不合法时抛 ValueError。"""
    if value in (None, ""):
        raise ValueError("请至少配置一个定位器")
    if not isinstance(value, list):
        raise ValueError("定位器需为数组")
    normalized: list[dict] = []
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {index} 个定位器必须为对象")
        locator_type = str(item.get("type") or "").strip().lower()
        if locator_type not in LOCATOR_TYPES:
            raise ValueError(
                f"第 {index} 个定位器类型需为 {sorted(LOCATOR_TYPES)}"
            )
        locator_value = str(item.get("value") or "").strip()
        if not locator_value:
            raise ValueError(f"第 {index} 个定位器缺少 value")
        entry = {"type": locator_type, "value": locator_value}
        if item.get("name"):
            entry["name"] = str(item["name"])
        if item.get("exact"):
            entry["exact"] = True
        normalized.append(entry)
    return normalized


def _validate_target(step: dict, index: int) -> None:
    target = step.get("target")
    if not isinstance(target, dict) or not target:
        raise ValueError(f"第 {index} 步缺少 target 目标元素")
    if target.get("element_id"):
        try:
            int(target["element_id"])
        except (TypeError, ValueError):
            raise ValueError(f"第 {index} 步 target.element_id 需为整数")
        return
    candidates = target.get("locators") or target.get("locator")
    if not candidates:
        raise ValueError(
            f"第 {index} 步 target 需提供 element_id 或 locator/locators"
        )
    if isinstance(candidates, dict):
        candidates = [candidates]
    validate_locators(candidates)


def validate_ui_step_list(value, label: str = "步骤") -> list:
    """校验 UI 步骤 AST；动作、目标、断言结构不合法时抛 ValueError。"""
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise ValueError(f"{label}必须为数组")
    for index, step in enumerate(value, start=1):
        if not isinstance(step, dict):
            raise ValueError(f"第 {index} 步必须为对象")
        action = str(step.get("action") or "").strip().lower()
        if action not in UI_ACTIONS:
            raise ValueError(f"第 {index} 步动作需为 {sorted(UI_ACTIONS)}")

        if action in TARGET_ACTIONS:
            _validate_target(step, index)
        if action == "goto" and not (step.get("url") or step.get("path")):
            raise ValueError(f"第 {index} 步需要 url 或 path")
        if action == "fill" and step.get("value") is None:
            raise ValueError(f"第 {index} 步需要填写 value")
        if action == "select" and not any(
            key in step for key in ("value", "label", "index")
        ):
            raise ValueError(f"第 {index} 步下拉选择需提供 value/label/index")
        if action == "press" and not step.get("key"):
            raise ValueError(f"第 {index} 步需要按键 key")
        if action == "wait" and step.get("ms") is None:
            raise ValueError(f"第 {index} 步需要等待时长 ms")
        if action == "upload" and not step.get("files"):
            raise ValueError(f"第 {index} 步需要上传文件 files")
        if action == "extract" and not step.get("name"):
            raise ValueError(f"第 {index} 步提取变量需要 name")
        if action == "expect":
            assertion = step.get("assert")
            if not isinstance(assertion, dict) or not assertion:
                raise ValueError(f"第 {index} 步断言缺失 assert 配置")
            expect_type = str(assertion.get("type") or "").strip().lower()
            if expect_type not in EXPECT_TYPES:
                raise ValueError(
                    f"第 {index} 步断言类型需为 {sorted(EXPECT_TYPES)}"
                )
            if (
                expect_type not in PAGE_EXPECT_TYPES
                and not step.get("target")
            ):
                raise ValueError(f"第 {index} 步断言需要 target 目标元素")
            if expect_type not in (
                "visible",
                "hidden",
                "attached",
                "enabled",
                "disabled",
                "checked",
            ) and assertion.get("expected") is None:
                raise ValueError(f"第 {index} 步断言需要 expected 期望值")
            operator = str(assertion.get("op") or "").strip().lower()
            if operator and operator not in OPERATORS:
                raise ValueError(
                    f"第 {index} 步断言比较符需为 {sorted(OPERATORS)}"
                )
        for numeric in ("wait_before", "retry", "repeat", "timeout"):
            if step.get(numeric) is not None:
                try:
                    if int(step[numeric]) < 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise ValueError(f"第 {index} 步 {numeric} 需为非负整数")
    return value


def validate_ui_config(value) -> dict:
    """校验 UI 执行配置：浏览器矩阵、视口、并发等。"""
    from engine.ui_runtime import BROWSERS

    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise ValueError("ui_config 需为对象")
    browsers = value.get("browsers")
    if browsers is not None:
        if not isinstance(browsers, list) or not browsers:
            raise ValueError("ui_config.browsers 需为非空数组")
        invalid = [item for item in browsers if str(item) not in BROWSERS]
        if invalid:
            raise ValueError(f"ui_config.browsers 仅支持 {list(BROWSERS)}")
    viewport = value.get("viewport")
    if viewport is not None:
        if not isinstance(viewport, dict):
            raise ValueError("ui_config.viewport 需为对象")
        for key in ("width", "height"):
            if key in viewport:
                try:
                    if int(viewport[key]) <= 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise ValueError(f"ui_config.viewport.{key} 需为正整数")
    storage_state = value.get("storage_state")
    if storage_state is not None and not isinstance(storage_state, str):
        raise ValueError("ui_config.storage_state 需为字符串（空/auto/文件路径）")
    return value
