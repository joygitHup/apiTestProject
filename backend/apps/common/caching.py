"""轻量缓存版本控制：仪表盘聚合结果按版本号失效。"""
from __future__ import annotations

from django.core.cache import cache

VERSION_KEY = "dashboard:cache:version"


def dashboard_version() -> int:
    try:
        return int(cache.get(VERSION_KEY) or 1)
    except (TypeError, ValueError):
        return 1


def invalidate_dashboard_cache() -> None:
    """执行完成等数据变化时递增版本，使旧聚合缓存自然失效。"""
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, 2, None)
