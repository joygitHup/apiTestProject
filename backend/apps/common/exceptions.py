"""统一异常响应。"""
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class AccountLocked(APIException):
    """连续登录失败导致的账号临时锁定。"""

    status_code = 423
    default_detail = "账号已被临时锁定，请稍后再试"
    default_code = "account_locked"


def _extract_message(detail) -> str:
    if isinstance(detail, str):
        return detail
    if isinstance(detail, dict):
        if "detail" in detail and isinstance(detail["detail"], str):
            return detail["detail"]
        for value in detail.values():
            message = _extract_message(value)
            if message:
                return message
        return "请求处理失败"
    if isinstance(detail, (list, tuple)):
        for item in detail:
            message = _extract_message(item)
            if message:
                return message
    return str(detail)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    original = response.data
    response.data = {
        "code": response.status_code,
        "message": _extract_message(original),
        "detail": original,
    }
    return response
