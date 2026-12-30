"""执行结果通知分发：事件订阅、消息模板、发送记录与手动发送。"""
from __future__ import annotations

import logging

import requests
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import EmailMultiAlternatives, send_mail
from django.core.validators import validate_email
from django.db.models import Q

from apps.notifications.models import NotificationChannel, NotificationLog

logger = logging.getLogger(__name__)

EVENT_SUCCESS = "执行完成"
EVENT_FAILED = "执行失败"
EVENT_CHOICES = (EVENT_SUCCESS, EVENT_FAILED)

TRIGGER_CHOICES = (("manual", "手动"), ("cron", "定时"), ("ci", "CI"))
TRIGGER_LABELS = dict(TRIGGER_CHOICES)

MAX_RECIPIENTS = 20
MAX_FAILED_DETAILS = 20


def _summary(run) -> str:
    # 偶发通过（首轮失败、自动重跑成功）单独列出，避免通知里看不出抖动
    flaky_count = run.case_results.filter(flaky=True).count()
    flaky_line = f"，其中偶发通过 {flaky_count}" if flaky_count else ""
    return (
        f"**{run.name}**\n\n"
        f"- 执行编号: {run.code}\n"
        f"- 环境: {run.environment.name if run.environment else '-'}\n"
        f"- 状态: {run.get_status_display()}\n"
        f"- 用例: 共 {run.total}，通过 {run.passed}，失败 {run.failed}，异常 {run.error_count}\n"
        f"- 通过率: {run.pass_rate}%{flaky_line}\n"
        f"- 耗时: {run.duration_ms} ms\n"
    )


def _failed_details(run, limit: int = MAX_FAILED_DETAILS) -> str:
    """失败/异常用例明细，供手动发送时按需附带。"""
    from apps.executions.models import CaseResult

    rows = run.case_results.filter(
        status__in=[CaseResult.Status.FAILED, CaseResult.Status.ERROR]
    ).order_by("order", "id")[:limit]
    lines = []
    for index, item in enumerate(rows, start=1):
        reason = (item.error_message or "").strip().splitlines()
        head = reason[0][:200] if reason else "-"
        lines.append(f"{index}. [{item.module or '未分组'}] {item.case_name}：{head}")
    return "\n".join(lines)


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
        "trigger": TRIGGER_LABELS.get(run.trigger, run.trigger),
        "run_url": f"/runs?code={run.code}",
    }


def render_content(
    channel: NotificationChannel, run, *, failed_only: bool = False
) -> str:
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
    if failed_only:
        detail = _failed_details(run)
        if detail and detail not in content:
            content = f"{content}\n**失败用例**\n\n{detail}"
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


def split_recipients(raw) -> list[str]:
    """把数组或分隔符字符串统一成去重后的邮箱列表（保持输入顺序）。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        chunks = [raw]
    elif isinstance(raw, (list, tuple)):
        chunks = list(raw)
    else:
        raise ValueError("收件人格式不正确")
    result: list[str] = []
    for chunk in chunks:
        for part in str(chunk or "").replace(";", ",").replace("\n", ",").split(","):
            email = part.strip()
            if email and email not in result:
                result.append(email)
    return result


def validate_recipients(raw) -> list[str]:
    """校验收件人：非空、数量上限、邮箱格式。"""
    recipients = split_recipients(raw)
    if not recipients:
        raise ValueError("请填写至少一个收件邮箱")
    if len(recipients) > MAX_RECIPIENTS:
        raise ValueError(f"收件人最多 {MAX_RECIPIENTS} 个")
    invalid = []
    for email in recipients:
        try:
            validate_email(email)
        except DjangoValidationError:
            invalid.append(email)
    if invalid:
        raise ValueError(f"邮箱格式不正确: {', '.join(invalid)}")
    return recipients


def send_email(
    recipients: list[str],
    subject: str,
    content: str,
    attachment: tuple[str, bytes] | None = None,
) -> None:
    """发送纯文本邮件，可选附带 JUnit XML。"""
    message = EmailMultiAlternatives(
        subject,
        content,
        settings.DEFAULT_FROM_EMAIL,
        recipients,
    )
    if attachment:
        filename, payload = attachment
        message.attach(filename, payload, "application/xml")
    message.send(fail_silently=False)


def _log(
    run,
    *,
    subject: str,
    recipients: list[str],
    trigger: str,
    status: str,
    channel: NotificationChannel | None = None,
    channel_name: str = "",
    attachment: str = "",
    error: str = "",
    user=None,
) -> None:
    try:
        NotificationLog.objects.create(
            run=run,
            channel=channel,
            channel_name=channel_name or (channel.name if channel else ""),
            recipients=", ".join(recipients),
            subject=subject[:255],
            status=status,
            trigger=trigger,
            attachment=attachment,
            error_message=error,
            created_by=user if getattr(user, "pk", None) else None,
        )
    except Exception:  # 记录失败不影响发送结果
        logger.exception("写入通知发送记录失败")


def _event_enabled(event: str) -> bool:
    """按系统设置的通知开关决定是否发送。"""
    from apps.common.security import get_setting

    if event == EVENT_FAILED:
        return bool(get_setting("notification", "notify_on_failure", False))
    return bool(get_setting("notification", "notify_on_success", False))


def _trigger_allowed(channel: NotificationChannel, run) -> bool:
    """渠道可限定只处理某些触发方式（手动/定时/CI）。"""
    allowed = channel.trigger_filter or []
    if not allowed:
        return True
    return run.trigger in allowed


def _is_throttled(channel: NotificationChannel) -> bool:
    """同一渠道在最短间隔内只发送一条，避免连续失败刷屏。"""
    try:
        minutes = int(channel.min_interval_minutes or 0)
    except (TypeError, ValueError):
        minutes = 0
    if minutes <= 0:
        return False
    return not cache.add(f"notify:throttle:{channel.id}", "1", timeout=minutes * 60)


def dispatch_run_notifications(run) -> list[str]:
    """按事件类型匹配渠道并发送，单个渠道失败不影响其他渠道。"""
    event = EVENT_FAILED if run.status in {"failed", "error"} else EVENT_SUCCESS
    if not _event_enabled(event):
        return []
    channels = NotificationChannel.objects.filter(enabled=True).filter(
        Q(project__isnull=True) | Q(project_id=run.project_id)
    )
    subject = f"[TestHub] {run.name} {event}"
    sent: list[str] = []
    for channel in channels:
        if channel.events and event not in channel.events:
            continue
        if not _trigger_allowed(channel, run):
            continue
        if _is_throttled(channel):
            logger.info("通知渠道 %s 处于静默窗口，跳过本次发送", channel.name)
            continue
        recipients = split_recipients(channel.target)
        try:
            content = render_content(channel, run)
            _send(channel, content, subject)
            sent.append(channel.name)
            _log(
                run,
                subject=subject,
                recipients=recipients,
                trigger=NotificationLog.Trigger.AUTO,
                status=NotificationLog.Status.SUCCESS,
                channel=channel,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("通知发送失败: %s", channel.name)
            _log(
                run,
                subject=subject,
                recipients=recipients,
                trigger=NotificationLog.Trigger.AUTO,
                status=NotificationLog.Status.FAILED,
                channel=channel,
                error=str(exc),
            )
    return sent


def send_run_notification(
    run,
    recipients,
    *,
    channel: NotificationChannel | None = None,
    failed_only: bool = False,
    attach_junit: bool = False,
    subject: str = "",
    user=None,
) -> dict:
    """手动把指定执行结果发送到指定邮箱，不走自动派发逻辑。

    channel 仅用于复用消息模板，收件人始终以入参为准。
    """
    cleaned = validate_recipients(recipients)
    template_channel = channel or NotificationChannel(
        type=NotificationChannel.Type.EMAIL,
        name="手动发送",
        mention_owner=False,
    )
    if channel is None:
        template_channel.mention_owner = False
    content = render_content(template_channel, run, failed_only=failed_only)
    title = (subject or "").strip() or f"[TestHub] {run.name} 执行结果 ({run.code})"

    attachment = None
    filename = ""
    if attach_junit:
        from apps.executions.services import build_junit_xml

        filename = f"{run.code}_junit.xml"
        attachment = (filename, build_junit_xml(run))

    try:
        send_email(cleaned, title, content, attachment)
    except Exception as exc:  # noqa: BLE001
        _log(
            run,
            subject=title,
            recipients=cleaned,
            trigger=NotificationLog.Trigger.MANUAL,
            status=NotificationLog.Status.FAILED,
            channel=channel,
            attachment=filename,
            error=str(exc),
            user=user,
        )
        raise
    _log(
        run,
        subject=title,
        recipients=cleaned,
        trigger=NotificationLog.Trigger.MANUAL,
        status=NotificationLog.Status.SUCCESS,
        channel=channel,
        attachment=filename,
        user=user,
    )
    return {
        "recipients": cleaned,
        "subject": title,
        "attachment": filename,
        "content": content,
    }
