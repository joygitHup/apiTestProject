"""执行结果通知分发：事件订阅、消息模板与负责人提醒。"""
from __future__ import annotations

import logging

import requests
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Q

from apps.notifications.models import NotificationChannel

logger = logging.getLogger(__name__)

EVENT_SUCCESS = "执行完成"
EVENT_FAILED = "执行失败"
EVENT_CHOICES = (EVENT_SUCCESS, EVENT_FAILED)


def _summary(run) -> str:
    return (
        f"**{run.name}**\n\n"
        f"- 执行编号: {run.code}\n"
        f"- 环境: {run.environment.name if run.environment else '-'}\n"
        f"- 状态: {run.get_status_display()}\n"
        f"- 用例: 共 {run.total}，通过 {run.passed}，失败 {run.failed}，异常 {run.error_count}\n"
        f"- 通过率: {run.pass_rate}%\n"
        f"- 耗时: {run.duration_ms} ms\n"
    )


def build_context(run) -> dict:
    """模板占位符上下文。"""
    project = run.project
    owner = project.owner if project else None
    return {
        "name": run.name,
        "code": run.code,
        "status": run.get_status_display(),
        "total": run.total,
        "passed": run.passed,
        "failed": run.failed,
        "error_count": run.error_count,
        "pass_rate": run.pass_rate,
        "duration": run.duration_ms,
        "environment": run.environment.name if run.environment else "-",
        "project": project.name if project else "",
        "owner": owner.display_name if owner else "",
    }


def render_content(channel: NotificationChannel, run) -> str:
    """按渠道模板渲染消息；未配置模板时使用默认汇总，并按需 @负责人。"""
    template = (channel.template or "").strip()
    content = ""
    if template:
        try:
            content = template.format(**build_context(run))
        except (KeyError, IndexError, ValueError):
            content = template
    if not content:
        content = _summary(run)
    if channel.mention_owner:
        owner = run.project.owner if run.project_id else None
        if owner:
            mention = f"@{owner.display_name}"
            if owner.email:
                mention += f" ({owner.email})"
            if mention not in content:
                content = f"{content}\n{mention}"
    return content


def _send(channel: NotificationChannel, content: str, subject: str) -> None:
    if channel.type == NotificationChannel.Type.EMAIL:
        send_mail(
            subject,
            content,
            settings.DEFAULT_FROM_EMAIL,
            [channel.target] if channel.target else [],
            fail_silently=False,
        )
        return

    url = channel.webhook_url or channel.target
    if not url:
        raise ValueError(f"通知渠道 {channel.name} 缺少 Webhook 地址")
    if channel.type in (
        NotificationChannel.Type.WECHAT_WORK,
        NotificationChannel.Type.DINGTALK,
    ):
        payload = {"msgtype": "markdown", "markdown": {"content": content}}
    else:
        payload = {"event": subject, "content": content}
    response = requests.post(url, json=payload, timeout=5)
    response.raise_for_status()


def _event_enabled(event: str) -> bool:
    """按系统设置的通知开关决定是否发送。"""
    from apps.common.security import get_setting

    if event == EVENT_FAILED:
        return bool(get_setting("notification", "notify_on_failure", True))
    return bool(get_setting("notification", "notify_on_success", True))


def dispatch_run_notifications(run) -> list[str]:
    """按事件类型匹配渠道并发送，单个渠道失败不影响其他渠道。"""
    event = EVENT_FAILED if run.status in {"failed", "error"} else EVENT_SUCCESS
    if not _event_enabled(event):
        return []
    channels = NotificationChannel.objects.filter(enabled=True).filter(
        Q(project__isnull=True) | Q(project_id=run.project_id)
    )
    subject = f"[APITest] {run.name} {event}"
    sent: list[str] = []
    for channel in channels:
        if channel.events and event not in channel.events:
            continue
        try:
            _send(channel, render_content(channel, run), subject)
            sent.append(channel.name)
        except Exception:
            logger.exception("通知发送失败: %s", channel.name)
    return sent
