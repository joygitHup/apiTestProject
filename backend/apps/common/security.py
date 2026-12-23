"""安全策略：系统设置读取、密码强度校验、登录防爆破、令牌撤销。"""
from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.contrib.auth.password_validation import (
    CommonPasswordValidator,
    NumericPasswordValidator,
    UserAttributeSimilarityValidator,
)

FAIL_KEY = "login:fail:{identity}"
LOCK_KEY = "login:lock:{identity}"


def get_setting(group: str, key: str, default=None):
    """读取系统设置分组内的键，缺失时回退到平台默认值。"""
    from apps.common.models import SystemSetting
    from apps.common.settings_defaults import DEFAULT_SETTINGS

    item = SystemSetting.objects.filter(key=group).first()
    if item and isinstance(item.value, dict) and key in item.value:
        return item.value[key]
    return DEFAULT_SETTINGS.get(group, {}).get(key, default)


def validate_password_policy(password: str, user=None) -> None:
    """按系统设置的最小长度 + Django 内置校验器校验密码强度。"""
    try:
        min_length = int(get_setting("security", "password_min_length", 8) or 8)
    except (TypeError, ValueError):
        min_length = 8

    if len(password or "") < min_length:
        raise DjangoValidationError(f"密码长度至少 {min_length} 位")

    class _MinLength:
        def validate(self, value, user=None):
            if len(value or "") < min_length:
                raise DjangoValidationError(f"密码长度至少 {min_length} 位")

    validators = [
        UserAttributeSimilarityValidator(),
        _MinLength(),
        CommonPasswordValidator(),
        NumericPasswordValidator(),
    ]
    for validator in validators:
        validator.validate(password, user)


def session_hours() -> int:
    try:
        return max(1, int(get_setting("security", "session_hours", 8) or 8))
    except (TypeError, ValueError):
        return 8


def client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or ""


def _identity(username: str, ip: str) -> str:
    return f"{(username or '').strip().lower()}|{ip or ''}"


def lock_remaining(username: str, ip: str) -> int:
    """返回剩余锁定秒数，0 表示未锁定。"""
    value = cache.get(LOCK_KEY.format(identity=_identity(username, ip)))
    return int(value or 0)


def register_login_failure(username: str, ip: str) -> int:
    """记录一次失败登录，达到阈值后锁定；返回剩余可尝试次数。"""
    identity = _identity(username, ip)
    fail_key = FAIL_KEY.format(identity=identity)
    fails = int(cache.get(fail_key) or 0) + 1
    max_failures = int(getattr(settings, "LOGIN_MAX_FAILURES", 5) or 5)
    lock_seconds = int(getattr(settings, "LOGIN_LOCK_SECONDS", 300) or 300)
    if fails >= max_failures:
        cache.set(LOCK_KEY.format(identity=identity), lock_seconds, lock_seconds)
        cache.delete(fail_key)
        return 0
    cache.set(fail_key, fails, lock_seconds)
    return max_failures - fails


def clear_login_failures(username: str, ip: str) -> None:
    identity = _identity(username, ip)
    cache.delete(FAIL_KEY.format(identity=identity))
    cache.delete(LOCK_KEY.format(identity=identity))


def revoke_user_tokens(user) -> int:
    """撤销该用户全部未过期 refresh 令牌（改密、重置密码、停用账号时调用）。"""
    try:
        from rest_framework_simplejwt.token_blacklist.models import (
            BlacklistedToken,
            OutstandingToken,
        )
    except Exception:  # 未启用黑名单应用时静默跳过
        return 0
    revoked = 0
    for token in OutstandingToken.objects.filter(user=user):
        _, created = BlacklistedToken.objects.get_or_create(token=token)
        if created:
            revoked += 1
    return revoked
