"""UI 元素库定时任务：按上次巡检地址复检元素健康状态。"""
from __future__ import annotations

import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task
def check_element_health(limit: int = 50):
    """批量巡检：复用元素上次巡检的页面地址，验证候选定位器是否仍能命中。

    未巡检过的元素没有可信入口地址，跳过；需要前端单击「巡检」补一次地址。
    整批复用一个浏览器实例，避免每个元素都冷启动一次浏览器。
    """
    from apps.uiauto.models import UiElement
    from apps.uiauto.services import probe_element_health
    from engine.ui_runtime import UiBrowserPool

    queryset = (
        UiElement.objects.exclude(health_url="")
        .order_by("health_checked_at", "id")[:limit]
    )
    checked = 0
    broken = 0
    pool = UiBrowserPool()
    try:
        for element in queryset:
            detail = element.health_detail or {}
            url = str(element.health_url or detail.get("url") or "").strip()
            if not url:
                continue
            try:
                result = probe_element_health(
                    element,
                    url,
                    browser=str(detail.get("browser") or "chromium"),
                    pool=pool,
                )
            except Exception:  # noqa: BLE001 - 单个元素失败不影响整批巡检
                logger.warning("元素巡检失败: %s", element.id, exc_info=True)
                continue
            checked += 1
            if not result.get("healthy"):
                broken += 1
    finally:
        pool.close()
    return {"checked": checked, "broken": broken}
