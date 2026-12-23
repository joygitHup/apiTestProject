"""执行任务状态：写 Redis，供前端轮询与进度展示。"""
from __future__ import annotations

from django.utils import timezone

from apps.common.redis_store import cache_delete, cache_get_json, cache_set_json

STATUS_KEY = "task:run:{run_id}"
CANCEL_KEY = "run:cancel:{run_id}"
STATUS_TTL = 86400
CANCEL_TTL = 3600


def update_run_status(
    run_id: int,
    status: str,
    progress: int | None = None,
    message: str = "",
    extra: dict | None = None,
) -> dict:
    payload = {
        "run_id": run_id,
        "status": status,
        "progress": progress,
        "message": message,
        "updated_at": timezone.now().isoformat(),
    }
    if extra:
        payload.update(extra)
    cache_set_json(STATUS_KEY.format(run_id=run_id), payload, ttl=STATUS_TTL)
    return payload


def get_run_status(run_id: int) -> dict | None:
    return cache_get_json(STATUS_KEY.format(run_id=run_id))


def clear_run_status(run_id: int) -> None:
    cache_delete(STATUS_KEY.format(run_id=run_id))


def request_cancel(run_id: int) -> None:
    cache_set_json(CANCEL_KEY.format(run_id=run_id), {"cancel": True}, ttl=CANCEL_TTL)


def is_cancel_requested(run_id: int) -> bool:
    return bool(cache_get_json(CANCEL_KEY.format(run_id=run_id)))


def clear_cancel(run_id: int) -> None:
    cache_delete(CANCEL_KEY.format(run_id=run_id))
