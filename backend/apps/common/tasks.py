"""公共后台任务：审计日志保留期清理。"""
from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task
def cleanup_audit_logs():
    """按配置的保留天数清理历史审计日志，避免无限增长。"""
    from apps.common.models import AuditLog, SystemSetting

    days = int(getattr(settings, "AUDIT_LOG_RETENTION_DAYS", 180) or 180)
    setting = SystemSetting.objects.filter(key="audit").first()
    if setting and isinstance(setting.value, dict):
        try:
            days = int(setting.value.get("retention_days", days))
        except (TypeError, ValueError):
            pass
    if days <= 0:
        return {"deleted": 0, "retention_days": days, "skipped": "retention disabled"}

    cutoff = timezone.now() - timedelta(days=days)
    deleted, _ = AuditLog.objects.filter(created_at__lt=cutoff).delete()
    if deleted:
        logger.info("已清理 %s 条过期审计日志（保留 %s 天）", deleted, days)
    return {"deleted": deleted, "retention_days": days, "cutoff": cutoff.isoformat()}
