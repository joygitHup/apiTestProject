"""UI 元素库业务逻辑：健康巡检与用例引用分析。"""
from __future__ import annotations

from django.utils import timezone

from apps.uiauto.models import UiElement


def probe_element_health(
    element: UiElement,
    url: str,
    browser: str = "chromium",
    timeout: int = 3000,
    pool=None,
) -> dict:
    """用真实浏览器验证元素候选定位器，并把结果写回元素的健康字段。

    巡检只看「候选是否仍能命中」，命中即认为元素可用；具体用第几个候选
    命中由 hit_stats 的命中率统计反映，两者共同判断元素是否腐化。
    pool 用于批量巡检时复用浏览器，减少冷启动开销。
    """
    from engine.ui_runtime import probe_locators

    result = probe_locators(
        url, element.locators or [], browser=browser, timeout=timeout, pool=pool
    )
    entries = result.get("results") or []
    matched = [item for item in entries if item.get("matched")]
    healthy = bool(matched)
    message = ""
    if not healthy:
        errors = [item.get("error") for item in entries if item.get("error")]
        message = "候选定位器均未命中" + (f"：{errors[0][:200]}" if errors else "")

    detail = {
        "url": url,
        "browser": result.get("browser") or browser,
        "matched_index": matched[0]["index"] if matched else 0,
        "matched_count": matched[0]["count"] if matched else 0,
        "visible": bool(matched[0].get("visible")) if matched else False,
        "elapsed_ms": result.get("elapsed_ms") or 0,
        "navigation_error": result.get("navigation_error") or "",
        "message": message,
        "checked_at": timezone.now().isoformat(),
    }
    element.health_status = (
        UiElement.HealthStatus.HEALTHY if healthy else UiElement.HealthStatus.BROKEN
    )
    element.health_checked_at = timezone.now()
    element.health_detail = detail
    element.save(
        update_fields=[
            "health_status",
            "health_checked_at",
            "health_detail",
            "updated_at",
        ]
    )
    return {"healthy": healthy, "detail": detail, "probe": result}


def find_element_usages(element: UiElement) -> list[dict]:
    """扫描用例步骤，找出引用该元素的步骤，用于删除保护与影响面展示。

    只有 UI 用例可能引用元素库，且只需步骤字段，按此收敛查询范围，
    避免随项目用例总量增长而变成全表扫描。
    """
    from apps.testcases.models import TestCase

    usages: list[dict] = []
    queryset = (
        TestCase.objects.filter(project=element.project, kind=TestCase.Kind.UI)
        .values("id", "name", "kind", "steps", "setup_steps", "teardown_steps")
        .iterator()
    )
    for case in queryset:
        for field, label in (
            ("setup_steps", "前置步骤"),
            ("steps", "执行步骤"),
            ("teardown_steps", "后置步骤"),
        ):
            for index, step in enumerate(case.get(field) or [], start=1):
                if not isinstance(step, dict):
                    continue
                target = step.get("target")
                if not isinstance(target, dict):
                    continue
                if str(target.get("element_id") or "") != str(element.id):
                    continue
                usages.append(
                    {
                        "case_id": case["id"],
                        "case_name": case["name"],
                        "case_kind": case["kind"],
                        "field": field,
                        "field_label": label,
                        "index": index,
                        "step_name": step.get("name") or step.get("action") or "",
                    }
                )
    return usages
